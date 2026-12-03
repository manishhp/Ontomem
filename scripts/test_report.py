"""Pre-registered analysis report (docs/preregistration.md): H1, H2, H3 and the named failure modes.

  python scripts/test_report.py --run <primary run> [--template-run R] [--llama-run R] [--personamem-run R]
                                [--n-boot 10000] [--out DIR]

Offline: reads each run's metrics.json, summary.json and decisions/, and the split as committed at the run's
commit (from the run's data_root). Replays (key-part ablations) and stance probes make no model calls.
Writes <out>/test_report.md and test_report.json (default out: the primary run's folder).

H1 (primary): for each comparator X in (S1, S2-eager-storekeys), all three must hold (intersection-union):
  clean CI(S4 − X) entirely above 0; false merges per pref. statement CI(S4 − X) entirely below 0;
  missed-merge rate non-inferior: upper CI(S4 − X) < +0.05.
H2: missed merges by revision type and clean by keep-both probe type, S4 vs S3 and S4-lookup (paired CIs);
  secondary tests: narrower-exception clean, S4 non-inferior to S3 (lower CI(S4 − S3) > −0.05); rephrasing
  missed-merge rate, S4 below S3 and below S4-lookup (upper CI(S4 − X) < 0); key-part ablations by replay
  (descriptive); stance probes (ours, descriptive).
H3: H1's clean comparison on each secondary run; PersonaMem accuracy by type (exploratory).
All CIs: user-level paired percentile 95%, --n-boot resamples, seed 7 (PersonaMem: persona level).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from prefrev.harness import failure_modes as fm
from prefrev.harness import metrics as mx
from prefrev.harness import replay, stance
from prefrev.harness.data import PREFREV_DIR, load_split_at

ROOT = Path(__file__).resolve().parent.parent
COMPARATORS = ("S1", "S2-eager-storekeys")
MARGIN = 0.05
REVISION_TYPES = ("rephrasing", "reversal", "strength_change")
KEEP_BOTH = ("narrower_exception", "intent_shift", "context_dependent", "distractor")
PM_TYPES = ("track_full_preference_evolution", "recalling_the_reasons_behind_previous_updates")


def load_run(run: Path) -> dict:
    run = run.resolve()
    summary = json.loads((run / "summary.json").read_text())
    metrics = json.loads((run / "metrics.json").read_text())
    users = load_split_at(summary["git"]["commit"], summary["split"], len(summary["users"]), summary.get("data_root"))
    return {"dir": run, "summary": summary, "metrics": metrics, "systems": metrics["systems"], "users": users,
            "stmts": {t["sid"]: t for u in users for t in u.turns}}


def ci_s(ci) -> str:
    return "–" if ci is None else f"[{ci[0]:+.3f}, {ci[1]:+.3f}]"


def h1(R: dict, n: int) -> dict:
    out = {}
    for x in COMPARATORS:
        if x not in R["systems"]:
            out[x] = None
            continue
        pb = mx.paired_bootstrap(R["systems"]["S4"], R["systems"][x], n=n)
        tests = {"clean_above_0": pb["ci"]["clean"][0] > 0,
                 "false_below_0": pb["ci"]["false_per_pref"][1] < 0,
                 "missed_noninferior": pb["ci"]["missed_rate"][1] < MARGIN}
        out[x] = {**pb, "tests": tests, "holds": all(tests.values())}
    return out


def _probe_stat(ev: dict, case_type: str):
    by = mx._by_user(ev)

    def stat(uids):
        rows = [r for u in uids for r in by.get(u, []) if r["case_type"] == case_type]
        return {"clean": sum(r["clean"] for r in rows) / len(rows) if rows else None}
    return stat


def _missed_stat(ev: dict, stmts: dict, rtype: str):
    md = ev["merge_detail"]

    def stat(uids):
        exp = sum(stmts[b]["revision_type"] == rtype for u in uids for _, b in md[u]["expected"])
        mis = sum(stmts[b]["revision_type"] == rtype for u in uids for _, b in md[u]["missed"])
        return {"missed_rate": mis / exp if exp else None}
    return stat


def h2(R: dict, n: int, stance_probes: list[dict] | None) -> dict:
    sy, st, uids = R["systems"], R["stmts"], [u.uid for u in R["users"]]
    out = {"missed_by_type": {}, "clean_by_probe_type": {}}
    for other in ("S3", "S4-lookup"):
        out["missed_by_type"][other] = {t: mx.paired_bootstrap_stat(_missed_stat(sy["S4"], st, t), _missed_stat(sy[other], st, t),
                                                                     uids, n) for t in REVISION_TYPES}
        out["clean_by_probe_type"][other] = {t: mx.paired_bootstrap_stat(_probe_stat(sy["S4"], t), _probe_stat(sy[other], t),
                                                                         uids, n) for t in KEEP_BOTH}
    ne = out["clean_by_probe_type"]["S3"]["narrower_exception"]
    reph = {o: out["missed_by_type"][o]["rephrasing"] for o in ("S3", "S4-lookup")}
    out["secondary"] = {
        "narrower_clean_noninferior_to_S3": {"lower": ne["ci"]["clean"][0], "holds": ne["ci"]["clean"][0] > -MARGIN},
        **{f"rephrasing_missed_below_{o}": {"upper": r["ci"]["missed_rate"][1], "holds": r["ci"]["missed_rate"][1] < 0}
           for o, r in reph.items()}}
    dec = replay.load_decisions(R["dir"], "S4")
    out["ablations"] = {}
    for part in replay.ABLATABLE:
        ev = mx.evaluate(replay.rebuild(R["users"], dec, replay.ablate(part)), R["users"], R["summary"]["split"])
        pb = mx.paired_bootstrap(ev, sy["S4"], n=n)
        out["ablations"][part] = {"merges": {k: ev["merges"][k] for k in ("missed", "false")}, **pb}
    out["stance"] = None
    if stance_probes:
        out["stance"] = {}
        for name in stance.SYSTEMS:
            d = replay.load_decisions(R["dir"], name)
            rows = stance.score(name, stance_probes, replay.rebuild(R["users"], d), d, st)
            out["stance"][name] = stance.summary(rows, n=n)
    return out


def h3_run(R: dict, n: int) -> dict:
    return {x: (mx.paired_bootstrap(R["systems"]["S4"], R["systems"][x], n=n) if x in R["systems"] else None)
            for x in COMPARATORS}


def personamem(pm_dir: Path, n: int) -> dict:
    s = json.loads((pm_dir / "summary.json").read_text())
    ans = {name: [json.loads(l) for l in (pm_dir / "answers" / f"{name}.jsonl").open()] for name in s["systems"]}
    out = {"accuracy": s["accuracy"], "paired": {}, "k": s.get("k", 6), "budget": s.get("budget", 800)}
    for other in (x for x in s["systems"] if x != "S4"):
        out["paired"][other] = {}
        for t in PM_TYPES:
            def stat(name):
                def f(personas):
                    v = [bool(r["correct"]) for p in personas for r in ans[name]
                         if r["persona_id"] == p and r["question_type"] == t]
                    return {"accuracy": sum(v) / len(v) if v else None}
                return f
            ps = sorted({r["persona_id"] for r in ans["S4"] if r["question_type"] == t})
            out["paired"][other][t] = mx.paired_bootstrap_stat(stat("S4"), stat(other), ps, n) if ps else None
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--template-run", type=Path)
    ap.add_argument("--llama-run", type=Path)
    ap.add_argument("--personamem-run", type=Path)
    ap.add_argument("--n-boot", type=int, default=10000)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    R = load_run(args.run)
    split = R["summary"]["split"]
    sp_path = PREFREV_DIR / split / "stance_probes.jsonl"
    sp = [json.loads(l) for l in sp_path.open()] if sp_path.exists() else None
    if sp is not None:
        uids = {u.uid for u in R["users"]}
        sp = [p for p in sp if p["uid"] in uids]
        missing = {s for p in sp for s in p["sources"]} - set(R["stmts"])
        if missing:
            raise SystemExit(f"stance probes cite statements the run does not have: {sorted(missing)[:3]}")
    res = {"run": str(R["dir"]), "split": split, "data_root": R["summary"].get("data_root", "results/prefrev"),
           "n_boot": args.n_boot, "H1": h1(R, args.n_boot), "H2": h2(R, args.n_boot, sp),
           "failure_modes": fm.count(R["dir"], R["metrics"], R["stmts"])}
    res["H3"] = {"template": h3_run(load_run(args.template_run), args.n_boot) if args.template_run else None,
                 "llama": h3_run(load_run(args.llama_run), args.n_boot) if args.llama_run else None,
                 "personamem": personamem(args.personamem_run.resolve(), args.n_boot) if args.personamem_run else None}

    names = {"clean": "clean (paper mix)", "missed_rate": "missed-merge rate", "false_per_pref": "false merges per pref. statement"}
    md = [f"# Pre-registered analysis: {split} ({res['data_root']}), {R['dir'].name}", "",
          f"Generated by `scripts/test_report.py`; do not edit. Paired user-level percentile 95% CIs, {args.n_boot} "
          "resamples, seed 7.", "",
          f"Run complete: {R['summary'].get('complete')} (commit {R['summary']['git']['commit'][:7]}). "
          "H3 parts whose runs were not given are marked pending.", "", "## H1 (primary): S4 vs each comparator; all three tests must hold", ""]
    for x, r in res["H1"].items():
        if r is None:
            md += [f"**{x}: not in this run.**", ""]
            continue
        md += [f"**S4 vs {x}: H1 {'HOLDS' if r['holds'] else 'DOES NOT HOLD'}.**", "",
               "| measure | S4 | X | S4 − X | 95% CI | test | result |", "| --- | --- | --- | --- | --- | --- | --- |",
               f"| {names['clean']} | {r['a']['clean']:.3f} | {r['b']['clean']:.3f} | {r['point']['clean']:+.3f} | "
               f"{ci_s(r['ci']['clean'])} | lower > 0 | {r['tests']['clean_above_0']} |",
               f"| {names['false_per_pref']} | {r['a']['false_per_pref']:.3f} | {r['b']['false_per_pref']:.3f} | "
               f"{r['point']['false_per_pref']:+.3f} | {ci_s(r['ci']['false_per_pref'])} | upper < 0 | {r['tests']['false_below_0']} |",
               f"| {names['missed_rate']} | {r['a']['missed_rate']:.3f} | {r['b']['missed_rate']:.3f} | "
               f"{r['point']['missed_rate']:+.3f} | {ci_s(r['ci']['missed_rate'])} | upper < +{MARGIN} | "
               f"{r['tests']['missed_noninferior']} |", ""]
    H2 = res["H2"]
    md += ["## H2: the concept layer", "", "### Missed-merge rate by revision type (S4 − X)", "",
           "| X | revision type | S4 | X | S4 − X | 95% CI |", "| --- | --- | --- | --- | --- | --- |"]
    for o, by in H2["missed_by_type"].items():
        for t, r in by.items():
            md.append(f"| {o} | {t} | {r['a']['missed_rate']:.3f} | {r['b']['missed_rate']:.3f} | "
                      f"{r['point']['missed_rate']:+.3f} | {ci_s(r['ci']['missed_rate'])} |")
    md += ["", "### Clean by keep-both probe type (S4 − X)", "", "| X | probe type | S4 | X | S4 − X | 95% CI |",
           "| --- | --- | --- | --- | --- | --- |"]
    for o, by in H2["clean_by_probe_type"].items():
        for t, r in by.items():
            md.append(f"| {o} | {t} | {r['a']['clean']:.3f} | {r['b']['clean']:.3f} | {r['point']['clean']:+.3f} | "
                      f"{ci_s(r['ci']['clean'])} |")
    sec = H2["secondary"]
    md += ["", "### Secondary tests", "", "| test | bound | holds |", "| --- | --- | --- |",
           f"| narrower-exception clean, S4 non-inferior to S3 (lower > −{MARGIN}) | "
           f"{sec['narrower_clean_noninferior_to_S3']['lower']:+.3f} | {sec['narrower_clean_noninferior_to_S3']['holds']} |",
           *[f"| rephrasing missed-merge rate, S4 below {o} (upper < 0) | {sec[f'rephrasing_missed_below_{o}']['upper']:+.3f} | "
             f"{sec[f'rephrasing_missed_below_{o}']['holds']} |" for o in ("S3", "S4-lookup")],
           "", "### Key-part ablations by replay (S4 with one key part blanked, minus S4; descriptive)", "",
           "| part removed | missed | false | clean diff [CI] | missed-rate diff [CI] | false/pref diff [CI] |",
           "| --- | --- | --- | --- | --- | --- |"]
    for part, r in H2["ablations"].items():
        md.append(f"| {part} | {r['merges']['missed']} | {r['merges']['false']} | "
                  + " | ".join(f"{r['point'][k]:+.3f} {ci_s(r['ci'][k])}" for k in ("clean", "missed_rate", "false_per_pref")) + " |")
    md += ["", "### Stance probes (ours; secondary, descriptive)", ""]
    if H2["stance"] is None:
        md += ["No stance probes for this split.", ""]
    else:
        md += ["| system | probe | n | accuracy | 95% CI | no answer | inferred flag ok | strength ok |",
               "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for name, by in H2["stance"].items():
            for kind, r in by.items():
                md.append(f"| {name} | {kind} | {r['n']} | {r.get('accuracy', 0):.3f} | "
                          f"[{r['ci'][0]:.3f}, {r['ci'][1]:.3f}] | {r['no_answer']} | {r['inferred_ok']:.3f} | {r['strength_ok']:.3f} |"
                          if r["n"] else f"| {name} | {kind} | 0 | – | – | – | – | – |")
        md.append("")
    md += ["## H3: robustness (secondary)", ""]
    for label, key in (("Template test, qwen2.5:7b", "template"), ("Reworded test, llama3.2:3b", "llama")):
        r = res["H3"][key]
        if r is None:
            md += [f"**{label}: pending** (run not given).", ""]
            continue
        md += [f"**{label}:** clean S4 − X", "", "| X | S4 − X | 95% CI |", "| --- | --- | --- |",
               *[f"| {x} | {v['point']['clean']:+.3f} | {ci_s(v['ci']['clean'])} |" if v else f"| {x} | not in run | – |"
                 for x, v in r.items()], ""]
    pmr = res["H3"]["personamem"]
    if pmr is None:
        md += ["**PersonaMem (exploratory): pending** (run not given).", ""]
    else:
        md += [f"**PersonaMem (exploratory), memory block k = {pmr['k']}, B = {pmr['budget']}.** Accuracy by question type:", "",
               "| system | type | n | accuracy | 95% CI (personas) |", "| --- | --- | --- | --- | --- |"]
        for name, by in pmr["accuracy"].items():
            md += [f"| {name} | {t} | {a['n']} | {a['accuracy']:.3f} | [{a['ci'][0]:.3f}, {a['ci'][1]:.3f}] |" for t, a in by.items()]
        md += ["", "| S4 − X | type | diff | 95% CI |", "| --- | --- | --- | --- |"]
        for o, by in pmr["paired"].items():
            md += [f"| {o} | {t} | {v['point']['accuracy']:+.3f} | {ci_s(v['ci']['accuracy'])} |" if v else f"| {o} | {t} | – | – |"
                   for t, v in by.items()]
        md.append("")
    md += ["## Failure modes named in advance (pre-registration §6)", "", *fm.markdown(res["failure_modes"])]
    out = (args.out or R["dir"]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "test_report.md").write_text("\n".join(md))
    (out / "test_report.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print((out / "test_report.md").read_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
