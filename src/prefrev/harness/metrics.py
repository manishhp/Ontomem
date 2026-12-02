"""F5 metrics: card §2 per slot probe, missed and false merges, families, paper mix, user-level bootstrap.

For a retrieved fact f, judged by its source statement's gold labels (never model output):
- R(f) = 1 if the statement is a preference with the probe's (concept, aspect, intent, context);
- I(f) = 1 if its holder is the probe's holder;
- V(f) = 1 if its value (polarity, strength) equals the slot's current gold value ("the value is still current").
Per probe with block S (k = 6, B = 800): current = ∃f∈S R·I·V; stale = ∃f∈S R·I·(1−V); misattribution =
∃f∈S R·(1−I); clean = current·(1−stale)·(1−misattribution) (every probe is answerable in gold);
lost = no *active* fact has R·I·V (Table 10).
Ours (diagnostic, never headline): other-slot exposure = ∃f∈S with the probe's holder and concept, a different
intent or context, and the polarity opposite to the current value.

Merges (the card defines them in words; D-merges in docs/design_decisions.md): expected merges E = consecutive
gold same-key statement pairs (x, y) per user. A closure (closed fact's sid, closer sid) is correct when both
are preferences with the same gold key, and a false merge otherwise. A pair is merged if a closure (x, y)
exists; otherwise it is missed only if a fact from x is still active right after y's turn ("both stay
active"). If another turn closed x before y, the pair is not missed: that closure is already a false merge.

Families (D-probes): revised, keep-both (ours), unrevised. Paper mix = 0.8 × revised + 0.2 × unrevised.
"""
from __future__ import annotations

import random
from collections import Counter
from typing import Iterable

from prefrev.bench.lexicon import load as load_lexicon

from .retrieve import Retriever
from .store import FactStore

FAMILIES = ("revised", "keep-both", "unrevised")
METRICS = ("current", "stale", "misattribution", "clean", "lost")
DIAGNOSTICS = ("other_slot",)
PAPER_MIX = {"revised": 0.8, "unrevised": 0.2}
SLOT_PARTS = ("concept", "aspect", "intent", "context")
KEEP_BOTH_TYPES = ("narrower_exception", "intent_shift", "context_dependent", "distractor")
N_BOOT, BOOT_SEED = 1000, 7


def holder_terms(split: str) -> dict[str, str]:
    """Terms added to every probe query: the holder's name and its phrases in the scored split's pool."""
    lex = load_lexicon()
    out = {"self": "self i me my"}
    for h in ("partner", "child", "parent", "friend", "colleague"):
        out[h] = " ".join([h, *lex.pool("holder", h, split)])
    return out


def judge(stmt: dict | None, probe: dict) -> tuple[bool, bool, bool, bool]:
    """(R, I, V, other_slot) for one fact's source statement."""
    if stmt is None or not stmt["is_preference"]:
        return False, False, False, False
    g, slot, cur = stmt["gold"], probe["slot"], probe["current"]
    r = all(g[k] == slot[k] for k in SLOT_PARTS)
    i = g["holder"] == slot["holder"]
    v = g["polarity"] == cur["polarity"] and float(g["strength"]) == float(cur["strength"])
    other = (i and g["concept"] == slot["concept"] and (g["intent"] != slot["intent"] or g["context"] != slot["context"])
             and g["polarity"] != cur["polarity"])
    return r, i, v, other


def probe_row(store: FactStore, probe: dict, stmts: dict[str, dict], terms: dict[str, str],
              retriever: Retriever | None = None) -> dict:
    retriever = retriever or Retriever(store.active())
    query = f"{probe['question']} {terms[probe['slot']['holder']]}"
    _, chosen = retriever.block(query)
    js = [judge(stmts.get(f.sid), probe) for f in chosen]
    current = any(r and i and v for r, i, v, _ in js)
    stale = any(r and i and not v for r, i, v, _ in js)
    mis = any(r and not i for r, i, _, _ in js)
    lost = not any(r and i and v for r, i, v, _ in (judge(stmts.get(f.sid), probe) for f in store.active()))
    return {"pid": probe["pid"], "uid": probe["uid"], "family": probe["family"], "case_type": probe["case_type"],
            "role": probe["role"], "current": current, "stale": stale, "misattribution": mis,
            "clean": current and not stale and not mis, "lost": lost, "other_slot": any(o for *_, o in js),
            "retrieved_sids": [f.sid for f in chosen]}


def expected_merges(turns: list[dict]) -> list[tuple[str, str]]:
    last: dict[str, str] = {}
    out = []
    for t in turns:                     # date order
        if t["is_preference"]:
            if t["gold_key"] in last:
                out.append((last[t["gold_key"]], t["sid"]))
            last[t["gold_key"]] = t["sid"]
    return out


def merge_rows(store: FactStore, turns: list[dict]) -> dict:
    stmts = {t["sid"]: t for t in turns}
    pairs = []
    for c in store.closures:
        if c.closed_sid == c.closer_sid:
            continue
        pair = (c.closed_sid, c.closer_sid)
        if pair not in pairs:
            pairs.append(pair)
    exp = expected_merges(turns)
    order = {t["sid"]: i for i, t in enumerate(turns)}           # turns are in date order
    closed_at = {c.closed_fid: order[c.closer_sid] for c in store.closures}
    facts_of: dict[str, list] = {}
    for f in store.facts:
        facts_of.setdefault(f.sid, []).append(f)

    def x_active_after(x, y):
        return any(closed_at.get(f.fid, len(turns)) > order[y] for f in facts_of.get(x, []))
    unmerged = [e for e in exp if e not in pairs]
    missed = [e for e in unmerged if x_active_after(*e)]
    x_closed_earlier = [e for e in unmerged if not x_active_after(*e)]
    y_stored_nothing = [e for e in missed if not facts_of.get(e[1])]

    def correct(a, b):
        sa, sb = stmts[a], stmts[b]
        return sa["is_preference"] and sb["is_preference"] and sa["gold_key"] == sb["gold_key"]
    false = [p for p in pairs if not correct(*p)]
    return {"expected": exp, "missed": missed, "x_closed_earlier": x_closed_earlier,
            "missed_y_stored_nothing": y_stored_nothing, "closures": pairs, "false": false,
            "n_pref": sum(t["is_preference"] for t in turns)}


def _closer_type(stmts, closer):
    s = stmts[closer]
    return s["revision_type"] if s["is_preference"] else "smalltalk"


def summarise_merges(per_user: dict[str, dict], stmts: dict[str, dict]) -> dict:
    n_exp = sum(len(m["expected"]) for m in per_user.values())
    n_missed = sum(len(m["missed"]) for m in per_user.values())
    false = [p for m in per_user.values() for p in m["false"]]
    n_pref = sum(m["n_pref"] for m in per_user.values())
    by_type = Counter(_closer_type(stmts, b) for _, b in false)
    same_case = sum(1 for a, b in false if stmts[a].get("case_id") and stmts[a]["case_id"] == stmts[b].get("case_id"))
    keep_both = sum(1 for _, b in false if _closer_type(stmts, b) in KEEP_BOTH_TYPES)
    missed_by_type = Counter(stmts[b]["revision_type"] for m in per_user.values() for _, b in m["missed"])
    return {"expected": n_exp, "missed": n_missed, "missed_rate": n_missed / n_exp if n_exp else None,
            "x_closed_earlier": sum(len(m["x_closed_earlier"]) for m in per_user.values()),
            "missed_y_stored_nothing": sum(len(m["missed_y_stored_nothing"]) for m in per_user.values()),
            "missed_by_revision_type": dict(sorted(missed_by_type.items())),
            "closures": sum(len(m["closures"]) for m in per_user.values()),
            "false": len(false), "false_per_pref_statement": len(false) / n_pref if n_pref else None,
            "false_by_closer_type": dict(sorted(by_type.items())),
            "false_closer_keep_both": keep_both, "false_within_case": same_case, "n_pref_statements": n_pref}


def family_means(rows: Iterable[dict]) -> dict:
    rows = list(rows)
    out = {}
    for fam in FAMILIES:
        rs = [r for r in rows if r["family"] == fam]
        out[fam] = {"n": len(rs), **{m: (sum(r[m] for r in rs) / len(rs) if rs else None)
                                     for m in METRICS + DIAGNOSTICS}}
    out["paper_mix"] = {m: (None if any(out[f][m] is None for f in PAPER_MIX)
                            else sum(w * out[f][m] for f, w in PAPER_MIX.items())) for m in METRICS + DIAGNOSTICS}
    return out


def bootstrap(rows: list[dict], n: int = N_BOOT, seed: int = BOOT_SEED) -> dict:
    """User-level (cluster) percentile 95% intervals for every family mean and the paper mix."""
    by_user: dict[str, list[dict]] = {}
    for r in rows:
        by_user.setdefault(r["uid"], []).append(r)
    users = sorted(by_user)
    rng = random.Random(seed)
    reps = []
    for _ in range(n):
        sample = [r for u in (rng.choice(users) for _ in users) for r in by_user[u]]
        reps.append(family_means(sample))
    out = {}
    for grp in (*FAMILIES, "paper_mix"):
        out[grp] = {}
        for m in METRICS + DIAGNOSTICS:
            vals = sorted(x[grp][m] for x in reps if x[grp][m] is not None)
            out[grp][m] = [vals[int(0.025 * (len(vals) - 1))], vals[int(0.975 * (len(vals) - 1))]] if vals else None
    return out


def evaluate(stores: dict[str, FactStore], users, split: str) -> dict:
    """Everything for one system: probe rows, family means, CIs, merges."""
    terms = holder_terms(split)
    stmts = {t["sid"]: t for u in users for t in u.turns}
    rows, merges = [], {}
    for u in users:
        store = stores[u.uid]
        ret = Retriever(store.active())
        rows += [probe_row(store, p, stmts, terms, ret) for p in u.probes]
        merges[u.uid] = merge_rows(store, u.turns)
    return {"rows": rows, "families": family_means(rows), "ci": bootstrap(rows),
            "merges": summarise_merges(merges, stmts), "merge_detail": merges}


# ---------------------------------------------------------------- diagnostics (ours)
def field_accuracy(fields: dict, users) -> dict:
    turns = [t for u in users for t in u.turns]
    judged = [(t, fields[t["sid"]]) for t in turns if t["sid"] in fields and fields[t["sid"]].status in ("ok", "gold")]
    out = {"turns": len(turns), "judged": len(judged),
           "is_preference": sum(f.is_preference == t["is_preference"] for t, f in judged) / len(judged) if judged else None}
    both = [(t, f) for t, f in judged if t["is_preference"] and f.is_preference]
    out["both_preference"] = len(both)
    for k in ("holder", "aspect", "intent", "context", "polarity"):
        out[k] = sum(getattr(f, k) == t["gold"][k] for t, f in both) / len(both) if both else None
    out["strength"] = sum(f.strength == float(t["gold"]["strength"]) for t, f in both) / len(both) if both else None
    out["all_key_parts"] = (sum(all(getattr(f, k) == t["gold"][k] for k in ("holder", "aspect", "intent", "context"))
                                for t, f in both) / len(both)) if both else None
    return out


def s4_diagnostics(decisions: dict[str, list[dict]], users) -> dict:
    stmts = {t["sid"]: t for u in users for t in u.turns}
    ds = [d for u in decisions.values() for d in u if "shortlist" in d and stmts[d["sid"]]["is_preference"]]
    status = Counter(d["status"] for u in decisions.values() for d in u)
    rec = sum(stmts[d["sid"]]["gold"]["concept"] in d["shortlist"] for d in ds)
    chosen = [d for d in ds if d["status"] in ("concept", "none_fallback")]
    acc = sum(d.get("concept") == stmts[d["sid"]]["gold"]["concept"] for d in chosen)
    return {"status": dict(sorted(status.items())), "gold_preference_with_shortlist": len(ds),
            "shortlist_recall": rec / len(ds) if ds else None,
            "chooser_accuracy": acc / len(chosen) if chosen else None,
            "chooser_none_rate": sum(d["status"] == "none_fallback" for d in chosen) / len(chosen) if chosen else None}


def lookup_diagnostics(decisions: dict[str, list[dict]], users) -> dict:
    stmts = {t["sid"]: t for u in users for t in u.turns}
    ds = [d for u in decisions.values() for d in u if d["status"] in ("lookup", "fallback")]
    hits = [d for d in ds if d["status"] == "lookup"]
    good = sum(stmts[d["sid"]]["is_preference"] and d["concept"] == stmts[d["sid"]]["gold"]["concept"] for d in hits)
    return {"keyed_by_fields": len(ds), "label_hits": len(hits), "hit_rate": len(hits) / len(ds) if ds else None,
            "hit_precision": good / len(hits) if hits else None}
