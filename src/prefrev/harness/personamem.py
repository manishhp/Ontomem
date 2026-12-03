"""PersonaMem (exploratory; pre-registration H3): ingest user turns into a memory system, answer each question
from that system's memory block. Data: data/personamem/ (questions_32k.csv, shared_contexts_32k.jsonl).

- Each shared context is one user. Only `role == "user"` messages are ingested, with the "User: " prefix
  stripped; system (persona) and assistant messages are skipped. sid = pm-<context id[:8]>-m<index>; dates are
  synthetic (one minute per message index), so the block's dates carry no information.
- A question at end_index_in_shared_context sees the facts active just before that index.
- Systems: S0, S2-eager-storekeys, S3, S4 (S1 is left out for cost: it was the costliest pass at Gate 2).
- Memory block: k = 6 facts, B = 6,000 characters (PersonaMem only; see BUDGET).
- Answer: prompt docs/prompts/personamem_answer.md; reply {"answer": letter}, schema-checked. A failed or
  invalid answer is counted, never replaced by a default.
"""
from __future__ import annotations

import ast
import csv
import json
import random
import re
from datetime import datetime, timedelta
from pathlib import Path

from prefrev.ask import Answer, Failure, ask
from prefrev.prompts import render

from . import fields as fx
from .data import User
from .retrieve import Retriever
from .systems import s0, s2, s3, s4

DATA = Path(__file__).resolve().parents[3] / "data" / "personamem"
SYSTEMS = ("S0", "S2-eager-storekeys", "S3", "S4")
UPDATE_TYPES = ("track_full_preference_evolution", "recalling_the_reasons_behind_previous_updates")
SEPARATE_TYPES = ("recall_user_shared_facts",)
CONTROL_TYPES = ("suggest_new_ideas", "generalizing_to_new_scenarios", "provide_preference_aligned_recommendations",
                 "recalling_facts_mentioned_by_the_user")
ANSWER_CAP = 16
# Memory block for PersonaMem only (Harsh, 2026-12-03): k = 6 facts, B = 6,000 characters. PersonaMem user turns
# have a median of 680 characters against 55 in PrefRev, so B = 800 held at most one fact (smoke,
# results/personamem-smoke/); the base paper also used a larger budget on public corpora (1,200). PrefRev keeps
# k = 6, B = 800 (retrieve.K, retrieve.BUDGET).
K = 6
BUDGET = 6000
T0 = datetime(2000, 1, 1)


def date_of(index: int) -> str:
    return (T0 + timedelta(minutes=index)).isoformat(timespec="minutes")


def parse_options(s: str) -> list[str]:
    """`all_options` is JSON in some rows and a Python list literal in others (results/personamem_inspection.md)."""
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        return ast.literal_eval(s)


def load_questions(path: Path = DATA / "questions_32k.csv") -> list[dict]:
    with path.open() as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["options"] = parse_options(r["all_options"])
        r["end_index"] = int(r["end_index_in_shared_context"])
        r["answer_letter"] = r["correct_answer"].strip().strip("()").lower()
    return rows


def load_contexts(ids: set[str], path: Path = DATA / "shared_contexts_32k.jsonl") -> dict[str, list[dict]]:
    out = {}
    with path.open() as f:
        for line in f:
            d = json.loads(line)
            for k, v in d.items():
                if k in ids:
                    out[k] = v
    return out


def user_turns(ctx_id: str, messages: list[dict], upto: int) -> list[dict]:
    turns = []
    for i, m in enumerate(messages[:upto]):
        if m.get("role") != "user":
            continue
        text = m["content"]
        text = text[len("User: "):] if text.startswith("User: ") else text
        turns.append({"sid": f"pm-{ctx_id[:8]}-m{i:03d}", "uid": ctx_id, "date": date_of(i), "text": text.strip(),
                      "is_preference": None, "gold": None})
    return turns


def build_users(questions: list[dict], contexts: dict[str, list[dict]]) -> list[User]:
    """One user per shared context, ingested up to the furthest question on it."""
    upto: dict[str, int] = {}
    for q in questions:
        upto[q["shared_context_id"]] = max(upto.get(q["shared_context_id"], 0), q["end_index"])
    return [User(c, user_turns(c, contexts[c], n), []) for c, n in sorted(upto.items())]


def smoke_persona(questions: list[dict], contexts_turns) -> str:
    """The persona with the fewest user turns to ingest for its control-type questions (ties: lowest id).
    contexts_turns(context id, end index) -> number of user turns before that index."""
    need: dict[str, dict[str, int]] = {}
    for q in questions:
        if q["question_type"] in CONTROL_TYPES:
            c = need.setdefault(q["persona_id"], {})
            c[q["shared_context_id"]] = max(c.get(q["shared_context_id"], 0), q["end_index"])
    cost = {p: sum(contexts_turns(c, n) for c, n in cs.items()) for p, cs in need.items()}
    return min(cost, key=lambda p: (cost[p], int(p)))


def active_at(store, index: int) -> list:
    d = date_of(index)
    return [f for f in store.facts if f.date < d and (f.valid_to is None or f.valid_to >= d)]


def options_text(options: list[str]) -> str:
    return "\n".join(o.strip() for o in options)


def letters(options: list[str]) -> list[str]:
    out = []
    for o in options:
        m = re.match(r"\s*\(([a-z])\)", o)
        if not m:
            raise ValueError(f"option without a letter: {o[:40]!r}")
        out.append(m.group(1))
    return out


def answer_messages(block: str, q: dict) -> tuple[list[dict], dict]:
    schema = {"type": "object", "properties": {"answer": {"enum": letters(q["options"])}}, "required": ["answer"]}
    return [{"role": "user", "content": render("personamem_answer", MEMORY=block, QUESTION=q["user_question_or_message"],
                                               OPTIONS=options_text(q["options"]))}], schema


def parse_answer(allowed: list[str]):
    def validate(raw: str) -> str:
        try:
            v = json.loads(raw)
        except json.JSONDecodeError as e:
            raise ValueError(f"not JSON: {e.msg}") from e
        a = v.get("answer") if isinstance(v, dict) else None
        if a not in allowed:
            raise ValueError(f"answer {a!r} not an option letter")
        return a
    return validate


def ingest(users: list[User], ctx, systems=SYSTEMS, log=print) -> dict:
    """system -> uid -> FactStore (and decisions), reusing the PrefRev systems unchanged."""
    fns = {"S0": s0.run, "S3": s3.run, "S4": s4.run, "S2-eager-storekeys": s2.make("eager", "storekeys")[1]}
    fx.run_pass(users, ctx)
    log("fields: done")
    if "S4" in systems:
        s4.prepare(users, ctx)
        log("S4 embed: done")
    stores, decisions = {}, {}
    for name in systems:
        stores[name], decisions[name] = {}, {}
        for u in users:
            stores[name][u.uid], decisions[name][u.uid] = fns[name](u, ctx)
        log(f"{name}: done")
    return {"stores": stores, "decisions": decisions}


def answer_all(questions: list[dict], stores: dict, ctx, k: int = K, budget: int = BUDGET) -> dict[str, list[dict]]:
    out = {}
    for name, by_uid in stores.items():
        rows = []
        for q in questions:
            facts = active_at(by_uid[q["shared_context_id"]], q["end_index"])
            block, shown = Retriever(facts).block(q["user_question_or_message"], k=k, budget=budget)
            msgs, schema = answer_messages(block, q)
            r = ask(ctx.chat["pm_answer"], msgs, stats=ctx.stat("pm_answer"), schema=schema,
                    validate=parse_answer(letters(q["options"])), retry_invalid=False,
                    item_id=f"pm:{name}:{q['question_id']}")
            got = r.value if isinstance(r, Answer) else None
            rows.append({"question_id": q["question_id"], "persona_id": q["persona_id"],
                         "question_type": q["question_type"], "answer": got, "gold": q["answer_letter"],
                         "correct": got == q["answer_letter"] if got is not None else None,
                         "status": "ok" if isinstance(r, Answer) else ("failure" if isinstance(r, Failure) else "invalid"),
                         "shown_sids": [f.sid for f in shown], "n_active": len(facts)})
        out[name] = rows
    return out


def accuracy(rows: list[dict], n: int = 1000, seed: int = 7) -> dict:
    """By question type: n, answered, accuracy (unanswered count as wrong), persona-level bootstrap 95% CI."""
    out = {}
    for t in sorted({r["question_type"] for r in rows}):
        rs = [r for r in rows if r["question_type"] == t]
        by: dict[str, list] = {}
        for r in rs:
            by.setdefault(r["persona_id"], []).append(bool(r["correct"]))
        ps = sorted(by)
        rng, reps = random.Random(seed), []
        for _ in range(n):
            v = [x for p in (rng.choice(ps) for _ in ps) for x in by[p]]
            reps.append(sum(v) / len(v))
        reps.sort()
        out[t] = {"n": len(rs), "answered": sum(r["status"] == "ok" for r in rs), "personas": len(ps),
                  "accuracy": sum(bool(r["correct"]) for r in rs) / len(rs),
                  "ci": [reps[int(0.025 * (n - 1))], reps[int(0.975 * (n - 1))]]}
    return out
