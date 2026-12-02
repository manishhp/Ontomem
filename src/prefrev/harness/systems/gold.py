"""Oracle (gold keys, the ceiling) and Sim (gold keys with injected missed and false merges).

Sim's injection is ours: the base paper does not say how Table 16's noise is made (card §6). Per preference
statement, in date order, two uniforms are drawn from one random.Random(seed) stream for the whole run:
- missed merge: a statement whose gold key already appeared for this user gets a fresh key with probability p;
- false merge: with probability q, the statement takes the key of a random other active keyed fact of the
  same holder (gold) whose gold key differs, so it closes that fact. False merges stay with the right
  entity, as the paper observed for model keys (Table 11). If there is no such fact, nothing is injected.

Each (p, q) gets its own random.Random(seed) and its own stores, so Sims never share state. With the same seed
they read the same uniform stream (common random numbers) until a false-merge choice shifts it: settings differ
only in their thresholds, which lowers the variance of comparisons across (p, q). The noise is therefore not
independent between settings (F6 Gate-2 item 1).
"""
from __future__ import annotations

import random

from ..store import FactStore


def oracle(user, ctx):
    from .base import ingest_keyed
    return ingest_keyed(user, lambda t: ((("gold", t["gold_key"]) if t["is_preference"] else None),
                                         {"status": "gold" if t["is_preference"] else "keyless"}))


def make_sim(p: float, q: float, seed: int = 7):
    name = f"Sim(p={p},q={q})"
    rng = random.Random(seed)   # one stream across users, in user order

    def run(user, ctx):
        store, decisions = FactStore(), []
        by_sid = {t["sid"]: t for t in user.turns}
        seen: set[str] = set()
        for t in user.turns:
            if not t["is_preference"]:
                store.add(t["sid"], t["date"], t["text"], None)
                decisions.append({"sid": t["sid"], "key": None, "status": "keyless"})
                continue
            u_miss, u_false = rng.random(), rng.random()
            key, status = ("gold", t["gold_key"]), "gold"
            if t["gold_key"] in seen and u_miss < p:
                key, status = ("miss", t["sid"]), "injected_miss"
            if u_false < q:
                cands = [f for f in store.active() if f.key is not None
                         and by_sid[f.sid]["gold"]["holder"] == t["gold"]["holder"]
                         and by_sid[f.sid]["gold_key"] != t["gold_key"]]
                if cands:
                    key, status = rng.choice(cands).key, "injected_false"
            seen.add(t["gold_key"])
            store.add(t["sid"], t["date"], t["text"], key)
            decisions.append({"sid": t["sid"], "key": list(key), "status": status})
        return store, decisions

    run.__name__ = name
    return name, run
