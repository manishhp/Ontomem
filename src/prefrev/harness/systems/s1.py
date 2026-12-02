"""S1: Mem0-style updater (Mem0 v1.0.11, `Memory._add_to_vector_store`), on the shared store and ranker.

Per turn:
1. Extraction: system = USER_MEMORY_EXTRACTION_PROMPT (docs/prompts/s1_mem0_extract.md, TODAY = turn date),
   user = "Input:\\nuser: <turn>\\n" (Mem0's parse_messages), Ollama format "json". Reply → list of fact strings,
   parsed as Mem0 does (remove_code_blocks, then extract_json; normalize_facts).
2. No facts → nothing is stored (Mem0 skips the update call).
3. Search: for each new fact, the 5 highest-ranked active facts by the shared BM25 ranker (card §1: "the five
   highest-scoring active facts"; Mem0 uses vector search with limit=5). Union, de-duplicated, ids renumbered
   "0".."n-1" (Mem0's temp_uuid_mapping).
4. Update: one call with Mem0's update prompt (+ the rules addendum for S1-rules).
   ADD → store the item's text as a new fact from this turn. UPDATE id → store the item's text as a new fact
   from this turn and close id (supersede). DELETE id → close id. NONE → no change. Items with empty text are
   skipped, as Mem0 does. Nothing is deleted from the store.

Invalid replies are not retried (temperature 0) and are counted. Unlike Mem0, which silently stores nothing on
a bad reply, an invalid or failed reply here stores the turn's raw text as one keyless fact (approved F5 plan,
decision 4), so the failure is visible and costs only resolution. A reply is invalid if it is not a JSON object
with a list under "facts"/"memory", if an event is unknown, or if UPDATE/DELETE names an id that was not shown.
"""
from __future__ import annotations

import json
import re

from prefrev.ask import Answer, Failure, ask
from prefrev.prompts import load, render

from ..context import Ctx
from ..retrieve import Retriever
from ..store import FactStore

TOP = 5
EVENTS = ("ADD", "UPDATE", "DELETE", "NONE")


# ---- Mem0 v1.0.11 mem0/memory/utils.py helpers, re-implemented (Apache-2.0)
def remove_code_blocks(content: str) -> str:
    m = re.match(r"^```[a-zA-Z0-9]*\n([\s\S]*?)\n```$", content.strip())
    res = m.group(1).strip() if m else content.strip()
    return re.sub(r"<think>.*?</think>", "", res, flags=re.DOTALL).strip()


def extract_json(text: str) -> str:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if m:
        return m.group(1)
    a, b = text.find("{"), text.rfind("}")
    return text[a:b + 1] if a != -1 and b > a else text


def _load(raw: str):
    cleaned = remove_code_blocks(raw)
    try:
        return json.loads(cleaned, strict=False)
    except json.JSONDecodeError:
        try:
            return json.loads(extract_json(raw), strict=False)
        except json.JSONDecodeError as e:
            raise ValueError(f"not JSON: {e.msg}") from e


def parse_facts(raw: str) -> list[str]:
    if not raw.strip():
        return []
    v = _load(raw)
    if not isinstance(v, dict) or not isinstance(v.get("facts"), list):
        raise ValueError("no 'facts' list")
    out = []
    for item in v["facts"]:     # normalize_facts
        fact = item if isinstance(item, str) else (item.get("fact") or item.get("text")) if isinstance(item, dict) else None
        if isinstance(fact, str) and fact.strip():
            out.append(fact.strip())
    return out


def parse_update(n_shown: int):
    ids = {str(i) for i in range(n_shown)}

    def validate(raw: str) -> list[dict]:
        if not raw.strip():
            raise ValueError("empty reply")
        v = _load(raw)
        if not isinstance(v, dict) or not isinstance(v.get("memory"), list):
            raise ValueError("no 'memory' list")
        items = []
        for it in v["memory"]:
            if not isinstance(it, dict):
                raise ValueError("memory item not an object")
            text, ev = it.get("text"), it.get("event")
            if not text:
                continue        # Mem0 skips items with empty text
            if ev not in EVENTS:
                raise ValueError(f"unknown event {ev!r}")
            if ev in ("UPDATE", "DELETE") and str(it.get("id")) not in ids:
                raise ValueError(f"{ev} on id {it.get('id')!r}, not among the {n_shown} shown")
            items.append({"id": None if it.get("id") is None else str(it.get("id")), "text": str(text), "event": ev})
        return items
    return validate


def extract_messages(text: str, date: str) -> list[dict]:
    return [{"role": "system", "content": render("s1_mem0_extract", TODAY=date[:10])},
            {"role": "user", "content": f"Input:\nuser: {text}\n"}]


def update_messages(shown: list[dict], facts: list[str], rules: bool) -> list[dict]:
    prompt = load("s1_mem0_update") + ("\n\n" + load("s1_rules_addendum") if rules else "")
    part = render("s1_mem0_memory_part", MEMORY=str(shown)) if shown else load("s1_mem0_memory_empty")
    return [{"role": "user", "content": render("s1_mem0_update_wrapper", PROMPT=prompt, MEMORY_PART=part,
                                               NEW_FACTS=str(facts))}]


def make(rules: bool):
    name = "S1-rules" if rules else "S1"

    def run(user, ctx: Ctx):
        store, decisions = FactStore(), []
        for t in user.turns:
            sid, date, text = t["sid"], t["date"], t["text"]
            rec: dict = {"sid": sid, "key": None}
            # extraction is identical for S1 and S1-rules, so S1-rules' extraction calls are cache hits
            r = ask(ctx.chat["s1_extract"], extract_messages(text, date), stats=ctx.stat(f"{name}-extract"), schema="json",
                    validate=parse_facts, retry_invalid=False, item_id=f"s1x:{sid}")
            if not isinstance(r, Answer):
                store.add(sid, date, text)
                kind = "failure" if isinstance(r, Failure) else "invalid"
                decisions.append({**rec, "status": f"extract_{kind}", "reason": r.reason, "raw": r.raw})
                continue
            facts = r.value
            rec["facts"] = facts
            if not facts:
                decisions.append({**rec, "status": "no_facts", "raw": r.raw})
                continue
            active = store.active()
            ret = Retriever(active)
            shown_facts = []
            for fact in facts:
                for f in ret.top(fact, TOP):
                    if all(f.fid != s.fid for s in shown_facts):
                        shown_facts.append(f)
            shown = [{"id": str(i), "text": f.text} for i, f in enumerate(shown_facts)]
            rec["shown"] = [{"id": str(i), "fid": f.fid, "sid": f.sid, "text": f.text} for i, f in enumerate(shown_facts)]
            u = ask(ctx.chat["s1_update"], update_messages(shown, facts, rules), stats=ctx.stat(name), schema="json",
                    validate=parse_update(len(shown)), retry_invalid=False, item_id=f"{name}:{sid}")
            if not isinstance(u, Answer):
                store.add(sid, date, text)
                kind = "failure" if isinstance(u, Failure) else "invalid"
                decisions.append({**rec, "status": f"update_{kind}", "reason": u.reason, "raw": u.raw})
                continue
            applied = []
            for it in u.value:
                ev = it["event"]
                if ev == "ADD":
                    applied.append(("ADD", store.add(sid, date, it["text"]).fid))
                elif ev in ("UPDATE", "DELETE"):
                    old = shown_facts[int(it["id"])]
                    if not old.active:              # e.g. two items on the same id
                        applied.append((f"{ev}_skipped_closed", old.fid))
                        continue
                    if ev == "UPDATE":
                        new = store.add(sid, date, it["text"])
                        store.supersede(old.fid, new.fid, reason="update")
                        applied.append(("UPDATE", old.fid, new.fid))
                    else:
                        store.close(old.fid, date, sid, reason="delete")
                        applied.append(("DELETE", old.fid))
            decisions.append({**rec, "status": "ok", "items": u.value, "applied": applied, "raw": u.raw})
        return store, decisions

    run.__name__ = name
    return name, run
