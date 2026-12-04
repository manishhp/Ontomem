"""Post-hoc, exploratory (not pre-registered): S1's fact extraction per model, and a truncation check.

  python scripts/posthoc_s1_extraction.py

1. Empty extractions: for each run below, how many S1 extraction calls returned no facts ("no_facts" in
   decisions/S1.jsonl), split into preference statements and small talk (gold labels of the run's split).
2. Truncation (llama3.2:3b run): every S1 extraction prompt in the llama cassette is rendered with the model's
   Ollama chat template and counted with its own tokenizer (read from the Ollama GGUF blob; llama-3 byte-level
   BPE, stdlib only, no model call). Prompt tokens + num_predict are compared against num_ctx.

Offline. Writes results/posthoc-s1-extraction/{report.md, report.json, macros.tex}.
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_report import load_run  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RUNS = {"qwen2.5:7b": ROOT / "results/test-reworded/qwen2.5_7b", "llama3.2:3b": ROOT / "results/test-reworded/llama3.2_3b"}
TRUNC_MODEL = "llama3.2:3b"
OLLAMA = Path.home() / ".ollama/models"
EXTRACT_PREFIX = "You are a Personal Information Organizer"  # docs/prompts/s1_mem0_extract.md
OUT = ROOT / "results/posthoc-s1-extraction"

# ---- llama-3 tokenizer from a GGUF blob ---------------------------------------------------------------------
_SCALAR = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?", 10: "<Q", 11: "<q", 12: "<d"}
_KEEP = {"tokenizer.ggml.tokens", "tokenizer.ggml.merges", "tokenizer.ggml.token_type"}


def gguf_kv(path: Path) -> dict:
    f = path.open("rb")
    assert f.read(4) == b"GGUF", path
    f.read(4)
    _, nkv = struct.unpack("<QQ", f.read(16))

    def s():
        n, = struct.unpack("<Q", f.read(8))
        return f.read(n).decode("utf-8", "replace")

    def val(t):
        if t in _SCALAR:
            return struct.unpack(_SCALAR[t], f.read(struct.calcsize(_SCALAR[t])))[0]
        if t == 8:
            return s()
        if t == 9:
            et, = struct.unpack("<I", f.read(4))
            n, = struct.unpack("<Q", f.read(8))
            return [val(et) for _ in range(n)]
        raise ValueError(f"GGUF type {t}")
    out = {}
    for _ in range(nkv):
        k = s()
        t, = struct.unpack("<I", f.read(4))
        v = val(t)
        if k in _KEEP or not isinstance(v, list):
            out[k] = v
    return out


def _bytes_to_unicode() -> dict:
    bs = [*range(ord("!"), ord("~") + 1), *range(ord("¡"), ord("¬") + 1), *range(ord("®"), ord("ÿ") + 1)]
    cs, n = bs[:], 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return dict(zip(bs, map(chr, cs)))


# llama.cpp's LLAMA3 pre-tokenizer regex, with \p{L} as [^\W\d_] and \p{N} as \d (the prompts are English text)
_L = r"[^\W\d_]"
LLAMA3_PRE = re.compile(r"(?:'[sS]|'[tT]|'[rR][eE]|'[vV][eE]|'[mM]|'[lL][lL]|'[dD])"
                        rf"|(?:[^\r\n\w]|_)?{_L}+|\d{{1,3}}| ?(?:[^\s\w]|_)+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+")


class Llama3Tokenizer:
    def __init__(self, gguf: Path):
        kv = gguf_kv(gguf)
        assert (kv["tokenizer.ggml.model"], kv["tokenizer.ggml.pre"]) == ("gpt2", "llama-bpe"), "not a llama-3 BPE"
        self.tokens = kv["tokenizer.ggml.tokens"]
        self.vocab = {t: i for i, t in enumerate(self.tokens)}
        self.ranks = {tuple(m.split(" ", 1)): i for i, m in enumerate(kv["tokenizer.ggml.merges"])}
        self.special = {t for t, ty in zip(self.tokens, kv["tokenizer.ggml.token_type"]) if ty == 3}
        self.add_bos = bool(kv.get("tokenizer.ggml.add_bos_token", True))
        self.b2u = _bytes_to_unicode()
        self.sp = re.compile("(" + "|".join(map(re.escape, sorted(self.special, key=len, reverse=True))) + ")")

    def _bpe(self, w: str) -> list[str]:
        if w in self.vocab:  # llama-3 sets ignore_merges
            return [w]
        p = list(w)
        while len(p) > 1:
            r, i = min((self.ranks.get(pair, 1 << 30), i) for i, pair in enumerate(zip(p, p[1:])))
            if r == 1 << 30:
                break
            p[i:i + 2] = [p[i] + p[i + 1]]
        return p

    def encode(self, text: str) -> list[int]:
        ids = []
        for c in self.sp.split(text):
            if c in self.special:
                ids.append(self.vocab[c])
            elif c:
                for w in LLAMA3_PRE.findall(c):
                    ids += [self.vocab[x] for x in self._bpe("".join(self.b2u[b] for b in w.encode("utf-8")))]
        return ids


# Known llama-3 ids, checked before any count is trusted
SELF_CHECK = {"Hello world": [9906, 1917], " the quick brown fox": [279, 4062, 14198, 39935]}


def ollama_blobs(tag: str, digest: str) -> tuple[Path, str]:
    name, ver = tag.split(":")
    man = OLLAMA / "manifests/registry.ollama.ai/library" / name / ver
    assert hashlib.sha256(man.read_bytes()).hexdigest() == digest, f"{tag}: installed model is not digest {digest[:12]}"
    layers = {l["mediaType"].rsplit(".", 1)[1]: OLLAMA / "blobs" / l["digest"].replace(":", "-")
              for l in json.loads(man.read_text())["layers"] if not l["mediaType"].endswith("license")}
    return layers["model"], layers["template"].read_text()


def render_llama32(system: str, user: str, template: str) -> str:
    """Ollama's llama3.2 template for one system + one user message, no tools (checked against the blob)."""
    assert template.startswith("<|start_header_id|>system<|end_header_id|>\n\nCutting Knowledge Date: December 2023\n\n")
    return ("<|start_header_id|>system<|end_header_id|>\n\nCutting Knowledge Date: December 2023\n\n" + system
            + "<|eot_id|><|start_header_id|>user<|end_header_id|>\n\n" + user
            + "<|eot_id|><|start_header_id|>assistant<|end_header_id|>\n\n")


# ---- report -------------------------------------------------------------------------------------------------
def empty_extractions(run: Path) -> dict:
    R = load_run(run)
    c = Counter()
    for l in (run / "decisions/S1.jsonl").open():
        d = json.loads(l)
        kind = "preference" if R["stmts"][d["sid"]].get("gold") else "small_talk"
        c[(kind, "empty" if d["status"] == "no_facts" else "facts")] += 1
    pref = c[("preference", "empty")] + c[("preference", "facts")]
    return {"run": str(run.relative_to(ROOT)), "commit": R["summary"]["git"]["commit"][:7],
            "preference_statements": pref, "preference_empty": c[("preference", "empty")],
            "preference_empty_rate": c[("preference", "empty")] / pref,
            "small_talk": c[("small_talk", "empty")] + c[("small_talk", "facts")], "small_talk_empty": c[("small_talk", "empty")]}


def truncation(run: Path) -> dict:
    m = next(x for x in json.loads((run / "summary.json").read_text())["model"] if x["role"] == "s1_extract")
    gguf, template = ollama_blobs(m["tag"], m["digest"])
    tok = Llama3Tokenizer(gguf)
    for s, ids in SELF_CHECK.items():
        assert tok.encode(s) == ids, (s, tok.encode(s))
    cass = ROOT / f"results/cassettes/{m['tag'].replace(':', '_')}-{m['digest'][:12]}.jsonl"
    rows = []
    for l in cass.open():
        d = json.loads(l)
        msgs = d["request"]["messages"]
        if msgs[0]["role"] != "system" or not msgs[0]["content"].startswith(EXTRACT_PREFIX):
            continue
        assert [x["role"] for x in msgs] == ["system", "user"]
        o = d["model"]["options"]
        n = len(tok.encode(render_llama32(msgs[0]["content"], msgs[1]["content"], template))) + tok.add_bos
        rows.append({"prompt_tokens": n, "num_ctx": o["num_ctx"], "num_predict": o["num_predict"]})
    over = [r for r in rows if r["prompt_tokens"] > r["num_ctx"]]
    over_with_reply = [r for r in rows if r["prompt_tokens"] + r["num_predict"] > r["num_ctx"]]
    return {"model": m["tag"], "digest": m["digest"][:12], "cassette": str(cass.relative_to(ROOT)),
            "extraction_prompts": len(rows), "min_tokens": min(r["prompt_tokens"] for r in rows),
            "max_tokens": max(r["prompt_tokens"] for r in rows), "num_ctx": sorted({r["num_ctx"] for r in rows}),
            "num_predict": sorted({r["num_predict"] for r in rows}), "truncated": len(over),
            "over_with_reply": len(over_with_reply)}


def main() -> int:
    emp = {tag: empty_extractions(run) for tag, run in RUNS.items()}
    tr = truncation(RUNS[TRUNC_MODEL])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps({"empty_extractions": emp, "truncation": tr}, indent=1) + "\n")
    md = ["# Post-hoc (exploratory): S1 fact extraction per model, and a truncation check", "",
          "Generated by `scripts/posthoc_s1_extraction.py`; do not edit. Not pre-registered; descriptive only.", "",
          "## 1. S1 extraction calls that returned no facts (reworded test split, 50 users)", "",
          "| model | run | preference statements | no facts | rate | small-talk turns | no facts |",
          "| --- | --- | --- | --- | --- | --- | --- |",
          *[f"| {t} | `{e['run']}` | {e['preference_statements']} | {e['preference_empty']} | "
            f"{e['preference_empty_rate']:.3f} | {e['small_talk']} | {e['small_talk_empty']} |" for t, e in emp.items()],
          "", f"## 2. Truncation check, {tr['model']} ({tr['digest']})", "",
          f"Every S1 extraction prompt in `{tr['cassette']}` was rendered with the model's Ollama chat template and "
          "counted with its own tokenizer (GGUF vocabulary and merges; checked against known llama-3 token ids).", "",
          "| extraction prompts | prompt tokens (min–max) | num_ctx | num_predict | prompts over num_ctx | "
          "prompt + num_predict over num_ctx |", "| --- | --- | --- | --- | --- | --- |",
          f"| {tr['extraction_prompts']} | {tr['min_tokens']}–{tr['max_tokens']} | {', '.join(map(str, tr['num_ctx']))} | "
          f"{', '.join(map(str, tr['num_predict']))} | {tr['truncated']} | {tr['over_with_reply']} |", ""]
    (OUT / "report.md").write_text("\n".join(md))
    q, l = emp["qwen2.5:7b"], emp["llama3.2:3b"]
    mac = {"SOneEmptyQwen": str(q["preference_empty"]), "SOneEmptyLlama": str(l["preference_empty"]),
           "SOneEmptyPrefN": str(l["preference_statements"]), "SOneEmptyRateQwen": f"{q['preference_empty_rate']:.3f}",
           "SOneEmptyRateLlama": f"{l['preference_empty_rate']:.3f}", "SOneExtractMaxTokens": str(tr["max_tokens"]),
           "SOneExtractNumCtx": ", ".join(map(str, tr["num_ctx"])), "SOneExtractTruncated": str(tr["truncated"])}
    (OUT / "macros.tex").write_text("% Generated by scripts/posthoc_s1_extraction.py; do not edit.\n"
                                    + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in mac.items()))
    print("\n".join(md))
    return 1 if tr["truncated"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
