"""Stance probes (ours; secondary, descriptive): the read-time rule of prefrev.store.Store.stance on PrefRev.

From each narrower-exception case (anchor: parent concept P with polarity x; later statement: a narrower concept
C of P with the opposite polarity, same holder, aspect, intent and context), two probes about that slot:
- `narrower`: concept C. The specific preference should win: C's polarity, not inferred.
- `sibling`: concept S, a stateable direct child of P that is neither C nor related to C and that the user
  never states a preference about (any slot), drawn with
  random.Random(f"stance:{case_id}") from the sorted candidates, with one phrase of S from the split's pool (for
  S3's exact match). S has no statement, so it should inherit x from P: inferred, strength x_strength * 0.5.
Every expected answer is checked against Store.stance over the user's gold facts at the probe's asked_at; a probe
whose gold stance differs (e.g. a later statement revised P or C, or S has its own statement) is dropped and
counted (`generate`'s second return value). Written as stance_probes.jsonl next to probes.jsonl by io.render_split.
"""
from __future__ import annotations

import json
import random
from datetime import datetime

from prefrev import ontology as o
from prefrev.store import INHERIT_DECAY, Key, Pref, Store

from .lexicon import Lexicon


def local(u) -> str:
    return str(u).rsplit("/", 1)[1]


def key_of(slot: dict) -> Key:
    return Key(o.HLD[slot["holder"]], o.PRC[slot["concept"]], o.ASP[slot["aspect"]], o.INT[slot["intent"]],
               o.CTX[slot["context"]])


def gold_store(turns: list[dict]) -> Store:
    s = Store(validate=False)
    for t in sorted((t for t in turns if t["is_preference"]), key=lambda t: (t["date"], t["sid"])):
        g = t["gold"]
        s.add(Pref(key_of(g), o.POL[g["polarity"]], float(g["strength"]), datetime.fromisoformat(t["date"])),
              t["text"], t["sid"])
    return s


def siblings(parent: str, narrower: str, stateable: list[str]) -> list[str]:
    up_n = o.up(o.PRC[narrower])
    out = []
    for c in stateable:
        up_c = o.up(o.PRC[c])
        if c == narrower or up_c.get(o.PRC[parent]) != 1:
            continue
        if o.PRC[c] in up_n or o.PRC[narrower] in up_c:
            continue
        out.append(c)
    return sorted(out)


def generate(statements: list[dict], probes: list[dict], lex: Lexicon, split: str) -> tuple[list[dict], dict]:
    """Stance probes and counts {cases, kept: {narrower, sibling}, dropped: {...}, no_sibling}."""
    stateable = lex.stateable()
    asked = {p["uid"]: p["asked_at"] for p in probes}
    by_uid: dict[str, list[dict]] = {}
    for t in statements:
        by_uid.setdefault(t["uid"], []).append(t)
    out, counts = [], {"cases": 0, "kept": {"narrower": 0, "sibling": 0}, "dropped": {"narrower": 0, "sibling": 0},
                       "no_sibling": 0}
    for uid in sorted(by_uid):
        turns = by_uid[uid]
        cases: dict[str, list[dict]] = {}
        for t in turns:
            if t["is_preference"] and t.get("case_id"):
                cases.setdefault(t["case_id"], []).append(t)
        store, at = gold_store(turns), datetime.fromisoformat(asked[uid])
        stated = {t["gold"]["concept"] for t in turns if t["is_preference"]}
        for cid in sorted(cases):
            sts = sorted(cases[cid], key=lambda t: (t["date"], t["sid"]))
            if sts[-1]["revision_type"] != "narrower_exception":
                continue
            counts["cases"] += 1
            anchor, narrow = sts[0]["gold"], sts[-1]["gold"]
            cand = [c for c in siblings(anchor["concept"], narrow["concept"], stateable) if c not in stated]
            sib = random.Random(f"stance:{cid}").choice(cand) if cand else None
            want = [("narrower", narrow["concept"], narrow["polarity"], False, float(narrow["strength"]), sts[-1]["phrase"])]
            if sib is None:
                counts["no_sibling"] += 1
            else:
                ph = random.Random(f"stance-phrase:{cid}").choice(sorted(lex.phrases(sib, split)))
                want.append(("sibling", sib, anchor["polarity"], True, float(anchor["strength"]) * INHERIT_DECAY, ph))
            for kind, concept, pol, inferred, strength, phrase in want:
                slot = {k: anchor[k] for k in ("holder", "aspect", "intent", "context")} | {"concept": concept}
                st = store.stance(key_of(slot).holder, key_of(slot).concept, key_of(slot).aspect,
                                  key_of(slot).intent, key_of(slot).context, at=at)
                ok = (st is not None and local(st.polarity) == pol and st.inferred == inferred
                      and abs(st.confidence - strength) < 1e-9)
                if not ok:
                    counts["dropped"][kind] += 1
                    continue
                counts["kept"][kind] += 1
                out.append({"spid": f"{cid}-s{kind[0]}", "uid": uid, "case_id": cid, "kind": kind, "slot": slot,
                            "phrase": phrase, "asked_at": asked[uid],
                            "expected": {"polarity": pol, "inferred": inferred, "strength": strength},
                            "sources": [sts[0]["sid"]] if inferred else [sts[-1]["sid"]]})
    return out, counts


def dumps(rows: list[dict]) -> bytes:
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode()
