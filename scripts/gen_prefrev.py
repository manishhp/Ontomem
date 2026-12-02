"""Generate PrefRev splits into results/prefrev/<split>/ and update results/prefrev/MANIFEST.json.

  python scripts/gen_prefrev.py --split train dev   # the splits allowed now
  python scripts/gen_prefrev.py --split test        # refused unless HEAD has a prereg-* tag and a clean tree

No model calls. Fixed seeds; regenerating is byte-identical.
"""
from __future__ import annotations

import argparse
import sys

from prefrev.bench.generate import PreregRequired
from prefrev.bench.io import OUT, write_split


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", nargs="+", choices=["train", "dev", "test"], required=True)
    args = ap.parse_args(argv)
    for split in args.split:
        try:
            e = write_split(split)
        except PreregRequired as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        rows = {n: f["rows"] for n, f in e["files"].items()}
        print(f"{split}: {e['n_users']} users, {rows} -> {OUT / split}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
