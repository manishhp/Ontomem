"""Shared ingest for keyed systems: every turn is stored verbatim as one fact; only its key differs."""
from __future__ import annotations

from typing import Callable, Hashable

from ..store import FactStore

KeyFn = Callable[[dict], "tuple[Hashable | None, dict]"]


def ingest_keyed(user, key_fn: KeyFn) -> tuple[FactStore, list[dict]]:
    """key_fn(turn) -> (key or None, decision record). A keyed fact supersedes the active fact with that key."""
    store, decisions = FactStore(), []
    for t in user.turns:
        key, rec = key_fn(t)
        store.add(t["sid"], t["date"], t["text"], key)
        decisions.append({"sid": t["sid"], "key": None if key is None else list(key) if isinstance(key, tuple) else key,
                          **rec})
    return store, decisions


def s3_key(f) -> tuple | None:
    """S3's key from extracted fields: typed parts plus the normalised concept phrase; no ontology."""
    from ..fields import norm_phrase
    if not f.usable:
        return None
    return ("s3", f.holder, f.aspect, f.intent, f.context, norm_phrase(f.phrase))
