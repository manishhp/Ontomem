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
   from this turn and close id (supersede); but an UPDATE whose text equals the shown memory's text after
   same_text() normalisation (case, spaces, punctuation) leaves that memory unchanged, as real Mem0 does, so it
   is treated as NONE: no closure, and the fact keeps its original source (F6 scoring fix). DELETE id → close
   id. NONE → no change. Items with empty text are skipped, as Mem0 does. Nothing is deleted from the store.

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


def same_text(a: str, b: str) -> bool:
    """Equal after lower-casing, dropping punctuation and collapsing whitespace."""
    def norm(x: str) -> str:
        return " ".join(re.sub(r"[^\w\s]", " ", x.lower()).split())
    return norm(a) == norm(b)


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
                    if ev == "UPDATE" and same_text(it["text"], old.text):
                        applied.append(("UPDATE_noop", old.fid))
                    elif ev == "UPDATE":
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


def replay_decisions(user, decisions: list[dict], noop_fix: bool) -> tuple[FactStore, dict]:
    """Rebuild one user's S1 store from recorded decisions (no model calls), with or without the F6 no-op rule.

    The recorded run is mirrored step by step to recover its fact ids (asserted against `applied`), and every
    recorded id is mapped to the rebuilt fact it stands for. A no-op UPDATE maps its recorded new fact onto the
    old one, so later events on it act on the original fact. This holds the model's replies fixed: under the
    new rule the real prompts after a no-op would differ slightly (the shown memory keeps its old sid and
    position), and `diverged` counts those later turns.
    """
    turns = {t["sid"]: t for t in user.turns}
    mirror, store, fmap = FactStore(), FactStore(), {}
    stats = {"updates": 0, "noop_updates": 0, "diverged": 0}
    seen_noop = False
    for d in decisions:
        t = turns[d["sid"]]
        sid, date = t["sid"], t["date"]
        if d["status"] in ("no_facts",):
            continue
        if seen_noop:
            stats["diverged"] += 1
        if d["status"] != "ok":                      # failures stored the raw turn
            fmap[mirror.add(sid, date, t["text"]).fid] = store.add(sid, date, t["text"]).fid
            continue
        rec = iter(d["applied"])
        for it in d["items"]:
            ev = it["event"]
            if ev == "NONE":
                continue
            a = next(rec)
            if ev == "ADD":
                mf = mirror.add(sid, date, it["text"])
                assert a[1] == mf.fid, (sid, a, mf.fid)
                fmap[mf.fid] = store.add(sid, date, it["text"]).fid
                continue
            old_m = d["shown"][int(it["id"])]["fid"]
            if a[0].endswith("_skipped_closed"):
                assert not mirror.facts[old_m].active
            elif ev == "UPDATE":
                mf = mirror.add(sid, date, it["text"])
                mirror.supersede(old_m, mf.fid, reason="update")
                assert list(a) == ["UPDATE", old_m, mf.fid], (sid, a)
            else:
                mirror.close(old_m, date, sid, reason="delete")
            old = store.facts[fmap[old_m]]
            if not old.active:
                if ev == "UPDATE" and not a[0].endswith("_skipped_closed"):
                    fmap[mf.fid] = store.add(sid, date, it["text"]).fid   # Mem0 would skip; keep the text
                continue
            if ev == "UPDATE":
                stats["updates"] += 1
                if noop_fix and same_text(it["text"], old.text):
                    stats["noop_updates"] += 1
                    seen_noop = True
                    if not a[0].endswith("_skipped_closed"):
                        fmap[mf.fid] = old.fid
                    continue
                new = store.add(sid, date, it["text"])
                store.supersede(old.fid, new.fid, reason="update")
                if not a[0].endswith("_skipped_closed"):
                    fmap[mf.fid] = new.fid
            else:
                store.close(old.fid, date, sid, reason="delete")
        assert next(rec, None) is None, sid
    return store, stats


# ---- F6: sorting UPDATEs whose text changed (report only; storage is unaffected)
_STOP = set("a an the and or of to in on at for with by is are was were be been it its this that i my me "
            "user's users user their they them he she his her s".split())


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in _STOP}


def _cover(part: set[str], whole: set[str]) -> float:
    return len(part & whole) / len(part) if part else 0.0


def classify_update(text: str, old: str, facts: list[str]) -> tuple[str, dict]:
    """A changed-text UPDATE: replaces (T is a new fact, or keeps >= 60% of the new fact N and < 50% of the old
    memory's own words O'), combines (keeps >= 75% of both: old and new in one memory), or other."""
    t, o = _words(text), _words(old)
    if any(same_text(text, f) for f in facts):
        return "replaces", {"rule": "equals a new fact"}
    n = max((_words(f) for f in facts), key=lambda w: _cover(w, t), default=set())
    kn, ko = _cover(n, t), _cover(o - n, t)
    info = {"keeps_new": round(kn, 2), "keeps_old_only": round(ko, 2)}
    if kn >= 0.6 and ko < 0.5:
        return "replaces", info
    if kn >= 0.75 and ko >= 0.75:
        return "combines", info
    return "other", info


def combines(decisions: list[dict]) -> int:
    """Applied UPDATEs (text changed) that keep both the old memory and a new fact in one memory."""
    n = 0
    for d in decisions:
        if d.get("status") != "ok":
            continue
        applied = iter(d["applied"])
        for it in d["items"]:
            if it["event"] == "NONE":
                continue
            a = next(applied)
            if a[0] == "UPDATE":
                old = d["shown"][int(it["id"])]["text"]
                n += classify_update(it["text"], old, d["facts"])[0] == "combines"
    return n
