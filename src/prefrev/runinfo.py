"""summary.json for every run: model description, git commit, seed, time, complete flag."""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .ask import RunStats

REPO = Path(__file__).resolve().parents[2]


def git_state(repo: Path = REPO) -> dict[str, Any]:
    def run(*args: str) -> str | None:
        try:
            return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return None
    commit = run("rev-parse", "HEAD")
    status = run("status", "--porcelain", "--untracked-files=no")
    return {"commit": commit, "dirty": None if status is None else bool(status)}


def write_summary(run_dir: Path | str, *, model: dict | list[dict], seed: int, stats: RunStats,
                  started_at: datetime | None = None, extra: dict | None = None) -> Path:
    """`complete` is False whenever any ask() failed. Extra keys may not override the required ones."""
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    summary = {
        "model": model,
        "git": git_state(),
        "seed": seed,
        "started_at": (started_at or now).isoformat(timespec="seconds"),
        "finished_at": now.isoformat(timespec="seconds"),
        "complete": stats.complete,
        "calls": stats.as_dict(),
    }
    clash = set(extra or {}) & set(summary)
    if clash:
        raise ValueError(f"extra keys would override required fields: {sorted(clash)}")
    summary.update(extra or {})
    path = run_dir / "summary.json"
    path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    return path
