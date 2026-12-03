"""Input file for the agent rewriter (docs/prompts/reword_agent.md; notebook D-reword).

  python scripts/reword_agent_input.py --split dev

Writes data/prefrev/reword/<split>.input.jsonl: one line per preference statement, {sid, sentence, keep}, where
keep = the must-keep spans (holder words, strength adverb, aspect wording or concept phrase). No gold labels, no
probes, no small talk: the rewriter sees only these lines. The test split is refused unless a prereg-* tag
is in HEAD's history.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from prefrev.bench import reword as rw
from prefrev.bench.io import OUT as PREFREV_DIR
from prefrev.bench.lexicon import load as load_lexicon

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "data" / "prefrev" / "reword"


def rows(statements: list[dict], split: str) -> list[dict]:
    lex = load_lexicon()
    return [{"sid": s["sid"], "sentence": s["text"], "keep": rw.spans(s, lex, split).must_keep()}
            for s in statements if s["is_preference"]]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True, choices=["train", "dev", "test"])
    ap.add_argument("--out-dir", type=Path, default=DIR)
    args = ap.parse_args()
    if args.split == "test":
        from prefrev.bench.generate import require_after_prereg
        require_after_prereg()
    with (PREFREV_DIR / args.split / "statements.jsonl").open() as f:
        statements = [json.loads(line) for line in f if line.strip()]
    out = args.out_dir / f"{args.split}.input.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as f:
        for r in rows(statements, args.split):
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{out}: {sum(1 for _ in out.open())} statements")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
