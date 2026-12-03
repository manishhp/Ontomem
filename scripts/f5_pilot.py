"""F5 pilot: systems S0–S4 on the shared harness, first N users of a PrefRev split.

  python scripts/f5_pilot.py                      # real run: dev, 10 users, qwen2.5:7b (record mode, resumable)
  python scripts/f5_pilot.py --replay             # offline from the committed cassettes; fails on anything unrecorded
  python scripts/f5_pilot.py --fake               # scripted fake models, writes to a temporary folder
  python scripts/f5_pilot.py --gold-fields        # diagnostic: S3/S4/S4-lookup read gold fields (never headline)

Writes results/f5-pilot/<model>[-goldfields]/: summary.json, metrics.json, table.md, errors.md, decisions/.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from prefrev.harness import fake
from prefrev.harness import run as hr
from prefrev.harness.context import CAPS, Ctx
from prefrev.harness.data import PREFREV_DIR, load_split
from prefrev.llm import DEFAULT_NUM_CTX, SEED, TEMPERATURE, FakeModel, OllamaClient
from prefrev.recorder import DEFAULT_CASSETTE_DIR, Recorder
from prefrev.runinfo import write_summary

ROOT = Path(__file__).resolve().parent.parent
EMBED_NUM_CTX = 2048


def options(num_ctx: int, num_predict: int | None = None) -> dict:
    o = {"temperature": TEMPERATURE, "seed": SEED, "num_ctx": num_ctx}
    return {"num_predict": num_predict, **o} if num_predict is not None else o


def make_recorders(args, cassette_dir: Path) -> tuple[dict[str, Recorder], Recorder]:
    chat = {}
    for role, cap in CAPS.items():
        opts = options(args.num_ctx, cap)
        if args.fake:
            chat[role] = Recorder(FakeModel(fake.reply, tag="fake:f5", digest="0" * 64, options=opts),
                                  cassette_dir=cassette_dir)
        elif args.replay:
            chat[role] = Recorder.offline(args.model, cassette_dir=cassette_dir, options=opts)
        else:
            chat[role] = Recorder(OllamaClient(args.model, num_ctx=args.num_ctx, options={"num_predict": cap}),
                                  cassette_dir=cassette_dir)
    eopts = options(EMBED_NUM_CTX)
    if args.fake:
        emb = Recorder(FakeModel([], tag="fake:f5-embed", digest="1" * 64, options=eopts, embedder=fake.embedder),
                       cassette_dir=cassette_dir)
    elif args.replay:
        emb = Recorder.offline(args.embed_model, cassette_dir=cassette_dir, options=eopts)
    else:
        emb = Recorder(OllamaClient(args.embed_model, num_ctx=EMBED_NUM_CTX), cassette_dir=cassette_dir)
    return chat, emb


def parse_sim(s: str) -> tuple[float, float]:
    p, q = s.split(",")
    return float(p), float(q)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["train", "dev", "test"])
    ap.add_argument("--users", type=int, default=10)
    ap.add_argument("--model", default="qwen2.5:7b")
    ap.add_argument("--embed-model", default="nomic-embed-text:latest")
    ap.add_argument("--num-ctx", type=int, default=DEFAULT_NUM_CTX)
    ap.add_argument("--sim", type=parse_sim, nargs="*", default=list(hr.DEFAULT_SIMS), help="p,q pairs")
    ap.add_argument("--data-root", type=Path, default=PREFREV_DIR,
                    help="split root (default results/prefrev; reworded: results/prefrev-reworded-agent)")
    ap.add_argument("--skip", nargs="*", default=[], choices=list(hr.OPTIONAL), help="systems to leave out")
    ap.add_argument("--gold-fields", action="store_true", help="diagnostic only: gold fields for S3/S4/S4-lookup")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--replay", action="store_true")
    mode.add_argument("--fake", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.split == "test":
        from prefrev.bench.generate import require_prereg
        require_prereg()

    tag = args.model.replace(":", "_").replace("/", "_") + ("-goldfields" if args.gold_fields else "")
    out = args.out or (Path(tempfile.mkdtemp(prefix="f5-fake-")) if args.fake
                       else ROOT / "results" / f"f5-pilot-{args.split}{args.users}" / tag)
    results = (ROOT / "results").resolve()
    if args.fake and out.resolve().is_relative_to(results):
        sys.exit("--fake must not write under results/")
    out.mkdir(parents=True, exist_ok=True)
    cassette_dir = DEFAULT_CASSETTE_DIR if out.resolve().is_relative_to(results) else out / "cassettes"
    started = datetime.now(timezone.utc)
    print(f"out={out}  cassettes={cassette_dir}  mode={'fake' if args.fake else 'replay' if args.replay else 'record'}")

    users = load_split(args.split, args.users, root=args.data_root)
    print(f"{args.split}: {len(users)} users, {sum(len(u.turns) for u in users)} turns, "
          f"{sum(len(u.probes) for u in users)} probes")
    chat, emb = make_recorders(args, cassette_dir)
    ctx = Ctx(split=args.split, chat=chat, embed=emb, gold_fields=args.gold_fields)
    res = hr.run(users, ctx, sims=[tuple(s) for s in args.sim], skip=tuple(args.skip))

    header = (f"# F5 pilot: {args.split}, first {len(users)} users, {chat['fields'].description['tag']}"
              f"{' (GOLD FIELDS: diagnostic, not a headline)' if args.gold_fields else ''}\n\n"
              f"Generated by `scripts/f5_pilot.py`; do not edit.")
    hr.write_outputs(res, out, header)
    stats = hr.combined_stats(ctx)
    descs = {role: r.description for role, r in chat.items()}
    write_summary(out, model=[{"role": k, **v} for k, v in descs.items()] + [{"role": "embed", **emb.description}],
                  seed=SEED, stats=stats, started_at=started,
                  extra={"split": args.split, "users": [u.uid for u in users], "gold_fields": args.gold_fields,
                         "sims": [list(s) for s in args.sim], "calls_by_pass": res["calls"],
                         "data_root": str(Path(args.data_root).resolve().relative_to(ROOT)), "skipped": args.skip})
    print((out / "table.md").read_text())
    print(f"complete={stats.complete}  failures={stats.failed}  invalid={stats.invalid_replies}  -> {out}")
    return 0 if stats.complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
