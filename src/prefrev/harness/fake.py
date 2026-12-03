"""Scripted fake replies for dry runs: one dispatcher for every F5 prompt, deterministic by hash.

It exercises every branch (keys, nulls, invalid replies, ADD/UPDATE/DELETE, NONE) without a GPU. Its numbers
mean nothing.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re

from prefrev.gate1 import fake_reply as gate1_fake


def _h(s: str) -> int:
    return int(hashlib.sha256(s.encode()).hexdigest(), 16)


def reply(messages, schema=None) -> str:
    text = messages[-1]["content"]
    first = messages[0]["content"]
    h = _h(text)
    if first.startswith("You are a Personal Information Organizer"):
        turn = text.split("user: ", 1)[1].strip()
        if h % 23 == 0:
            return "Here are the facts."
        return json.dumps({"facts": [turn] if len(turn.split()) >= 5 else []})
    if "smart memory manager" in text:
        ids = re.findall(r"'id': '(\d+)'", text)
        facts = ast.literal_eval(text.split("```\n    ", 2)[-1].split("\n    ```", 1)[0]) if "```" in text else []
        if h % 19 == 0:
            return "not json"
        items = []
        if ids and h % 3 == 0:
            items.append({"id": ids[0], "text": facts[0] if facts else "x", "event": "UPDATE", "old_memory": "?"})
        elif ids and h % 3 == 1:
            items.append({"id": ids[0], "text": "old", "event": "DELETE"})
            items += [{"id": str(len(ids) + i), "text": f, "event": "ADD"} for i, f in enumerate(facts)]
        else:
            items += [{"id": str(len(ids) + i), "text": f, "event": "ADD"} for i, f in enumerate(facts)]
        return json.dumps({"memory": items})
    if text.startswith("Read one message that a user wrote"):
        msg = text.rsplit("Message: ", 1)[1]
        words = re.findall(r"[a-z']+", msg.lower())
        if h % 29 == 0:
            return "{}"
        pref = len(words) >= 5
        holder = next((v for k, v in (("pal", "friend"), ("friend", "friend"), ("mother", "parent"), ("father", "parent"),
                                      ("kid", "child"), ("little one", "child"), ("girlfriend", "partner"),
                                      ("boyfriend", "partner")) if k in msg.lower()), "self")
        phrase = " ".join(words[-3:-1]) if pref else ""
        return json.dumps({"is_preference": pref, "holder": holder, "concept_phrase": phrase, "aspect": "general",
                           "intent": "standing", "context": "any",
                           "polarity": "dislikes" if re.search(r"n't|not|hate|dislike", msg.lower()) else "likes",
                           "strength": ["weak", "moderate", "strong"][h % 3]})
    if text.startswith("You are a personal assistant. Below is what you remember"):
        ids = schema["properties"]["answer"]["enum"]
        return "maybe" if h % 31 == 0 else json.dumps({"answer": ids[h % len(ids)]})
    if "Choose the concept from the list" in text:
        ids = schema["properties"]["concept"]["enum"]
        return json.dumps({"concept": ids[h % len(ids)]})
    return gate1_fake(messages, schema)


def embedder(text: str) -> list[float]:
    h = _h(text.split(": ", 1)[-1])
    return [((h >> (8 * i)) & 0xFF) / 255.0 - 0.5 for i in range(16)]
