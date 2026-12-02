"""The shared field-extraction call for S3, S4 and S4-lookup (docs/prompts/f5_fields_v2.md; v1 = f5_fields.md).

One call per turn, schema-constrained. Gold-fields mode builds the same object from the gold statement; it is
a diagnostic only and never feeds a headline number.
"""
from __future__ import annotations

import json
import random
import re
from dataclasses import asdict, dataclass

from prefrev.ask import Answer, Failure, ask
from prefrev.gate1 import norm_key_part
from prefrev.prompts import render

from .context import Ctx

PROMPT = "f5_fields_v2"     # F6 revision 1 (made on dev): value definitions + coverage-drawn train examples
EXAMPLE_SEED = 7

HOLDERS = ["self", "partner", "child", "parent", "friend", "colleague"]
ASPECTS = ["general", "price", "quality", "timing", "place"]
INTENTS = ["standing", "past", "plan"]
CONTEXTS = ["any", "home", "work", "travel", "social"]
POLARITIES = ["likes", "dislikes"]
STRENGTHS = {"weak": 0.4, "moderate": 0.7, "strong": 1.0}
GOLD_STRENGTH = {v: k for k, v in STRENGTHS.items()}

SCHEMA = {
    "type": "object",
    "properties": {
        "is_preference": {"type": "boolean"},
        "holder": {"enum": HOLDERS},
        "concept_phrase": {"type": "string"},
        "aspect": {"enum": ASPECTS},
        "intent": {"enum": INTENTS},
        "context": {"enum": CONTEXTS},
        "polarity": {"enum": POLARITIES},
        "strength": {"enum": list(STRENGTHS)},
    },
    "required": ["is_preference", "holder", "concept_phrase", "aspect", "intent", "context", "polarity", "strength"],
}
_LEADING = re.compile(r"^(?:(?:the|a|an|my|some)\s+)+")


def norm_phrase(s: str) -> str:
    """gate1.norm_key_part (lower case, punctuation to spaces) minus leading the/a/an/my/some."""
    return _LEADING.sub("", norm_key_part(s)).strip()


@dataclass
class Fields:
    status: str                  # ok | invalid | failure | gold
    is_preference: bool = False
    holder: str | None = None
    phrase: str | None = None
    aspect: str | None = None
    intent: str | None = None
    context: str | None = None
    polarity: str | None = None
    strength: float | None = None
    raw: str | None = None
    reason: str | None = None

    @property
    def usable(self) -> bool:
        """A preference with a non-empty normalised phrase: S3/S4 can key it."""
        return self.status in ("ok", "gold") and self.is_preference and bool(norm_phrase(self.phrase or ""))

    def as_dict(self) -> dict:
        return asdict(self)


def parse_fields(raw: str) -> dict:
    try:
        v = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"not JSON: {e.msg}") from e
    if not isinstance(v, dict):
        raise ValueError("not an object")
    for k, allowed in (("holder", HOLDERS), ("aspect", ASPECTS), ("intent", INTENTS), ("context", CONTEXTS),
                       ("polarity", POLARITIES), ("strength", list(STRENGTHS))):
        if v.get(k) not in allowed:
            raise ValueError(f"{k}={v.get(k)!r} not in the value set")
    if not isinstance(v.get("is_preference"), bool):
        raise ValueError("is_preference not a boolean")
    if not isinstance(v.get("concept_phrase"), str):
        raise ValueError("concept_phrase not a string")
    return v


def messages(text: str) -> list[dict]:
    return [{"role": "user", "content": render(PROMPT, TURN=text)}]


def gold_reply(turn: dict) -> dict:
    """The reply the prompt asks for, built from a statement's gold labels (field order as in SCHEMA)."""
    if not turn["is_preference"]:
        return {"is_preference": False, "holder": "self", "concept_phrase": "", "aspect": "general",
                "intent": "standing", "context": "any", "polarity": "likes", "strength": "moderate"}
    g = turn["gold"]
    return {"is_preference": True, "holder": g["holder"], "concept_phrase": turn["phrase"], "aspect": g["aspect"],
            "intent": g["intent"], "context": g["context"], "polarity": g["polarity"],
            "strength": GOLD_STRENGTH[float(g["strength"])]}


COVER = ("aspect", "intent", "context")


def _values(t: dict) -> set[tuple[str, str]]:
    return {(k, t["gold"][k]) for k in COVER} if t["is_preference"] else set()


def missing_values(train_turns: list[dict]) -> list[tuple[str, str]]:
    """Aspect, intent and context values that no train preference shows (the examples cannot cover them)."""
    present = set().union(*(_values(t) for t in train_turns))
    allv = {("aspect", a) for a in ASPECTS} | {("intent", i) for i in INTENTS} | {("context", c) for c in CONTEXTS}
    return sorted(allv - present)


def example_turns(train_turns: list[dict]) -> list[dict]:
    """Coverage draw: shuffle train (sorted by sid) with random.Random(7); walk it, taking a preference only if it
    shows an aspect, intent or context value not yet shown, and the first small-talk turn; stop once every value
    that occurs in train is shown and the small talk is taken."""
    assert all(t["sid"].startswith("train-") for t in train_turns), "examples come from train only"
    pool = sorted(train_turns, key=lambda t: t["sid"])
    random.Random(EXAMPLE_SEED).shuffle(pool)
    target = set().union(*(_values(t) for t in pool))
    seen: set = set()
    small_talk, picked = False, []
    for t in pool:
        if not t["is_preference"]:
            if not small_talk:
                picked.append(t)
                small_talk = True
        elif _values(t) - seen:
            picked.append(t)
            seen |= _values(t)
        if seen == target and small_talk:
            break
    return picked


def examples_text(train_turns: list[dict]) -> str:
    """The prompt's fixed examples (example_turns), each answered with its gold labels."""
    return "\n\n".join(f"Message: {t['text']}\nJSON: {json.dumps(gold_reply(t))}" for t in example_turns(train_turns))


def from_gold(turn: dict) -> Fields:
    g = turn["gold"]
    if not turn["is_preference"]:
        return Fields("gold", False)
    return Fields("gold", True, g["holder"], turn["phrase"], g["aspect"], g["intent"], g["context"], g["polarity"],
                  float(g["strength"]))


def extract(turn: dict, ctx: Ctx) -> Fields:
    if ctx.gold_fields:
        return from_gold(turn)
    r = ask(ctx.chat["fields"], messages(turn["text"]), stats=ctx.stat("fields"), schema=SCHEMA,
            validate=parse_fields, retry_invalid=False, item_id=f"fields:{turn['sid']}")
    if isinstance(r, Failure):
        return Fields("failure", raw=r.raw, reason=r.reason)
    if not isinstance(r, Answer):
        return Fields("invalid", raw=r.raw, reason=r.reason)
    v = r.value
    return Fields("ok", v["is_preference"], v["holder"], v["concept_phrase"], v["aspect"], v["intent"], v["context"],
                  v["polarity"], STRENGTHS[v["strength"]], raw=r.raw)


def run_pass(users, ctx: Ctx) -> None:
    """Fill ctx.fields for every turn of every user (one call each, cached by the recorder)."""
    for u in users:
        for t in u.turns:
            if t["sid"] not in ctx.fields:
                ctx.fields[t["sid"]] = extract(t, ctx)
