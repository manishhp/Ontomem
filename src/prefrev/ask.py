"""ask(): one model question with one retry and honest failure accounting.

Two tries at most. A try fails when no reply arrives (TransportError) or the
reply does not pass `validate`. After the second failure ask() returns a
Failure and records it in RunStats, which marks the run incomplete. It never
substitutes a default answer.

With retry_invalid=False an invalid reply is final: ask() returns Invalid at
once (no retry: at temperature 0 the same request repeats the same reply),
counts it in stats.invalid_replies, and does NOT mark the run incomplete. The
caller decides what an invalid reply means (e.g. "no key"). Transport errors
still retry once and then fail the run.

UnrecordedRequest (replay of something never recorded) is not a model failure;
it is a reproducibility error and propagates.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

from .llm import Message, TransportError
from .recorder import Recorder

MAX_TRIES = 2


@dataclass(frozen=True)
class Answer:
    value: Any
    raw: str
    tries: int


@dataclass(frozen=True)
class Failure:
    reason: str            # "transport: …" or "invalid: …" (last try's reason)
    reasons: tuple[str, ...]
    raw: str | None        # last reply text, when one came back
    tries: int


@dataclass(frozen=True)
class Invalid:
    reason: str            # "invalid: …"
    raw: str


@dataclass
class RunStats:
    asked: int = 0
    answered: int = 0
    retried: int = 0
    transport_errors: int = 0
    invalid_replies: int = 0
    failures: list[dict] = field(default_factory=list)

    @property
    def failed(self) -> int:
        return len(self.failures)

    @property
    def complete(self) -> bool:
        return not self.failures

    def as_dict(self) -> dict:
        return {"asked": self.asked, "answered": self.answered, "failed": self.failed, "retried": self.retried,
                "transport_errors": self.transport_errors, "invalid_replies": self.invalid_replies,
                "complete": self.complete, "failures": self.failures}


def parse_json(reply: str) -> Any:
    try:
        return json.loads(reply)
    except json.JSONDecodeError as e:
        raise ValueError(f"not JSON: {e}") from e


def ask(recorder: Recorder, messages: Sequence[Message], *, stats: RunStats, schema: dict | None = None,
        validate: Callable[[str], Any] | None = None, item_id: str | None = None,
        retry_invalid: bool = True) -> Answer | Invalid | Failure:
    """`validate(reply) -> value` raises ValueError on an unacceptable reply.
    Default: JSON-parse when a schema is given, otherwise accept the text."""
    if validate is None:
        validate = parse_json if schema is not None else (lambda s: s)
    stats.asked += 1
    reasons: list[str] = []
    last_raw: str | None = None
    n_replies = 0  # index of the next recorded reply to use; transport errors do not advance it
    for tri in range(1, MAX_TRIES + 1):
        if tri > 1:
            stats.retried += 1
        try:
            raw = recorder.chat(messages, schema, attempt=n_replies)
        except TransportError as e:
            stats.transport_errors += 1
            reasons.append(f"transport: {e}")
            continue
        n_replies += 1
        last_raw = raw
        try:
            value = validate(raw)
        except ValueError as e:
            stats.invalid_replies += 1
            if not retry_invalid:
                return Invalid(reason=f"invalid: {e}", raw=raw)
            reasons.append(f"invalid: {e}")
            continue
        stats.answered += 1
        return Answer(value=value, raw=raw, tries=tri)
    failure = Failure(reason=reasons[-1], reasons=tuple(reasons), raw=last_raw, tries=MAX_TRIES)
    stats.failures.append({"item": item_id, "reasons": list(reasons), "raw": last_raw})
    return failure
