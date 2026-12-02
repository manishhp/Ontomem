"""What every system's run gets: recorders per call role, per-pass stats, the split, and the shared fields."""
from __future__ import annotations

from dataclasses import dataclass, field

from prefrev.ask import RunStats
from prefrev.recorder import Recorder

# Output caps (num_predict) per call role. S2: the paper's controlled-benchmark key cap, "48 for a key"
# (App. F, p. 15; notebook 2026-12-02). S1's update reply is Mem0's full JSON memory list, so the paper's
# 8-token decision cap cannot hold it (logged deviation).
CAPS = {"fields": 96, "s1_extract": 256, "s1_update": 512, "s2": 48, "s4_choose": 16}


@dataclass
class Ctx:
    split: str
    chat: dict[str, Recorder]            # role -> recorder (role in CAPS)
    embed: Recorder | None = None        # nomic-embed-text, S4 only
    gold_fields: bool = False            # diagnostic: S3/S4/S4-lookup read gold fields, no fields call
    stats: dict[str, RunStats] = field(default_factory=dict)
    fields: dict = field(default_factory=dict)     # sid -> Fields (filled by the fields pass)
    s4_prep: dict = field(default_factory=dict)    # sid -> shortlist record (filled by the S4 embed pass)

    def stat(self, name: str) -> RunStats:
        return self.stats.setdefault(name, RunStats())
