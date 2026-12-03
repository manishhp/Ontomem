"""Failure modes counted from a run (pre-registration §6): chooser errors by hierarchy relation, field error
rates, S4 merge errors by cause, Mem0 no-op UPDATEs and combined memories, clean by probe type, misattribution.
Used by scripts/prereg_failure_modes.py (dev, named in advance) and scripts/test_report.py (test)."""
from __future__ import annotations

from collections import Counter

from prefrev import ontology as o

from . import metrics as mx
from .replay import load_decisions


def relation(chosen: str, gold: str) -> str:
    """How a wrongly chosen concept relates to the gold concept in the SKOS hierarchy."""
    up_g, up_c = o.up(o.PRC[gold]), o.up(o.PRC[chosen])
    if o.PRC[chosen] in up_g:
        return "ancestor of gold (more general)"
    if o.PRC[gold] in up_c:
        return "descendant of gold (more specific)"
    if set(up_g) & set(up_c):
        return "same top-level domain, other branch"
    return "other top-level domain"


def count(run, metrics: dict, stmts: dict) -> dict:
    systems = metrics["systems"]
    s4_dec = load_decisions(run, "S4")
    rel = Counter()
    for sid, d in s4_dec.items():
        s = stmts[sid]
        if s["is_preference"] and d["status"] == "concept" and d["concept"] != s["gold"]["concept"]:
            rel[relation(d["concept"], s["gold"]["concept"])] += 1
    fields = metrics["diagnostics"]["fields"]
    field_err = {k: round(1 - fields[k], 3) for k in ("holder", "aspect", "intent", "context", "polarity", "strength",
                                                       "all_key_parts")}
    s4 = metrics["diagnostics"]["S4"]
    mem0 = {}
    for name in ("S1", "S1-rules"):
        if name not in systems:
            continue
        ups = noop = 0
        for d in load_decisions(run, name).values():
            ups += sum(it["event"] == "UPDATE" for it in d.get("items", []))
            noop += sum(a[0] == "UPDATE_noop" for a in d.get("applied", []))
        mem0[name] = {"updates": ups, "noop_updates": noop, "combined_memories": systems[name]["merges"]["combines"]}
    probes = {n: {t: v["clean"] for t, v in mx.by_revision_type(systems[n], stmts)["probes"].items()}
              for n in ("S0", "S3", "S4", "Oracle") if n in systems}
    misattr = {n: round(e["families"]["paper_mix"]["misattribution"], 3) for n, e in systems.items()}
    causes = mx.s4_error_causes(s4_dec, systems["S4"]["merge_detail"], stmts)["counts"]
    return {"chooser_wrong_concept": dict(rel.most_common()), "field_error_rate": field_err,
            "s4_shortlist": {"shortlist_recall": s4["shortlist_recall"], "chooser_accuracy": s4["chooser_accuracy"],
                             "none_rate": s4["chooser_none_rate"]},
            "s4_error_causes": causes, "mem0": mem0, "clean_by_probe_type": probes, "misattribution": misattr}


def markdown(res: dict) -> list[str]:
    rel, s4, causes, probes = (res["chooser_wrong_concept"], res["s4_shortlist"], res["s4_error_causes"],
                               res["clean_by_probe_type"])
    first = next(iter(probes.values()))
    return [f"## 1. S4 chooser: wrong concept vs gold ({sum(rel.values())} wrong choices)", "",
            "| relation | count |", "| --- | --- |", *[f"| {k} | {v} |" for k, v in rel.items()], "",
            f"Shortlist recall {s4['shortlist_recall']:.3f}, chooser accuracy {s4['chooser_accuracy']:.3f}, "
            f"NONE rate {s4['none_rate']:.4f}.", "",
            "## 2. Field extraction error rate (shared by S3, S4, S4-lookup)", "",
            "| field | error rate |", "| --- | --- |", *[f"| {k} | {v:.3f} |" for k, v in res["field_error_rate"].items()], "",
            "## 3. S4 merge errors by cause", "", "| kind | field | concept: shortlist | concept: chooser | other |",
            "| --- | --- | --- | --- | --- |",
            *[f"| {k} | {c['field']} | {c['concept_shortlist']} | {c['concept_chooser']} | {c['other']} |"
              for k, c in causes.items()],
            "", "## 4. Mem0 (S1, S1-rules)", "", "| system | UPDATE items | no-op UPDATEs (treated as NONE) | combined memories |",
            "| --- | --- | --- | --- |",
            *[f"| {n} | {m['updates']} | {m['noop_updates']} | {m['combined_memories']} |" for n, m in res["mem0"].items()],
            "", "## 5. Clean by probe type", "", "| system | " + " | ".join(first) + " |",
            "| --- | " + " | ".join("---" for _ in first) + " |",
            *[f"| {n} | " + " | ".join(f"{v:.2f}" for v in p.values()) + " |" for n, p in probes.items()], "",
            "## 6. Misattribution (paper mix), every system", "", "| system | misattribution |", "| --- | --- |",
            *[f"| {n} | {v:.3f} |" for n, v in res["misattribution"].items()], ""]
