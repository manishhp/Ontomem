"""Retrieval shared by every system and by S1's top-5 search: BM25 over active facts (card §4).

Block: "[Relevant memory]" then one line "- (YYYY-MM-DD) text" per fact (App. C), taken in score order until
k = 6 facts or B = 800 characters bind (§6, p. 4). Same rule as gate1.Retriever, which is left untouched so
Gate 1 replays byte-identically.
"""
from __future__ import annotations

from typing import Sequence

from rank_bm25 import BM25Okapi

from prefrev.gate1 import tokens

from .store import Fact

K = 6
BUDGET = 800


class Retriever:
    def __init__(self, facts: Sequence[Fact]):
        self.facts = list(facts)
        self.bm25 = BM25Okapi([tokens(f.text) or ["<empty>"] for f in self.facts]) if self.facts else None

    def ranked(self, query: str) -> list[Fact]:
        if not self.facts:
            return []
        scores = self.bm25.get_scores(tokens(query))
        return [self.facts[i] for i in sorted(range(len(self.facts)), key=lambda i: (-scores[i], i))]

    def top(self, query: str, n: int) -> list[Fact]:
        return self.ranked(query)[:n]

    def block(self, query: str, k: int = K, budget: int = BUDGET) -> tuple[str, list[Fact]]:
        lines, chosen = ["[Relevant memory]"], []
        for f in self.ranked(query):
            if len(chosen) >= k:
                break
            line = f"- ({f.date[:10]}) {f.text}"
            if len("\n".join(lines + [line])) > budget:
                break
            lines.append(line)
            chosen.append(f)
        return "\n".join(lines), chosen
