"""The one cached recorder every model call goes through.

Identity of a request = sha256 of canonical JSON of
    {tag, digest, options, messages, schema}.
Cassettes: results/cassettes/<tag with ':'→'_'>-<digest[:12]>.jsonl, one JSON
line per recorded reply, append-only, committed to git.

A request may have several recorded replies, in order: `attempt` n returns the
n-th one. This is what lets ask() retry after an invalid reply under
temperature 0 and still replay byte-for-byte offline.

Only replies the model actually returned are written (including malformed or
invalid ones). TransportError from the client propagates and nothing is
written, so a later run retries the call instead of replaying the outage.

Embeddings (`embed`) use the same cassette scheme; their identity is
    {tag, digest, options, endpoint: "embed", input}
and the recorded response is the vector.

Each newly recorded line also carries `elapsed_s`, the wall time of the model
call. It is read back on replay, so seconds per call are the same whether a
run was recorded or replayed (`seconds_per_reply`). Older lines without it
still load; they are simply not timed.

Modes:
    record  serve from the cassette when present, otherwise call the model and append
    replay  serve from the cassette only; anything unrecorded raises UnrecordedRequest
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from .llm import Message

DEFAULT_CASSETTE_DIR = Path(__file__).resolve().parents[2] / "results" / "cassettes"


class UnrecordedRequest(LookupError):
    """Replay mode met a request (or attempt) that is not in the cassette."""


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def request_key(description: dict, messages: Sequence[Message], schema: dict | None) -> str:
    ident = {
        "tag": description["tag"],
        "digest": description["digest"],
        "options": description["options"],
        "messages": list(messages),
        "schema": schema,
    }
    return hashlib.sha256(canonical(ident).encode()).hexdigest()


def embed_key(description: dict, text: str) -> str:
    ident = {"tag": description["tag"], "digest": description["digest"], "options": description["options"],
             "endpoint": "embed", "input": text}
    return hashlib.sha256(canonical(ident).encode()).hexdigest()


def cassette_name(tag: str, digest: str) -> str:
    return f"{tag.replace(':', '_').replace('/', '_')}-{digest[:12]}.jsonl"


class Recorder:
    def __init__(self, client, *, mode: str = "record", cassette_dir: Path | str = DEFAULT_CASSETTE_DIR,
                 description: dict | None = None) -> None:
        if mode not in ("record", "replay"):
            raise ValueError(f"mode must be 'record' or 'replay', not {mode!r}")
        self.client = client
        self.mode = mode
        self.description = dict(description) if description is not None else client.describe()
        self.path = Path(cassette_dir) / cassette_name(self.description["tag"], self.description["digest"])
        self._replies: dict[str, list[Any]] = {}
        self._elapsed: dict[str, list[float | None]] = {}
        self.hits = 0
        self.model_calls = 0
        self.timed_replies = 0      # replies served (hit or call) whose elapsed_s is known
        self.seconds = 0.0          # their summed elapsed_s
        if self.path.exists():
            with self.path.open() as f:
                for line in f:
                    if line.strip():
                        rec = json.loads(line)
                        self._replies.setdefault(rec["key"], []).append(rec["response"])
                        self._elapsed.setdefault(rec["key"], []).append(rec.get("elapsed_s"))

    @classmethod
    def offline(cls, tag: str, cassette_dir: Path | str = DEFAULT_CASSETTE_DIR, digest: str | None = None,
                options: dict | None = None) -> "Recorder":
        """Replay without any server: the model description is read from the cassette.
        One cassette can hold calls made with different options (e.g. num_predict);
        pass `options` to pick the description recorded with exactly those options."""
        stem = tag.replace(":", "_").replace("/", "_") + "-"
        want = re.compile(re.escape(stem) + (re.escape(digest[:12]) if digest else "[0-9a-f]{12}") + r"\.jsonl")
        # exact <tag>-<digest12>.jsonl, so tag "a" never picks up the cassette of tag "a-b"
        matches = sorted(p for p in Path(cassette_dir).glob(stem + "*.jsonl") if want.fullmatch(p.name))
        if len(matches) != 1:
            raise UnrecordedRequest(f"need exactly one cassette for {tag!r} in {cassette_dir}, found {len(matches)}")
        description = None
        with matches[0].open() as f:
            for line in f:
                if line.strip():
                    model = json.loads(line)["model"]
                    if options is None or model["options"] == options:
                        description = model
                        break
        if description is None:
            raise UnrecordedRequest(f"no call recorded with options {options} in {matches[0]}")
        return cls(None, mode="replay", cassette_dir=cassette_dir, description=description)

    def recorded(self, messages: Sequence[Message], schema: dict | None = None) -> int:
        return len(self._replies.get(request_key(self.description, messages, schema), []))

    def seconds_per_reply(self) -> float | None:
        return self.seconds / self.timed_replies if self.timed_replies else None

    def _time(self, key: str, attempt: int) -> None:
        e = self._elapsed.get(key, [])
        if attempt < len(e) and e[attempt] is not None:
            self.timed_replies += 1
            self.seconds += e[attempt]

    def chat(self, messages: Sequence[Message], schema: dict | None = None, *, attempt: int = 0) -> str:
        key = request_key(self.description, messages, schema)
        return self._serve(key, attempt, lambda: self.client.chat(messages, schema),
                           {"messages": list(messages), "schema": schema})

    def embed(self, text: str) -> list[float]:
        """One embedding; a vector is deterministic, so there is only ever attempt 0."""
        return self._serve(embed_key(self.description, text), 0, lambda: self.client.embed(text),
                           {"endpoint": "embed", "input": text})

    def _serve(self, key: str, attempt: int, call, request: dict):
        have = self._replies.get(key, [])
        if attempt < len(have):
            self.hits += 1
            self._time(key, attempt)
            return have[attempt]
        if self.mode == "replay":
            raise UnrecordedRequest(f"no recorded reply #{attempt} for request {key[:12]} in {self.path}")
        if attempt != len(have):
            raise ValueError(f"attempt {attempt} requested but only {len(have)} replies recorded")
        t0 = time.perf_counter()
        reply = call()  # TransportError propagates; nothing written
        elapsed = round(time.perf_counter() - t0, 4)
        self.model_calls += 1
        rec = {
            "key": key,
            "attempt": attempt,
            "model": self.description,
            "request": request,
            "response": reply,
            "elapsed_s": elapsed,
            "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self._replies.setdefault(key, []).append(reply)
        self._elapsed.setdefault(key, []).append(elapsed)
        self._time(key, attempt)
        return reply
