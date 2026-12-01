"""Download the two public datasets into data/ (gitignored).

- PERMA: Hugging Face dataset ustclsc/PERMA (Apache-2.0) -> data/perma/
- PersonaMem (32k only): Hugging Face dataset bowen-upenn/PersonaMem (MIT),
  files questions_32k.csv and shared_contexts_32k.jsonl -> data/personamem/
- LongMemEval oracle file: the source the official README
  (github.com/xiaowu0162/LongMemEval) links, Hugging Face dataset
  xiaowu0162/longmemeval-cleaned, file longmemeval_oracle.json -> data/longmemeval/

Files go straight into data/ via local_dir. HF_HOME is pointed at data/.hf_home
before huggingface_hub is imported, so no copy (and no xet chunk cache) lands in
~/.cache/huggingface. Re-running is a no-op when files are already present.

Writes data/MANIFEST.json (repo, pinned revision, licence, file sizes, sha256)
and data/longmemeval/SOURCE.json.

Usage: python scripts/get_data.py [--only perma|longmemeval]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
os.environ["HF_HOME"] = str(DATA / ".hf_home")  # must precede the import below

from huggingface_hub import HfApi, snapshot_download  # noqa: E402

DATASETS = {
    "perma": {
        "repo_id": "ustclsc/PERMA",
        "local_dir": DATA / "perma",
        "allow_patterns": None,
    },
    "longmemeval": {
        "repo_id": "xiaowu0162/longmemeval-cleaned",
        "local_dir": DATA / "longmemeval",
        "allow_patterns": ["longmemeval_oracle.json"],
        "readme": "https://github.com/xiaowu0162/LongMemEval (README, Setup section)",
    },
    "personamem": {
        "repo_id": "bowen-upenn/PersonaMem",
        "local_dir": DATA / "personamem",
        "allow_patterns": ["questions_32k.csv", "shared_contexts_32k.jsonl"],
    },
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(name: str, spec: dict, api: HfApi) -> dict:
    info = api.dataset_info(spec["repo_id"])
    card = info.card_data.to_dict() if info.card_data else {}
    revision = info.sha
    local_dir: Path = spec["local_dir"]
    print(f"[{name}] {spec['repo_id']} @ {revision} -> {local_dir}")
    snapshot_download(
        repo_id=spec["repo_id"],
        repo_type="dataset",
        revision=revision,
        local_dir=local_dir,
        allow_patterns=spec["allow_patterns"],
    )
    files = []
    for p in sorted(local_dir.rglob("*")):
        if p.is_file() and ".cache" not in p.relative_to(local_dir).parts and p.name != "SOURCE.json":
            files.append({
                "path": str(p.relative_to(DATA)),
                "bytes": p.stat().st_size,
                "sha256": sha256(p),
            })
    entry = {
        "repo_id": spec["repo_id"],
        "repo_type": "dataset",
        "revision": revision,
        "last_modified": str(info.last_modified),
        "licence": card.get("license"),
        "allow_patterns": spec["allow_patterns"],
        "files": files,
        "total_bytes": sum(f["bytes"] for f in files),
    }
    if "readme" in spec:
        entry["source_named_by"] = spec["readme"]
    print(f"[{name}] {len(files)} files, {entry['total_bytes'] / 1e6:.1f} MB, licence={entry['licence']}")
    return entry


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=sorted(DATASETS))
    args = ap.parse_args()
    DATA.mkdir(exist_ok=True)
    manifest_path = DATA / "MANIFEST.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    api = HfApi()
    for name, spec in DATASETS.items():
        if args.only and name != args.only:
            continue
        entry = fetch(name, spec, api)
        entry["checked_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        manifest[name] = entry
        if name == "longmemeval":
            (spec["local_dir"] / "SOURCE.json").write_text(json.dumps(entry, indent=2) + "\n")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"wrote {manifest_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
