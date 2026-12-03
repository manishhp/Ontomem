"""Stance probes scored from stored facts (ours; secondary, descriptive). Probes: prefrev.bench.stance_probes.

- S4 and Oracle: the user's active facts with ontology keys go into a prefrev.store.Store (polarity and strength
  from S4's extracted fields, or from gold for Oracle), and Store.stance answers the probe's slot at asked_at.
- S3 (no hierarchy): exact match only. The active fact keyed ("s3", holder, aspect, intent, context,
  normalised probe phrase), if any, gives its extracted polarity; otherwise no answer.
A probe is correct when the polarity matches (MIXED or no answer is wrong). Inferred-flag and strength agreement
are reported alongside. CIs: user-level bootstrap.
"""
from __future__ import annotations

import random
from datetime import datetime

from prefrev import ontology as o
from prefrev.bench.stance_probes import key_of, local
from prefrev.store import Key, Pref, Store

from .fields import norm_phrase

SYSTEMS = ("S3", "S4", "Oracle")


def _fact_value(system: str, d: dict, stmt: dict):
    if system == "Oracle":
        return stmt["gold"]["polarity"], float(stmt["gold"]["strength"])
    f = d.get("fields") or {}
    return f.get("polarity"), f.get("strength")


def _onto(system: str, key) -> tuple | None:
    if system == "S4" and key and key[0] == "onto":
        return key[1:]
    if system == "Oracle" and key and key[0] == "gold":
        h, c, a, i, x = key[1].split("|")
        return h, c, a, i, x
    return None


def answer(system: str, probe: dict, store, decisions: dict, stmts: dict) -> dict:
    """{polarity, inferred, strength} or {polarity: None} when the system has no answer."""
    at = datetime.fromisoformat(probe["asked_at"])
    active = [f for f in store.facts if f.date <= probe["asked_at"] and (f.valid_to is None or f.valid_to > probe["asked_at"])]
    sl = probe["slot"]
    if system == "S3":
        want = ("s3", sl["holder"], sl["aspect"], sl["intent"], sl["context"], norm_phrase(probe["phrase"]))
        hit = [f for f in active if f.key == want]
        if not hit:
            return {"polarity": None}
        f = max(hit, key=lambda f: f.date)
        pol, strength = _fact_value(system, decisions[f.sid], stmts[f.sid])
        return {"polarity": pol, "inferred": False, "strength": strength}
    s = Store(validate=False)
    for f in sorted(active, key=lambda f: (f.date, f.fid)):
        k = _onto(system, f.key)
        if k is None:
            continue
        pol, strength = _fact_value(system, decisions.get(f.sid, {}), stmts[f.sid])
        if pol not in ("likes", "dislikes", "neutral") or strength is None:
            continue
        h, c, a, i, x = k
        s.add(Pref(Key(o.HLD[h], o.PRC[c], o.ASP[a], o.INT[i], o.CTX[x]), o.POL[pol], float(strength),
                   datetime.fromisoformat(f.date)), f.text, f.sid)
    k = key_of(sl)
    st = s.stance(k.holder, k.concept, k.aspect, k.intent, k.context, at=at)
    if st is None:
        return {"polarity": None}
    return {"polarity": local(st.polarity), "inferred": st.inferred, "strength": st.confidence}


def score(system: str, probes: list[dict], stores: dict, decisions: dict, stmts: dict) -> list[dict]:
    rows = []
    for p in probes:
        a = answer(system, p, stores[p["uid"]], decisions, stmts)
        e = p["expected"]
        rows.append({"spid": p["spid"], "uid": p["uid"], "kind": p["kind"], "answer": a,
                     "correct": a["polarity"] == e["polarity"],
                     "inferred_ok": a["polarity"] is not None and a.get("inferred") == e["inferred"],
                     "strength_ok": a.get("strength") is not None and abs(a["strength"] - e["strength"]) < 1e-9})
    return rows


def summary(rows: list[dict], n: int = 1000, seed: int = 7) -> dict:
    """Per kind: n, accuracy, user-level bootstrap 95% CI, inferred-flag and strength agreement."""
    out = {}
    for kind in ("narrower", "sibling"):
        rs = [r for r in rows if r["kind"] == kind]
        if not rs:
            out[kind] = {"n": 0}
            continue
        by: dict[str, list] = {}
        for r in rs:
            by.setdefault(r["uid"], []).append(r)
        uids = sorted(by)
        rng, reps = random.Random(seed), []
        for _ in range(n):
            sample = [r for u in (rng.choice(uids) for _ in uids) for r in by[u]]
            reps.append(sum(r["correct"] for r in sample) / len(sample))
        reps.sort()
        out[kind] = {"n": len(rs), "accuracy": sum(r["correct"] for r in rs) / len(rs),
                     "ci": [reps[int(0.025 * (n - 1))], reps[int(0.975 * (n - 1))]],
                     "no_answer": sum(r["answer"]["polarity"] is None for r in rs),
                     "inferred_ok": sum(r["inferred_ok"] for r in rs) / len(rs),
                     "strength_ok": sum(r["strength_ok"] for r in rs) / len(rs)}
    return out
