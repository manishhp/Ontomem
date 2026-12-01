import json
import random

import pytest

from prefrev.lme import ORACLE, answer_turns, build_corpus, draw, load_oracle, parse_date


def test_parse_date():
    d = parse_date("2023/05/25 (Thu) 20:21")
    assert (d.year, d.month, d.day, d.hour, d.minute) == (2023, 5, 25, 20, 21)


def test_corpus_user_turns_only_in_date_order(mini_questions):
    turns, rec = build_corpus(mini_questions, seed=7, n=2)
    assert all("assistant" not in t.tid for t in turns)
    assert [t.date for t in turns] == sorted(t.date for t in turns)
    assert rec["user_turns"]["total"] == len(turns) == 2 + 2 + 1 + 1 + 1 + 1
    # every text is a user turn of the source
    src = {(q["question_id"], si, ti): t for q in mini_questions for si, s in enumerate(q["haystack_sessions"])
           for ti, t in enumerate(s)}
    for t in turns:
        q, si, ti = t.tid.split("/")
        assert src[(q, int(si), int(ti))]["role"] == "user"


def test_draw_is_seeded_and_excludes_ku(mini_questions):
    ku, d = draw(mini_questions, seed=7, n=1)
    others = [q for q in mini_questions if q["question_type"] != "knowledge-update"]
    assert d == random.Random(7).sample(others, 1)
    assert {q["question_id"] for q in ku} == {"ku1", "ku2", "ku3_abs"}


def test_answer_turns_sorted_by_date_not_file_order(mini_questions):
    old, new = answer_turns(mini_questions[0], 0)
    assert "27:12" in old.text and "25:50" in new.text


@pytest.mark.skipif(not ORACLE.exists(), reason="LongMemEval not downloaded")
def test_real_corpus_counts():
    qs = load_oracle()
    turns, rec = build_corpus(qs, seed=7)
    assert rec["user_turns"] == {"knowledge_update": 915, "distractor": 1672, "total": 2587}
    assert len(rec["distractor_ids_in_draw_order"]) == 160 and rec["n_other_pool"] == 422
