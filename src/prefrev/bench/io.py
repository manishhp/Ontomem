"""Writing a PrefRev split and its MANIFEST.json (sha256 of every output and of the generator inputs).

The manifest holds no timestamps or commit ids, so regenerating from the same inputs is byte-identical.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from prefrev.bench import generate as gen
from prefrev.bench import lexicon as lx
from prefrev.bench import stance_probes as stp

OUT = Path(__file__).resolve().parents[3] / "results" / "prefrev"
INPUTS = (lx.LEXICON_TOML, lx.TEMPLATES_TOML, Path(gen.__file__), Path(lx.__file__), Path(__file__), Path(stp.__file__))


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def render_split(split: str, **kw) -> dict[str, bytes]:
    turns, probes = gen.generate_split(split, **kw)
    stance, _ = stp.generate(turns, probes, lx.load(), split)
    return {"statements.jsonl": gen.dumps_jsonl(turns), "probes.jsonl": gen.dumps_jsonl(probes),
            "stance_probes.jsonl": stp.dumps(stance)}


def manifest_entry(split: str, files: dict[str, bytes], prereg_tag: str | None = None) -> dict:
    entry = {"seed": gen.SEEDS[split], "n_users": gen.N_USERS[split],
             "files": {n: {"sha256": sha(b), "bytes": len(b), "rows": b.count(b"\n")} for n, b in sorted(files.items())}}
    if prereg_tag:
        entry["prereg_tag"] = prereg_tag
    return entry


def inputs_hashes() -> dict[str, str]:
    return {p.name: sha(p.read_bytes()) for p in INPUTS}


def write_split(split: str, out: Path = OUT) -> dict:
    tag = gen.require_prereg() if split == "test" else None
    files = render_split(split, prereg_check=lambda: None) if split == "test" else render_split(split)
    d = out / split
    d.mkdir(parents=True, exist_ok=True)
    for name, b in files.items():
        (d / name).write_bytes(b)
    mpath = out / "MANIFEST.json"
    man = json.loads(mpath.read_text()) if mpath.exists() else {"splits": {}}
    man["inputs"] = inputs_hashes()
    man["splits"][split] = manifest_entry(split, files, tag)
    mpath.write_text(json.dumps(man, indent=2, sort_keys=True) + "\n")
    return man["splits"][split]
