"""Rewording pass (card §4): rewrite PrefRev preference statements with qwen2:7b and keep only checked rewrites.

  python scripts/reword_prefrev.py --split train dev          # real run (record mode, resumable)
  python scripts/reword_prefrev.py --split dev --replay       # offline from the cassette, writes <out>/replay/
  python scripts/reword_prefrev.py --fake                     # scripted fake rewriter, temporary folder
  python scripts/reword_prefrev.py --checks phrase holder label   # only the named checks (default: all)

First rewriter, superseded by the agent rewriter (notebook D-reword); kept so its cassette re-scores.

Reads results/prefrev/<split>/, writes results/prefrev-reworded/<split>/: statements.jsonl (accepted rewrites in
`text`, the template sentence in `template_text`, a `rewrite` record per row), probes.jsonl (copied unchanged),
report.md and summary.json. The test split is refused unless a prereg-* tag is in HEAD's history.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from prefrev.ask import RunStats
from prefrev.bench import reword as rw
from prefrev.bench.io import OUT as PREFREV_DIR
from prefrev.bench.lexicon import load as load_lexicon
from prefrev.llm import DEFAULT_NUM_CTX, SEED, TEMPERATURE, FakeModel, OllamaClient
from prefrev.recorder import DEFAULT_CASSETTE_DIR, Recorder
from prefrev.runinfo import run_dirs, write_summary

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "prefrev-reworded"


def fake_reply(messages, schema=None) -> str:
    """Deterministic stand-in: prepends a filler, so every check passes; every 7th statement drops its phrase."""
    text = messages[-1]["content"].rsplit("Message: ", 1)[1].strip()
    if sum(map(ord, text)) % 7 == 0:
        return "Something I feel about that."
    return f"Just so you know: {text[0].lower()}{text[1:]}"


def report(rows: list[dict], split: str) -> str:
    pref = [r for r in rows if r["is_preference"]]
    status = Counter(r["rewrite"]["status"] for r in pref)
    failed = Counter(c for r in pref for c in r["rewrite"].get("failed", []))
    by_type: dict[str, Counter] = {}
    for r in pref:
        by_type.setdefault(r["revision_type"], Counter())[r["rewrite"]["status"]] += 1
    out = [f"## {split}", "", f"Preference statements: {len(pref)}; " + ", ".join(f"{k} {v}" for k, v in sorted(status.items())), "",
           "Failed checks (a rejected rewrite can fail several):", "", "| check | rewrites failing |", "| --- | --- |",
           *[f"| {c} | {failed.get(c, 0)} |" for c in rw.CHECKS], "",
           "| revision type | accepted | rejected | invalid | failure |", "| --- | --- | --- | --- | --- |",
           *[f"| {t} | {c['accepted']} | {c['rejected']} | {c['invalid']} | {c['failure']} |" for t, c in sorted(by_type.items())], ""]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", nargs="+", default=["train", "dev"], choices=["train", "dev", "test"])
    ap.add_argument("--model", default="qwen2:7b")
    ap.add_argument("--checks", nargs="+", default=list(rw.CHECKS), choices=list(rw.CHECKS))
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--replay", action="store_true")
    mode.add_argument("--fake", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if "test" in args.split:
        from prefrev.bench.generate import require_after_prereg
        require_after_prereg()
    out = args.out or (Path(tempfile.mkdtemp(prefix="reword-fake-")) if args.fake else OUT)
    if args.fake and out.resolve().is_relative_to((ROOT / "results").resolve()):
        sys.exit("--fake must not write under results/")
    out, cassette_dir = run_dirs(out, args.replay, ROOT / "results", DEFAULT_CASSETTE_DIR)
    opts = {"num_predict": rw.CAP, "temperature": TEMPERATURE, "seed": SEED, "num_ctx": DEFAULT_NUM_CTX}
    if args.fake:
        rec = Recorder(FakeModel(fake_reply, tag="fake:reword", digest="2" * 64, options=opts), cassette_dir=cassette_dir)
    elif args.replay:
        rec = Recorder.offline(args.model, cassette_dir=cassette_dir, options=opts)
    else:
        rec = Recorder(OllamaClient(args.model, num_ctx=DEFAULT_NUM_CTX, options={"num_predict": rw.CAP}),
                       cassette_dir=cassette_dir)
    lex = load_lexicon()
    stats, started, parts = RunStats(), datetime.now(timezone.utc), []
    counts = {}
    for split in args.split:
        src = PREFREV_DIR / split
        with (src / "statements.jsonl").open() as f:
            statements = [json.loads(line) for line in f if line.strip()]
        rows = rw.reword(statements, lex, split, rec, stats, enabled=tuple(args.checks))
        d = out / split
        d.mkdir(parents=True, exist_ok=True)
        with (d / "statements.jsonl").open("w") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
        shutil.copyfile(src / "probes.jsonl", d / "probes.jsonl")
        parts.append(report(rows, split))
        counts[split] = dict(Counter(r["rewrite"]["status"] for r in rows))
    header = (f"# Rewording pass ({rec.description['tag']}): {', '.join(args.split)}\n\nGenerated by "
              f"`scripts/reword_prefrev.py`; do not edit. Checks on: {', '.join(args.checks)}.\n")
    (out / "report.md").write_text(header + "\n" + "\n".join(parts))
    write_summary(out, model=rec.description, seed=SEED, stats=stats, started_at=started,
                  extra={"splits": args.split, "checks": args.checks, "status_counts": counts})
    print((out / "report.md").read_text())
    print(f"complete={stats.complete}  failures={stats.failed}  invalid={stats.invalid_replies}  -> {out}")
    return 0 if stats.complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
