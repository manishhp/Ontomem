"""PrefRev split loading for the harness: users in uid order, turns in date order, probes per user."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from prefrev.bench.io import OUT as PREFREV_DIR


@dataclass
class User:
    uid: str
    turns: list[dict]       # statements.jsonl rows, date order
    probes: list[dict]


def load_split(split: str, n_users: int | None = None, root: Path = PREFREV_DIR) -> list[User]:
    def rows(name):
        with (Path(root) / split / name).open() as f:
            return [json.loads(l) for l in f if l.strip()]
    turns, probes = rows("statements.jsonl"), rows("probes.jsonl")
    uids = sorted({t["uid"] for t in turns})[:n_users]
    out = []
    for u in uids:
        ts = sorted((t for t in turns if t["uid"] == u), key=lambda t: (t["date"], t["sid"]))
        out.append(User(u, ts, [p for p in probes if p["uid"] == u]))
    return out
