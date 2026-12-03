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


def load_split_at(commit: str, split: str, n_users: int | None = None, data_root: Path | None = None) -> list[User]:
    """The split as committed at `commit` (e.g. the git commit a results summary.json records), read via git.
    data_root: the split root the run read (summary.json `data_root`, e.g. the reworded corpus); default
    results/prefrev."""
    import subprocess
    import tempfile
    root = Path(PREFREV_DIR).parents[1]
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp) / split
        d.mkdir()
        for name in ("statements.jsonl", "probes.jsonl"):
            base = Path(PREFREV_DIR) if data_root is None else (root / data_root if not Path(data_root).is_absolute()
                                                                   else Path(data_root))
            rel = (base / split / name).relative_to(root)
            (d / name).write_bytes(subprocess.run(["git", "-C", str(root), "show", f"{commit}:{rel}"],
                                                  check=True, capture_output=True).stdout)
        return load_split(split, n_users, root=Path(tmp))
