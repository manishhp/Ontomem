"""S2: the model writes the key (base paper; Gate 1). Key = normalised (entity, attribute).

Four variants (notebook 2026-12-02, "S2 keeps both wordings"): strict = Gate 1 run-1 prompts (null allowed),
eager = run-2 prompts (no null option); each stateless or store-keys (the ten existing keys with the largest
token overlap, per user). Output cap 48 tokens on PrefRev. Prompts and parsing are Gate 1's, unchanged.
"""
from __future__ import annotations

from types import SimpleNamespace

from prefrev.ask import Failure, Invalid, ask
from prefrev.gate1 import key_messages, make_key, parse_key_reply, rank_store_keys

from .base import ingest_keyed

PROMPTS = {
    ("strict", "stateless"): "gate1_s2_stateless", ("strict", "storekeys"): "gate1_s2_storekeys",
    ("eager", "stateless"): "gate1_s2_stateless_v2", ("eager", "storekeys"): "gate1_s2_storekeys_v2",
}


def make(wording: str, variant: str):
    prompt = PROMPTS[(wording, variant)]
    name = f"S2-{wording}-{variant}"

    def run(user, ctx):
        last_used: dict[str, int] = {}   # key -> index of the turn that last used it (recency tie-break)
        n_seen = [0]

        def key(t):
            i = n_seen[0]
            n_seen[0] += 1
            shown = rank_store_keys(t["text"], last_used) if variant == "storekeys" else None
            r = ask(ctx.chat["s2"], key_messages(variant, SimpleNamespace(text=t["text"]), shown, prompt),
                    stats=ctx.stat(name), validate=parse_key_reply, retry_invalid=False, item_id=f"{name}:{t['sid']}")
            rec = {"shown_keys": shown}
            if isinstance(r, Failure):
                return None, {"status": "failure", "reason": r.reason, "raw": r.raw, **rec}
            if isinstance(r, Invalid):
                return None, {"status": "invalid", "reason": r.reason, "raw": r.raw, **rec}
            if r.value is None:
                return None, {"status": "null", "raw": r.raw, **rec}
            k = make_key(r.value["entity"], r.value["attribute"])
            if k is None:
                return None, {"status": "empty_key", "raw": r.raw, **rec}
            last_used[k] = i
            return ("s2", k), {"status": "key", "raw": r.raw, "value": r.value["value"], **rec}

        return ingest_keyed(user, key)

    run.__name__ = name
    return name, run
