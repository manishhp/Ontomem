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

Modes:
    record  serve from the cassette when present, otherwise call the model and append
    replay  serve from the cassette only; anything unrecorded raises UnrecordedRequest
"""
from __future__ import annotations

import hashlib
import json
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
        self._replies: dict[str, list[str]] = {}
        self.hits = 0
        self.model_calls = 0
        if self.path.exists():
            with self.path.open() as f:
                for line in f:
                    if line.strip():
                        rec = json.loads(line)
                        self._replies.setdefault(rec["key"], []).append(rec["response"])

    @classmethod
    def offline(cls, tag: str, cassette_dir: Path | str = DEFAULT_CASSETTE_DIR, digest: str | None = None,
                options: dict | None = None) -> "Recorder":
        """Replay without any server: the model description is read from the cassette.
        One cassette can hold calls made with different options (e.g. num_predict);
        pass `options` to pick the description recorded with exactly those options."""
        prefix = tag.replace(":", "_").replace("/", "_") + "-" + (digest[:12] if digest else "")
        matches = sorted(Path(cassette_dir).glob(prefix + "*.jsonl"))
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

    def chat(self, messages: Sequence[Message], schema: dict | None = None, *, attempt: int = 0) -> str:
        key = request_key(self.description, messages, schema)
        have = self._replies.get(key, [])
        if attempt < len(have):
            self.hits += 1
            return have[attempt]
        if self.mode == "replay":
            raise UnrecordedRequest(f"no recorded reply #{attempt} for request {key[:12]} in {self.path}")
        if attempt != len(have):
            raise ValueError(f"attempt {attempt} requested but only {len(have)} replies recorded")
        reply = self.client.chat(messages, schema)  # TransportError propagates; nothing written
        self.model_calls += 1
        rec = {
            "key": key,
            "attempt": attempt,
            "model": self.description,
            "request": {"messages": list(messages), "schema": schema},
            "response": reply,
            "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self._replies.setdefault(key, []).append(reply)
        return reply
