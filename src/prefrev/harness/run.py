"""F5 harness run: every system over the same users, then metrics, tables and example errors. No file IO here
except through write_outputs()."""
from __future__ import annotations

import json
import random
import time
from datetime import datetime
from pathlib import Path

from prefrev import ontology as o
from prefrev.ask import RunStats
from prefrev.store import InvalidPreference, Key, Pref, Store

from . import fields as fx
from . import metrics as mx
from .context import Ctx
from .systems import gold, s0, s1, s2, s3, s4, s4_lookup

DEFAULT_SIMS = ((0.1, 0.0), (0.0, 0.1), (0.05, 0.05))
ONTOLOGY_SYSTEMS = ("S4", "S4-lookup", "Oracle")
# stats buckets (ctx.stats) behind each pass row of the calls table
PASSES = {
    "fields (shared: S3, S4, S4-lookup)": ["fields"],
    "S1": ["S1-extract", "S1"], "S1-rules": ["S1-rules-extract", "S1-rules"],
    **{f"S2-{w}-{v}": [f"S2-{w}-{v}"] for w in ("strict", "eager") for v in ("stateless", "storekeys")},
    "S4 embed (nomic)": ["s4_embed"], "S4 choose": ["s4_choose"],
}
# systems a run may leave out (prereg: the llama3.2:3b run drops S1-rules and the S2-strict variants); S0, S3,
# S4, S4-lookup, Oracle and the Sims always run
OPTIONAL = ("S1", "S1-rules", "S2-strict-stateless", "S2-strict-storekeys", "S2-eager-stateless", "S2-eager-storekeys")
MODEL_BASED = ("S1", "S1-rules", "S2-strict-stateless", "S2-strict-storekeys", "S2-eager-stateless",
               "S2-eager-storekeys", "S3", "S4", "S4-lookup")


class PassTimer:
    """Recorder deltas (model calls, cache hits, timed seconds) over one pass."""

    def __init__(self, ctx: Ctx):
        self.recs = list(ctx.chat.values()) + ([ctx.embed] if ctx.embed else [])

    def _snap(self):
        return [(r.model_calls, r.hits, r.seconds, r.timed_replies) for r in self.recs]

    def __enter__(self):
        self.t0, self.s0 = time.perf_counter(), self._snap()
        return self

    def __exit__(self, *exc):
        s1 = self._snap()
        d = [sum(b[i] - a[i] for a, b in zip(self.s0, s1)) for i in range(4)]
        self.result = {"model_calls": d[0], "cache_hits": d[1],
                       "seconds_per_reply": round(d[2] / d[3], 3) if d[3] else None,
                       "wall_seconds": round(time.perf_counter() - self.t0, 1)}
        return False


def run(users, ctx: Ctx, sims=DEFAULT_SIMS, log=print, skip=()) -> dict:
    bad = set(skip) - set(OPTIONAL)
    if bad:
        raise ValueError(f"cannot skip {sorted(bad)}; optional systems: {OPTIONAL}")
    stores: dict[str, dict] = {}
    decisions: dict[str, dict] = {}
    timing: dict[str, dict] = {}

    def system(name, fn, timer_name=None):
        if name in skip:
            log(f"{name}: skipped")
            return
        stores[name], decisions[name] = {}, {}
        with PassTimer(ctx) as t:
            for u in users:
                stores[name][u.uid], decisions[name][u.uid] = fn(u, ctx)
        if timer_name:
            timing[timer_name] = t.result
        log(f"{name}: done ({t.result})")

    system("S0", s0.run)
    with PassTimer(ctx) as t:
        fx.run_pass(users, ctx)
    timing["fields (shared: S3, S4, S4-lookup)"] = t.result
    log(f"fields: done ({t.result})")
    for rules in (False, True):
        system(*s1.make(rules), timer_name="S1-rules" if rules else "S1")
    for w in ("strict", "eager"):
        for v in ("stateless", "storekeys"):
            name, fn = s2.make(w, v)
            system(name, fn, timer_name=name)
    system("S3", s3.run)
    system("S4-lookup", s4_lookup.run)
    with PassTimer(ctx) as t:
        s4.prepare(users, ctx)
    timing["S4 embed (nomic)"] = t.result
    log(f"S4 embed: done ({t.result})")
    system("S4", s4.run, timer_name="S4 choose")
    system("Oracle", gold.oracle)
    for p, q in sims:
        system(*gold.make_sim(p, q))

    evals = {name: mx.evaluate(stores[name], users, ctx.split) for name in stores}
    for name, e in evals.items():     # D-scoring: Mem0 memories that combine old and new (0 for keyed systems)
        e["merges"]["combines"] = (s1.combines([d for ds in decisions[name].values() for d in ds])
                                   if name in ("S1", "S1-rules") else 0)
    diag = {"fields": mx.field_accuracy(ctx.fields, users),
            "S4": mx.s4_diagnostics(decisions["S4"], users),
            "S4-lookup": mx.lookup_diagnostics(decisions["S4-lookup"], users),
            "shacl": {n: shacl_check(decisions[n], users) for n in ONTOLOGY_SYSTEMS}}
    calls = calls_table_rows(ctx, timing)
    return {"stores": stores, "decisions": decisions, "evals": evals, "diagnostics": diag, "calls": calls,
            "errors": {n: sample_errors(n, evals[n], decisions[n], stores[n], users) for n in MODEL_BASED
                       if n in evals}}


def calls_table_rows(ctx: Ctx, timing: dict) -> list[dict]:
    rows = []
    for name, buckets in PASSES.items():
        if not any(b in ctx.stats for b in buckets) and name not in timing:
            continue                                     # a skipped system: no row
        st = [ctx.stats[b] for b in buckets if b in ctx.stats]
        rows.append({"pass": name, "asked": sum(s.asked for s in st), "retried": sum(s.retried for s in st),
                     "failures": sum(s.failed for s in st),
                     "invalid": sum(s.invalid_replies for s in st), "transport_errors": sum(s.transport_errors for s in st),
                     **timing.get(name, {})})
    return rows


def combined_stats(ctx: Ctx) -> RunStats:
    out = RunStats()
    for s in ctx.stats.values():
        out.asked += s.asked
        out.answered += s.answered
        out.retried += s.retried
        out.transport_errors += s.transport_errors
        out.invalid_replies += s.invalid_replies
        out.failures += s.failures
    return out


# ---------------------------------------------------------------- SHACL over ontology-keyed facts
def shacl_check(decisions: dict[str, list[dict]], users) -> dict:
    """Replay each user's ontology-keyed facts into the RDF Store (validate=False) and run SHACL once per user."""
    stmts = {t["sid"]: t for u in users for t in u.turns}
    checked = rejected_users = phrase_keyed = 0
    reports = []
    for u in users:
        store = Store(validate=False)
        for d in decisions[u.uid]:
            k = d.get("key")
            if not k:
                continue
            if k[0] == "onto":
                _, h, c, a, i, x = k
                f = d["fields"]
                pol, strength = f["polarity"], f["strength"]
            elif k[0] == "gold":
                h, c, a, i, x = k[1].split("|")
                g = stmts[d["sid"]]["gold"]
                pol, strength = g["polarity"], g["strength"]
            else:
                phrase_keyed += 1
                continue
            t = stmts[d["sid"]]
            store.add(Pref(Key(o.HLD[h], o.PRC[c], o.ASP[a], o.INT[i], o.CTX[x]), o.POL[pol], float(strength),
                           datetime.fromisoformat(t["date"])), t["text"], d["sid"])
            checked += 1
        try:
            store.check()
        except InvalidPreference as e:
            rejected_users += 1
            reports.append({"uid": u.uid, "report": str(e)[:2000]})
    return {"ontology_facts_checked": checked, "users_rejected": rejected_users, "phrase_keyed_facts": phrase_keyed,
            "reports": reports}


# ---------------------------------------------------------------- example errors
def sample_errors(name: str, ev: dict, decisions: dict, stores: dict, users, n: int = 5, seed: int = 7) -> list[dict]:
    stmts = {t["sid"]: t for u in users for t in u.turns}
    dec = {d["sid"]: d for ds in decisions.values() for d in ds}
    pool = []
    for uid, m in sorted(ev["merge_detail"].items()):
        pool += [("missed merge", a, b) for a, b in m["missed"]]
        pool += [("false merge", a, b) for a, b in m["false"]]
    pool += [("lost current value", r["pid"]) for r in ev["rows"] if r["lost"]]
    picked = random.Random(seed).sample(pool, min(n, len(pool)))

    def st(sid):
        t = stmts[sid]
        return {"sid": sid, "date": t["date"], "text": t["text"], "gold_key": t["gold_key"],
                "gold_value": None if not t["is_preference"] else f"{t['gold']['polarity']} {t['gold']['strength']}",
                "revision_type": t["revision_type"], "system": _brief(dec.get(sid))}
    out = []
    probes = {p["pid"]: p for u in users for p in u.probes}
    for e in picked:
        if e[0] == "lost current value":
            p = probes[e[1]]
            cur = p["current"]["sid"]
            closers = [c for c in stores[p["uid"]].closures if c.closed_sid == cur]
            out.append({"kind": e[0], "probe": {"pid": p["pid"], "question": p["question"], "key": p["key"],
                                                "family": p["family"]},
                        "statements": [st(cur)] + [st(c.closer_sid) for c in closers if c.closer_sid != cur]})
        else:
            out.append({"kind": e[0], "statements": [st(e[1]), st(e[2])]})
    return out


def _brief(d: dict | None) -> dict | None:
    if d is None:
        return None
    keep = ("status", "key", "concept", "shortlist", "facts", "items", "applied", "shown", "reason")
    out = {k: d[k] for k in keep if k in d}
    if d.get("fields"):
        f = d["fields"]
        out["fields"] = {k: f[k] for k in ("is_preference", "holder", "phrase", "aspect", "intent", "context")}
    if d.get("raw") is not None:
        out["raw"] = d["raw"][:400]
    return out


# ---------------------------------------------------------------- tables
def _f(x, nd=3):
    return "–" if x is None else f"{x:.{nd}f}" if isinstance(x, float) else str(x)


def table(res: dict, header: str) -> str:
    ev, calls, diag = res["evals"], res["calls"], res["diagnostics"]
    out = [header, "", "## 1. Model calls", "",
           "| pass | model calls | retries | failures | invalid answers | transport errors | s per call |",
           "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in calls:
        out.append(f"| {r['pass']} | {r['asked']} | {r['retried']} | {r['failures']} | {r['invalid']} | "
                   f"{r['transport_errors']} | {_f(r.get('seconds_per_reply'))} |")
    out += ["", "Model calls = questions asked (identical requests count each time; S1-rules repeats S1's extraction, "
            "served from the cache). Seconds per call = recorded model time per reply, the same on replay. "
            "Live calls vs cache hits per run are in summary.json (`calls_by_pass`).", "",
            "## 2. Merges (card §2 in words; operational rule D-merges)", "",
            "| system | expected | missed | missed rate | x closed earlier (not missed) | false | false per pref. statement | false: closer is keep-both | false within case | combined memories |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for n, e in ev.items():
        m = e["merges"]
        out.append(f"| {n} | {m['expected']} | {m['missed']} | {_f(m['missed_rate'])} | {m['x_closed_earlier']} | {m['false']} | "
                   f"{_f(m['false_per_pref_statement'])} | {m['false_closer_keep_both']} | {m['false_within_case']} | {m.get('combines', 0)} |")
    out += ["", "## 3. Paper-comparable mix (0.8 × revised + 0.2 × unrevised), user-level 95% CI", "",
            "| system | current | stale | misattribution | clean | clean 95% CI | lost |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for n, e in ev.items():
        f, ci = e["families"]["paper_mix"], e["ci"]["paper_mix"]["clean"]
        out.append(f"| {n} | {_f(f['current'])} | {_f(f['stale'])} | {_f(f['misattribution'])} | {_f(f['clean'])} | "
                   f"{'–' if ci is None else f'[{ci[0]:.3f}, {ci[1]:.3f}]'} | {_f(f['lost'])} |")
    out += ["", "## 4. Per probe family (keep-both is ours; other-slot exposure is ours, diagnostic only)", "",
            "| system | family | n | current | stale | misattribution | clean | lost | other-slot (ours) |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for n, e in ev.items():
        for fam in mx.FAMILIES:
            f = e["families"][fam]
            out.append(f"| {n} | {fam} | {f['n']} | " + " | ".join(_f(f[m]) for m in mx.METRICS + mx.DIAGNOSTICS) + " |")
    out += ["", "## 5. Diagnostics (ours)", "", "Field extraction vs gold (shared by S3, S4, S4-lookup):", "",
            "```", json.dumps(diag["fields"], indent=1), "```", "", "S4 shortlist and chooser:", "", "```",
            json.dumps(diag["S4"], indent=1), "```", "", "S4-lookup:", "", "```", json.dumps(diag["S4-lookup"], indent=1),
            "```", "", "SHACL over ontology-keyed facts (once per user):", "", "| system | facts checked | users rejected | phrase-keyed facts (not ontology) |",
            "| --- | --- | --- | --- |"]
    for n, s in diag["shacl"].items():
        out.append(f"| {n} | {s['ontology_facts_checked']} | {s['users_rejected']} | {s['phrase_keyed_facts']} |")
    return "\n".join(out) + "\n"


def errors_md(res: dict, header: str) -> str:
    out = [header, ""]
    for name, errs in res["errors"].items():
        out += [f"## {name}", ""]
        if not errs:
            out += ["No missed merges, false merges or lost values.", ""]
        for i, e in enumerate(errs, 1):
            out += [f"### {i}. {e['kind']}", ""]
            if "probe" in e:
                p = e["probe"]
                out += [f"Probe {p['pid']} ({p['family']}): \"{p['question']}\" on `{p['key']}`", ""]
            for s in e["statements"]:
                out += [f"- **{s['sid']}** ({s['date']}, {s['revision_type']}): \"{s['text']}\"",
                        f"  - gold: `{s['gold_key']}`, {s['gold_value']}",
                        f"  - {name}: `{json.dumps(s['system'], ensure_ascii=False)}`"]
            out.append("")
    return "\n".join(out)


def write_outputs(res: dict, out: Path, header: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "decisions").mkdir(exist_ok=True)
    for name, per_user in res["decisions"].items():
        safe = name.replace("(", "_").replace(")", "").replace("=", "").replace(",", "_")
        with (out / "decisions" / f"{safe}.jsonl").open("w") as f:
            for uid in sorted(per_user):
                for d in per_user[uid]:
                    f.write(json.dumps({"uid": uid, **d}, ensure_ascii=False) + "\n")
    metrics = {n: {k: v for k, v in e.items() if k != "merge_detail"} | {"merge_detail": e["merge_detail"]}
               for n, e in res["evals"].items()}
    (out / "metrics.json").write_text(json.dumps({"calls": res["calls"], "diagnostics": res["diagnostics"],
                                                  "systems": metrics}, indent=1, ensure_ascii=False, default=str) + "\n")
    (out / "table.md").write_text(table(res, header))
    (out / "errors.md").write_text(errors_md(res, header.replace("# ", "# Example errors: ", 1)))
