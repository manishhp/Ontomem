"""LongMemEval oracle file: corpus construction for Gate 1.

Paper (App. E, p. 14): "The corpus the store ingests is every user turn of those
78 questions plus every user turn of 160 further questions drawn at random from
the other five question types ... Assistant turns are not ingested."
The draw: random.Random(seed).sample(non-KU questions in file order, 160).
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

ORACLE = Path(__file__).resolve().parents[2] / "data" / "longmemeval" / "longmemeval_oracle.json"
KU = "knowledge-update"
N_DISTRACTORS = 160


@dataclass(frozen=True)
class Turn:
    tid: str            # "<question_id>/<session index>/<turn index>" (indices into the source file)
    qid: str
    qorder: int         # question position in the file
    session_id: str
    session_idx: int
    turn_idx: int
    date: datetime
    date_str: str
    text: str
    has_answer: bool


def parse_date(s: str) -> datetime:
    """'2023/05/25 (Thu) 20:21' -> datetime."""
    day, _, rest = s.partition(" (")
    time = rest.partition(") ")[2] or "00:00"
    return datetime.strptime(f"{day} {time}", "%Y/%m/%d %H:%M")


def load_oracle(path: Path = ORACLE) -> list[dict]:
    with Path(path).open() as f:
        return json.load(f)


def draw(questions: list[dict], seed: int = 7, n: int = N_DISTRACTORS) -> tuple[list[dict], list[dict]]:
    ku = [q for q in questions if q["question_type"] == KU]
    others = [q for q in questions if q["question_type"] != KU]
    return ku, random.Random(seed).sample(others, n)


def user_turns(q: dict, qorder: int) -> list[Turn]:
    out = []
    for si, (sid, date, sess) in enumerate(zip(q["haystack_session_ids"], q["haystack_dates"], q["haystack_sessions"])):
        for ti, t in enumerate(sess):
            if t["role"] == "user":
                out.append(Turn(f"{q['question_id']}/{si}/{ti}", q["question_id"], qorder, sid, si, ti,
                                parse_date(date), date, t["content"], bool(t.get("has_answer"))))
    return out


def build_corpus(questions: list[dict], seed: int = 7, n: int = N_DISTRACTORS) -> tuple[list[Turn], dict]:
    """Ingested user turns in global order (session date, question file order, session, turn) and a record of the draw."""
    order = {q["question_id"]: i for i, q in enumerate(questions)}
    ku, drawn = draw(questions, seed, n)
    turns = [t for q in ku + drawn for t in user_turns(q, order[q["question_id"]])]
    turns.sort(key=lambda t: (t.date, t.qorder, t.session_idx, t.turn_idx))
    types: dict[str, int] = {}
    for q in drawn:
        types[q["question_type"]] = types.get(q["question_type"], 0) + 1
    record = {
        "source": "data/longmemeval/longmemeval_oracle.json (see data/MANIFEST.json for revision)",
        "rule": "user turns of all knowledge-update questions + random.Random(seed).sample(other questions in file order, n)",
        "n_distractors": n,
        "seed": seed,
        "n_questions_total": len(questions),
        "n_other_pool": len(questions) - len(ku),
        "knowledge_update_ids": [q["question_id"] for q in ku],
        "distractor_ids_in_draw_order": [q["question_id"] for q in drawn],
        "distractor_types": dict(sorted(types.items())),
        "user_turns": {"knowledge_update": sum(1 for t in turns if t.qid in {q["question_id"] for q in ku}),
                       "distractor": sum(1 for t in turns if t.qid in {q["question_id"] for q in drawn}),
                       "total": len(turns)},
        "order": "session date, then question file order, then session index, then turn index",
    }
    return turns, record


def answer_turns(q: dict, qorder: int) -> list[Turn]:
    """has_answer user turns, oldest first."""
    ts = [t for t in user_turns(q, qorder) if t.has_answer]
    return sorted(ts, key=lambda t: (t.date, t.session_idx, t.turn_idx))
