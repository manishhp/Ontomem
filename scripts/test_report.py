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
import random
import subprocess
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
PREREG_TAG = "prereg-v1"
TEST_NAMES = {"clean_above_0": "clean test", "false_below_0": "false-merge test",
              "missed_noninferior": "missed-merge non-inferiority test"}


def prereg_h1_rule() -> str:
    """The H1 decision rule, quoted verbatim from docs/preregistration.md at the pre-registration tag."""
    text = subprocess.run(["git", "-C", str(ROOT), "show", f"{PREREG_TAG}:docs/preregistration.md"],
                          check=True, capture_output=True, text=True).stdout
    start = text.index("For each comparator X, H1 holds only if")
    end_s = "Supporting one does not count as supporting the\nother."
    return text[start:text.index(end_s) + len(end_s)]


def h1_verdict(x: str, r: dict) -> str:
    if r["holds"]:
        return f"H1 holds against {x}."
    failed = [TEST_NAMES[t] for t, ok in r["tests"].items() if not ok]
    return f"H1 is not supported against {x} (failed: {', '.join(failed)})."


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


def _n(v, signed=False) -> str:
    return "--" if v is None else f"${v:+.3f}$" if signed else f"{v:.3f}"


def _ci(ci) -> str:
    return "--" if ci is None else f"[${ci[0]:+.3f}$, ${ci[1]:+.3f}$]"


def write_tex(d: Path, res: dict, R: dict, h3_runs: dict | None = None) -> None:
    """LaTeX tabulars and macros for the paper (\\input); the paper supplies captions. No hand-typed numbers."""
    d.mkdir(parents=True, exist_ok=True)
    head = "% Generated by scripts/test_report.py from " + Path(res["run"]).name + "; do not edit.\n"
    sy = R["systems"]
    rows = []
    for name, e in sy.items():
        if name.startswith("Sim"):
            continue
        f, ci, m = e["families"]["paper_mix"], e["ci"]["paper_mix"]["clean"], e["merges"]
        label = "S4 (ours)" if name == "S4" else name
        rows.append(f"{label} & {_n(m['missed_rate'])} & {_n(m['false_per_pref_statement'])} & {_n(f['current'])} & "
                    f"{_n(f['stale'])} & {_n(f['clean'])} [{ci[0]:.3f}, {ci[1]:.3f}] & "
                    f"{_n(e['families']['keep-both']['clean'])} & {_n(f['lost'])} \\\\")
    (d / "test_main.tex").write_text(head + "\\begin{tabular}{@{}lccccccc@{}}\n\\toprule\n"
        "System & Missed rate & False/stmt & Current & Stale & Clean [95\\% CI] & Keep-both clean & Lost \\\\\n"
        "\\midrule\n" + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n")
    h1 = {x: r for x, r in res["H1"].items() if r}
    cols = list(h1)
    lines = [("Clean, S4 $-$ X [95\\% CI]", "clean", "clean_above_0"),
             ("False merges per statement, S4 $-$ X [95\\% CI]", "false_per_pref", "false_below_0"),
             ("Missed-merge rate, S4 $-$ X [95\\% CI]; upper $< +0.05$", "missed_rate", "missed_noninferior")]
    body = [f"{lab} & " + " & ".join(f"{_n(h1[x]['point'][k], True)} {_ci(h1[x]['ci'][k])} "
                                     f"{'(pass)' if h1[x]['tests'][t] else '(fail)'}" for x in cols) + " \\\\"
            for lab, k, t in lines]
    body.append("H1 & " + " & ".join("holds" if h1[x]["holds"] else "not supported" for x in cols) + " \\\\")
    (d / "h1.tex").write_text(head + "\\begin{tabular}{@{}p{0.34\\textwidth}" + "c" * len(cols) + "@{}}\n\\toprule\n"
        "Pre-registered test & " + " & ".join(f"vs {x}" for x in cols) + " \\\\\n\\midrule\n"
        + "\n".join(body) + "\n\\bottomrule\n\\end{tabular}\n")
    H2 = res["H2"]
    reph = H2["missed_by_type"]
    ne = H2["clean_by_probe_type"]["S3"]["narrower_exception"]
    sec = H2["secondary"]
    t2 = [f"Missed merges on rephrasings & S4 vs {o} & {_n(reph[o]['rephrasing']['point']['missed_rate'], True)} "
          f"{_ci(reph[o]['rephrasing']['ci']['missed_rate'])} & "
          f"{'yes' if sec[f'rephrasing_missed_below_{o}']['holds'] else 'no'} \\\\" for o in ("S3", "S4-lookup")]
    t2.append(f"Clean on narrower exceptions (margin 0.05) & S4 vs S3 & {_n(ne['point']['clean'], True)} "
              f"{_ci(ne['ci']['clean'])} & {'yes' if sec['narrower_clean_noninferior_to_S3']['holds'] else 'no'} \\\\")
    (d / "h2_tests.tex").write_text(head + "\\begin{tabular}{@{}p{0.2\\textwidth}lcc@{}}\n\\toprule\n"
        "Test & Comparison & Estimate [95\\% CI] & Holds \\\\\n\\midrule\n" + "\n".join(t2)
        + "\n\\bottomrule\n\\end{tabular}\n")
    s4 = sy["S4"]
    ab = [f"None (S4 as run) & {s4['merges']['missed']} & {s4['merges']['false']} & {_n(s4['families']['paper_mix']['clean'])} \\\\"]
    for part, r in H2["ablations"].items():
        ab.append(f"Without {part} & {r['merges']['missed']} & {r['merges']['false']} & "
                  f"{_n(r['point']['clean'], True)} {_ci(r['ci']['clean'])} \\\\")
    (d / "h2_ablations.tex").write_text(head + "\\begin{tabular}{@{}lccc@{}}\n\\toprule\n"
        "S4 keys & Missed & False & Clean (change vs S4 [95\\% CI]) \\\\\n\\midrule\n" + "\n".join(ab)
        + "\n\\bottomrule\n\\end{tabular}\n")
    if H2["stance"]:
        st = []
        for name, by in H2["stance"].items():
            cells = [f"{by[k]['accuracy']:.2f} ({by[k]['n']}; {by[k]['no_answer']})" if by[k]["n"] else "--"
                     for k in ("narrower", "sibling")]
            st.append(f"{'S3 (exact match only)' if name == 'S3' else name} & " + " & ".join(cells) + " \\\\")
        (d / "stance.tex").write_text(head + "\\begin{tabular}{@{}lcc@{}}\n\\toprule\n"
            "System & Narrower concept & Unstated sibling \\\\\n\\midrule\n" + "\n".join(st)
            + "\n\\bottomrule\n\\end{tabular}\n")
    mac = {"HOneVerdictSOne": "holds" if h1.get("S1", {}).get("holds") else "is not supported",
           "HOneVerdictSTwo": "holds" if h1.get("S2-eager-storekeys", {}).get("holds") else "is not supported"}
    for x, tag in (("S1", "SOne"), ("S2-eager-storekeys", "STwo")):
        if x in h1:
            mac[f"HOneFailed{tag}"] = ", ".join(TEST_NAMES[t] for t, ok in h1[x]["tests"].items() if not ok) or "none"
            for k, nm in (("clean", "Clean"), ("false_per_pref", "False"), ("missed_rate", "Missed")):
                mac[f"HOne{nm}Diff{tag}"] = _n(h1[x]["point"][k], True)
                mac[f"HOne{nm}CI{tag}"] = _ci(h1[x]["ci"][k])
    for name, tag in (("S4", "SFour"), ("S1", "SOne"), ("S2-eager-storekeys", "STwo"), ("Oracle", "Oracle")):
        if name in sy:
            mac[f"Clean{tag}"] = _n(sy[name]["families"]["paper_mix"]["clean"])
            mac[f"FalseCount{tag}"] = str(sy[name]["merges"]["false"])
    if "S1" in res["mem0_description"]:
        d1 = res["mem0_description"]["S1"]
        mac.update(SOneUpdates=str(d1["updates"]), SOneNoopUpdates=str(d1["noop_updates"]), SOneLost=_n(d1["lost"]))
    mac.update(h3_tex(d, head, res))
    # S4 chooser accuracy (run diagnostics, metrics.json) for the primary run and each secondary run given
    for tag, run in (("", R), *((t, (h3_runs or {}).get(k)) for k, _, t in H3_SETTINGS)):
        acc = run["metrics"]["diagnostics"]["S4"]["chooser_accuracy"] if run else None
        if acc is not None:
            mac[f"ChooserAcc{tag or 'Primary'}"] = _n(acc)
    mac.update(paper_macros(res, R, h3_runs or {}))
    mac.update(errors_tex(d, head, res, R))
    pm_dir = (h3_runs or {}).get("personamem")
    if res["H3"]["personamem"] and pm_dir:
        mac.update(pm_macros(res["H3"]["personamem"], pm_dir))
    (d / "macros.tex").write_text(head + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in mac.items()))


def _pct(v: float) -> str:
    return f"{round(100 * v)}\\%"


COST_PASSES = {"S1": ("S1",), "S1-rules": ("S1-rules",), "S2-strict-stateless": ("S2-strict-stateless",),
               "S2-strict-storekeys": ("S2-strict-storekeys",), "S2-eager-stateless": ("S2-eager-stateless",),
               "S2-eager-storekeys": ("S2-eager-storekeys",), "S3": ("fields",), "S4-lookup": ("fields",),
               "S4": ("fields", "S4 embed", "S4 choose")}


def cost(R: dict) -> dict:
    """Model calls and recorded model-seconds per turn, per system, from the run's per-pass call table (table.md §1:
    calls asked × seconds per reply). S4 = fields + embedding + chooser; S3, S4-lookup = fields; S1 = its pass."""
    passes = R["metrics"]["calls"]
    turns = len(R["stmts"])
    out = {"turns": turns, "systems": {}}
    for name, prefixes in COST_PASSES.items():
        ps = [p for p in passes if any(p["pass"].startswith(x) and (x != "S1" or p["pass"] == "S1") for x in prefixes)]
        if name not in R["systems"] or len(ps) != len(prefixes):
            continue
        out["systems"][name] = {"passes": [p["pass"] for p in ps],
                                "calls_per_turn": sum(p["asked"] for p in ps) / turns,
                                "seconds_per_turn": sum(p["asked"] * p["seconds_per_reply"] for p in ps) / turns}
    return out


def errors_tex(d: Path, head: str, res: dict, R: dict) -> dict:
    """s4_errors.tex (merge errors by cause; wrong concept choices by relation to gold) and cost.tex; their macros."""
    fmr = res["failure_modes"]
    ca, rel, fe = fmr["s4_error_causes"], fmr["chooser_wrong_concept"], fmr["field_error_rate"]
    cols = ("field", "concept_shortlist", "concept_chooser", "other")
    rows = [f"{k.capitalize()} & " + " & ".join(str(ca[k][c]) for c in cols) + f" & {sum(ca[k].values())} \\\\"
            for k in ("missed", "false")]
    rel_rows = [f"{k.capitalize()} & {v} \\\\" for k, v in rel.items()]
    (d / "s4_errors.tex").write_text(head + "\\begin{tabular}{@{}lccccc@{}}\n\\toprule\n"
        "Merge error & Field & Shortlist & Chooser & Other & Total \\\\\n\\midrule\n" + "\n".join(rows)
        + "\n\\bottomrule\n\\end{tabular}\n\n\\vspace{4pt}\n\n\\begin{tabular}{@{}lc@{}}\n\\toprule\n"
        f"Wrong concept choice ({sum(rel.values())}), relation to gold & Count \\\\\n\\midrule\n" + "\n".join(rel_rows)
        + "\n\\bottomrule\n\\end{tabular}\n")
    c = res["cost"]
    crow = [f"{k} & {v['calls_per_turn']:.2f} & {v['seconds_per_turn']:.2f} \\\\" for k, v in c["systems"].items()]
    (d / "cost.tex").write_text(head + "\\begin{tabular}{@{}lcc@{}}\n\\toprule\n"
        "System & Model calls per turn & Model-seconds per turn \\\\\n\\midrule\n" + "\n".join(crow)
        + "\n\\bottomrule\n\\end{tabular}\n")
    mac = {"SFourMissedTotal": str(sum(ca["missed"].values())), "SFourFalseTotal": str(sum(ca["false"].values())),
           "ChooserDescendant": str(rel.get("descendant of gold (more specific)", 0)),
           "ChooserOtherDomain": str(rel.get("other top-level domain", 0)),
           "ChooserOtherBranch": str(rel.get("same top-level domain, other branch", 0)), "CostTurns": str(c["turns"])}
    for f in ("context", "holder", "aspect", "intent"):
        mac[f"FieldErrPct{f.capitalize()}"] = f"{100 * fe[f]:.1f}\\%"
    for name, tag in (("S4", "SFour"), ("S1", "SOne"), ("S2-eager-storekeys", "STwo")):
        if name in c["systems"]:
            mac[f"CostSec{tag}"] = f"{c['systems'][name]['seconds_per_turn']:.2f}"
            mac[f"CostCalls{tag}"] = f"{c['systems'][name]['calls_per_turn']:.2f}"
    return mac


def paper_macros(res: dict, R: dict, h3_runs: dict) -> dict:
    """Macros for the abstract, discussion and conclusion (all from this report's results or the runs given)."""
    sy, fmr, H2 = R["systems"], res["failure_modes"], res["H2"]
    mac = {"NUsers": str(len(R["users"]))}
    for name, tag in (("S4", "SFour"), ("S1", "SOne"), ("S2-eager-storekeys", "STwo"), ("S3", "SThree")):
        if name in sy:
            mac[f"Missed{tag}"] = _n(sy[name]["merges"]["missed_rate"])
            mac[f"FalseRate{tag}"] = _n(sy[name]["merges"]["false_per_pref_statement"])
    reph = H2["missed_by_type"]["S3"]["rephrasing"]
    mac.update(RephMissedPctSFour=_pct(reph["a"]["missed_rate"]), RephMissedPctSThree=_pct(reph["b"]["missed_rate"]))
    ca = fmr["s4_error_causes"]
    mac.update(SFourMissedField=str(ca["missed"]["field"]), SFourFalseField=str(ca["false"]["field"]),
               SFourMissedChooser=str(ca["missed"]["concept_chooser"]), SFourFalseChooser=str(ca["false"]["concept_chooser"]),
               ShortlistRecall=_n(fmr["s4_shortlist"]["shortlist_recall"]),
               ChooserAncestor=str(fmr["chooser_wrong_concept"].get("ancestor of gold (more general)", 0)),
               ChooserWrong=str(sum(fmr["chooser_wrong_concept"].values())),
               ChooserPctPrimary=_pct(fmr["s4_shortlist"]["chooser_accuracy"]))
    gaps = [-v["point"]["clean"] for v in H2["clean_by_probe_type"]["S3"].values()]
    mac.update(KBGapMin=f"{min(gaps):.2f}", KBGapMax=f"{max(gaps):.2f}")
    if H2["stance"]:
        st = H2["stance"]
        mac.update(StanceNarrowPctSFour=_pct(st["S4"]["narrower"]["accuracy"]),
                   StanceNarrowPctSThree=_pct(st["S3"]["narrower"]["accuracy"]),
                   StanceNarrowPctOracle=_pct(st["Oracle"]["narrower"]["accuracy"]),
                   StanceSiblingSFour=f"{st['S4']['sibling']['accuracy']:.2f}", StanceSiblingN=str(st["S4"]["sibling"]["n"]))
    for name, tag in (("Sim(p=0.1,q=0.0)", "P"), ("Sim(p=0.0,q=0.1)", "Q")):
        if name in sy:
            f = sy[name]["families"]["paper_mix"]
            mac.update({f"Sim{tag}Stale": _n(f["stale"]), f"Sim{tag}Lost": _n(f["lost"]), f"Sim{tag}Clean": _n(f["clean"])})
    for name, tag in (("S0", "SZero"), ("Oracle", "Oracle")):
        if name in sy:
            mac[f"Stale{tag}"] = _n(sy[name]["families"]["paper_mix"]["stale"])
    cpr = res["closure_precision"]
    for name, tag in (("S4", "SFour"), ("S1", "SOne"), ("S2-eager-storekeys", "STwo")):
        v = cpr["systems"].get(name)
        if v and v["precision"] is not None:
            mac[f"ClosurePrec{tag}"] = _n(v["precision"])
            mac[f"ClosurePrecCI{tag}"] = _ci(v["ci"]).replace("$+", "$")
    llama = h3_runs.get("llama")
    if llama:
        mac["ChooserPctLlama"] = _pct(llama["metrics"]["diagnostics"]["S4"]["chooser_accuracy"])
    pmr = res["H3"]["personamem"]
    if pmr:
        d = [abs(v["point"]["accuracy"]) for by in pmr["paired"].values() for t, v in by.items() if t in PM_TYPES and v]
        mac["PMDiffMaxAbs"] = f"{max(d):.2f}"
    return mac


def pm_macros(pmr: dict, pm_dir: Path) -> dict:
    """PersonaMem (exploratory) macros: S4 accuracy and S4 − X range on the two update types, invalid S2 replies."""
    pairs = [v for by in pmr["paired"].values() for t, v in by.items() if t in PM_TYPES and v]
    diffs = [v["point"]["accuracy"] for v in pairs]
    summ = json.loads((pm_dir / "summary.json").read_text())
    s2 = [json.loads(l) for l in (pm_dir / "decisions" / "S2-eager-storekeys.jsonl").open()]
    return {"PMIntervals": str(len(pairs)),
            "PMIntervalsWithZero": str(sum(v["ci"]["accuracy"][0] <= 0 <= v["ci"]["accuracy"][1] for v in pairs)),
            "PMDiffMin": _n(min(diffs), True), "PMDiffMax": _n(max(diffs), True),
            "PMSFourEvolution": _n(pmr["accuracy"]["S4"]["track_full_preference_evolution"]["accuracy"]),
            "PMSFourReasons": _n(pmr["accuracy"]["S4"]["recalling_the_reasons_behind_previous_updates"]["accuracy"]),
            "PMPersonas": str(len(summ["personas"])), "PMQuestions": str(summ["questions"]),
            "PMTurns": str(len(s2)), "PMSTwoInvalid": str(sum(d.get("status") == "invalid" for d in s2)),
            "PMInvalidTotal": str(summ["calls"]["invalid_replies"])}


def _closure_counts(md: dict, uids: list[str]) -> dict:
    """Closure precision = correct / (correct + false); correct = expected − missed − x closed earlier."""
    exp = sum(len(md[u]["expected"]) for u in uids)
    correct = exp - sum(len(md[u]["missed"]) + len(md[u]["x_closed_earlier"]) for u in uids)
    false = sum(len(md[u]["false"]) for u in uids)
    return {"correct": correct, "false": false,
            "precision": correct / (correct + false) if correct + false else None}


def closure_precision(R: dict, n: int) -> dict:
    """Post-hoc, exploratory (not pre-registered): closure precision per system with a user-level percentile 95%
    CI, and paired S4 − X for the H1 comparators."""
    out = {"systems": {}, "paired": {}}
    for name, e in R["systems"].items():
        md = e["merge_detail"]
        uids = sorted(md)
        pt = _closure_counts(md, uids)
        rng, reps = random.Random(mx.BOOT_SEED), []
        for _ in range(n):
            v = _closure_counts(md, [rng.choice(uids) for _ in uids])["precision"]
            if v is not None:
                reps.append(v)
        reps.sort()
        out["systems"][name] = {**pt, "ci": [reps[int(0.025 * (len(reps) - 1))], reps[int(0.975 * (len(reps) - 1))]]
                                if reps else None}
    s4 = R["systems"]["S4"]["merge_detail"]
    for x in COMPARATORS:
        if x in R["systems"]:
            xm = R["systems"][x]["merge_detail"]
            out["paired"][x] = mx.paired_bootstrap_stat(lambda u: {"precision": _closure_counts(s4, u)["precision"]},
                                                        lambda u: {"precision": _closure_counts(xm, u)["precision"]},
                                                        list(s4), n)
    return out


H3_SETTINGS = (("template", "Template wording, qwen2.5:7b", "Template"), ("llama", "Reworded, llama3.2:3b", "Llama"))


def h3_tex(d: Path, head: str, res: dict) -> dict:
    """h3.tex: H1's clean comparison per secondary run ("pending" until its run is given); returns its macros."""
    mac, rows = {}, []
    for key, label, tag in H3_SETTINGS:
        r = res["H3"][key]
        cells = []
        for x, xt in zip(COMPARATORS, ("SOne", "STwo")):
            v = r.get(x) if r else None
            if r is None:
                cells.append("pending")
            elif v is None:
                cells.append("not in run")
            else:
                cells.append(f"{_n(v['point']['clean'], True)} {_ci(v['ci']['clean'])}")
                mac[f"HThree{tag}Diff{xt}"] = _n(v["point"]["clean"], True)
                mac[f"HThree{tag}CI{xt}"] = _ci(v["ci"]["clean"])
                mac[f"HThree{tag}CleanSFour"] = _n(v["a"]["clean"])
        rows.append(f"{label} & " + " & ".join(cells) + " \\\\")
    (d / "h3.tex").write_text(head + "\\begin{tabular}{@{}l" + "c" * len(COMPARATORS) + "@{}}\n\\toprule\n"
        "Setting & " + " & ".join(f"S4 $-$ {x}" for x in COMPARATORS) + " \\\\\n\\midrule\n"
        + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n")
    return mac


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
    res["H1_verdict"] = {x: (h1_verdict(x, r) if r else None) for x, r in res["H1"].items()}
    res["closure_precision"] = closure_precision(R, args.n_boot)
    res["cost"] = cost(R)
    res["mem0_description"] = {x: {**res["failure_modes"]["mem0"][x],
                                   "lost": R["systems"][x]["families"]["paper_mix"]["lost"]}
                               for x in COMPARATORS if x in res["failure_modes"].get("mem0", {})}
    h3_runs = {"template": load_run(args.template_run) if args.template_run else None,
               "llama": load_run(args.llama_run) if args.llama_run else None,
               "personamem": args.personamem_run.resolve() if args.personamem_run else None}
    res["H3"] = {"template": h3_run(h3_runs["template"], args.n_boot) if h3_runs["template"] else None,
                 "llama": h3_run(h3_runs["llama"], args.n_boot) if h3_runs["llama"] else None,
                 "personamem": personamem(args.personamem_run.resolve(), args.n_boot) if args.personamem_run else None}

    names = {"clean": "clean (paper mix)", "missed_rate": "missed-merge rate", "false_per_pref": "false merges per pref. statement"}
    md = [f"# Pre-registered analysis: {split} ({res['data_root']}), {R['dir'].name}", "",
          f"Generated by `scripts/test_report.py`; do not edit. Paired user-level percentile 95% CIs, {args.n_boot} "
          "resamples, seed 7.", "",
          f"Run complete: {R['summary'].get('complete')} (commit {R['summary']['git']['commit'][:7]}). "
          "H3 parts whose runs were not given are marked pending.", "", "## H1 (primary): S4 vs each comparator; all three tests must hold", "",
          f"The rule, quoted from `docs/preregistration.md` at tag `{PREREG_TAG}`:", "",
          *[f"> {line}" if line else ">" for line in prereg_h1_rule().split("\n")], ""]
    for x, r in res["H1"].items():
        if r is None:
            md += [f"**{x}: not in this run.**", ""]
            continue
        md += [f"**{h1_verdict(x, r)}**", "",
               "| measure | S4 | X | S4 − X | 95% CI | test | result |", "| --- | --- | --- | --- | --- | --- | --- |",
               f"| {names['clean']} | {r['a']['clean']:.3f} | {r['b']['clean']:.3f} | {r['point']['clean']:+.3f} | "
               f"{ci_s(r['ci']['clean'])} | lower > 0 | {r['tests']['clean_above_0']} |",
               f"| {names['false_per_pref']} | {r['a']['false_per_pref']:.3f} | {r['b']['false_per_pref']:.3f} | "
               f"{r['point']['false_per_pref']:+.3f} | {ci_s(r['ci']['false_per_pref'])} | upper < 0 | {r['tests']['false_below_0']} |",
               f"| {names['missed_rate']} | {r['a']['missed_rate']:.3f} | {r['b']['missed_rate']:.3f} | "
               f"{r['point']['missed_rate']:+.3f} | {ci_s(r['ci']['missed_rate'])} | upper < +{MARGIN} | "
               f"{r['tests']['missed_noninferior']} |", ""]
        if x in res["mem0_description"]:
            d = res["mem0_description"][x]
            md += [f"Description only, not a test: {x} answered UPDATE {d['updates']} times, and {d['noop_updates']} of "
                   f"these returned the old memory unchanged (no-op, treated as NONE); its lost-value rate (paper mix) "
                   f"is {d['lost']:.3f}.", ""]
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
    md += ["", "## Cost: model calls and recorded model-seconds per turn (from §1 of the run's table.md)", "",
           f"Turns: {res['cost']['turns']}. Model-seconds = calls asked × recorded seconds per reply, summed over the "
           "system's passes.", "", "| system | passes | calls per turn | model-seconds per turn |", "| --- | --- | --- | --- |",
           *[f"| {k} | {' + '.join(v['passes'])} | {v['calls_per_turn']:.2f} | {v['seconds_per_turn']:.2f} |"
             for k, v in res["cost"]["systems"].items()]]
    cpr = res["closure_precision"]
    md += ["", "## Post-hoc (exploratory, not pre-registered): closure precision", "",
           "Closure precision = correct merges / (correct merges + false merges), where correct merges = expected − "
           "missed − x closed earlier. User-level percentile 95% CIs.", "",
           "| system | correct | false | closure precision | 95% CI |", "| --- | --- | --- | --- | --- |",
           *[f"| {k} | {v['correct']} | {v['false']} | {v['precision']:.3f} | [{v['ci'][0]:.3f}, {v['ci'][1]:.3f}] |"
             if v["precision"] is not None else f"| {k} | {v['correct']} | {v['false']} | – | – |"
             for k, v in cpr["systems"].items()], "",
           "| S4 − X | diff | 95% CI |", "| --- | --- | --- |",
           *[f"| {x} | {v['point']['precision']:+.3f} | {ci_s(v['ci']['precision'])} |" for x, v in cpr["paired"].items()], ""]
    out = (args.out or R["dir"]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "test_report.md").write_text("\n".join(md))
    (out / "test_report.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    write_tex(out / "tables", res, R, h3_runs)
    print((out / "test_report.md").read_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
