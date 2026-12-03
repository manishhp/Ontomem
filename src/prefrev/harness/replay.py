"""Rebuild a system's stores from its recorded decisions, with no model calls (key-part ablations, stance).

`rebuild` re-ingests each user's turns with `systems.base.ingest_keyed`, keyed by `transform(recorded key)`;
the identity transform reproduces the run's stores exactly (a test checks the metrics). `ablate(part)` blanks
one part of S4's ontology key ("onto", holder, concept, aspect, intent, context) to "*", so facts that differ
only in that part share a key (H2 key-part ablations; Harsh, pre-tag brief item 2).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from .systems.base import ingest_keyed

ONTO_PARTS = ("holder", "concept", "aspect", "intent", "context")
ABLATABLE = ("holder", "aspect", "intent", "context")


def load_decisions(run: Path, system: str) -> dict[str, dict]:
    with (Path(run) / "decisions" / f"{system}.jsonl").open() as f:
        return {d["sid"]: d for d in map(json.loads, f)}


def as_key(k):
    return tuple(as_key(x) for x in k) if isinstance(k, list) else k


def rebuild(users, decisions: dict[str, dict], transform: Callable = lambda k: k) -> dict:
    """uid -> FactStore."""
    def key_fn(t):
        k = decisions[t["sid"]]["key"]
        return (None if k is None else transform(as_key(k))), {}
    return {u.uid: ingest_keyed(u, key_fn)[0] for u in users}


def ablate(part: str) -> Callable:
    if part not in ABLATABLE:
        raise ValueError(f"cannot ablate {part!r}; one of {ABLATABLE}")
    i = 1 + ONTO_PARTS.index(part)

    def t(k):
        if k[0] != "onto":
            return k
        return k[:i] + ("*",) + k[i + 1:]
    return t
