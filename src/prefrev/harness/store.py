"""FactStore: the one store every F5 system writes to.

A fact is a stored text with its source statement id (sid) and an optional key. Keys are opaque hashable values,
so S2's (entity, attribute) strings, S3's typed tuples and S4's ontology tuples all fit. Adding a keyed fact
supersedes the active fact with the same key (Proposition 1: at most one active fact per key). S1 (Mem0-style)
names the fact to close instead, via supersede() or close(). Nothing is ever deleted: a closed fact keeps its
text, gets valid_to and closed_by, and every closure is logged with the source sids on both sides, so metrics
can judge each closure against gold keys rather than model output.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Hashable


@dataclass
class Fact:
    fid: int
    sid: str                 # source statement id (gold lookup)
    date: str                # ISO date-time of the source turn
    text: str
    key: Hashable | None
    valid_to: str | None = None
    closed_by: int | None = None   # fid of the fact that superseded it, if any

    @property
    def active(self) -> bool:
        return self.valid_to is None


@dataclass(frozen=True)
class Closure:
    closed_fid: int
    closed_sid: str
    closer_sid: str          # sid of the turn whose processing closed the fact
    closer_fid: int | None   # the superseding fact (None for a plain close, e.g. Mem0 DELETE)
    at: str
    reason: str              # "same key" | "update" | "delete" | ...


@dataclass
class FactStore:
    facts: list[Fact] = field(default_factory=list)
    closures: list[Closure] = field(default_factory=list)
    _by_key: dict = field(default_factory=dict)   # key -> fid of the active fact with that key

    def add(self, sid: str, date: str, text: str, key: Hashable | None = None) -> Fact:
        """Store a fact; with a key, it supersedes the active fact holding that key."""
        f = Fact(len(self.facts), sid, date, text, key)
        self.facts.append(f)
        if key is not None:
            old = self._by_key.get(key)
            if old is not None:
                self.supersede(old, f.fid, reason="same key")
            self._by_key[key] = f.fid
        return f

    def supersede(self, old_fid: int, new_fid: int, reason: str = "update") -> None:
        new = self.facts[new_fid]
        self._close(old_fid, new.date, new.sid, new_fid, reason)

    def close(self, fid: int, at: str, closer_sid: str, reason: str = "delete") -> None:
        self._close(fid, at, closer_sid, None, reason)

    def _close(self, fid: int, at: str, closer_sid: str, closer_fid: int | None, reason: str) -> None:
        f = self.facts[fid]
        if not f.active:
            raise ValueError(f"fact {fid} is already closed")
        f.valid_to, f.closed_by = at, closer_fid
        if f.key is not None and self._by_key.get(f.key) == fid:
            del self._by_key[f.key]
        self.closures.append(Closure(fid, f.sid, closer_sid, closer_fid, at, reason))

    def active(self) -> list[Fact]:
        return [f for f in self.facts if f.active]

    def history(self, key: Hashable) -> list[Fact]:
        return [f for f in self.facts if f.key == key]
