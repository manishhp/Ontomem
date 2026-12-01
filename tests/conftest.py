"""Shared synthetic LongMemEval-shaped data for offline tests."""
import pytest


def session(*turns):
    out = []
    for role, text, ans in turns:
        t = {"role": role, "content": text}
        t["has_answer"] = ans
        out.append(t)
    return out


@pytest.fixture
def mini_questions():
    """Two knowledge-update questions (two answer turns each), one abstention KU, two distractors."""
    q1 = {
        "question_id": "ku1", "question_type": "knowledge-update",
        "question": "What was my personal best time in the charity 5K run?", "answer": "25:50",
        "question_date": "2023/06/01 (Thu) 00:58",
        "haystack_session_ids": ["s1b", "s1a"],          # oracle sessions are unsorted
        "haystack_dates": ["2023/05/27 (Sat) 10:20", "2023/05/25 (Thu) 20:21"],
        "haystack_sessions": [
            session(("user", "I'm training again. I hope to beat my personal best time of 25:50 this time.", True),
                    ("assistant", "Great goal!", False)),
            session(("user", "Can you help with soccer drills?", False), ("assistant", "Sure.", False),
                    ("user", "I set a personal best time in a charity 5K run with a time of 27:12. Any tips?", True),
                    ("assistant", "Congrats!", False)),
        ],
        "answer_session_ids": ["s1b", "s1a"],
    }
    q2 = {
        "question_id": "ku2", "question_type": "knowledge-update",
        "question": "Which city do I live in now?", "answer": "Lisbon",
        "question_date": "2023/09/01 (Fri) 09:00",
        "haystack_session_ids": ["s2a", "s2b"],
        "haystack_dates": ["2023/03/01 (Wed) 09:00", "2023/08/01 (Tue) 09:00"],
        "haystack_sessions": [
            session(("user", "I live in Porto and love it. The food is great.", True), ("assistant", "Nice.", False)),
            session(("user", "I just moved to Lisbon last week! Where should I eat?", True), ("assistant", "Try...", False)),
        ],
        "answer_session_ids": ["s2a", "s2b"],
    }
    q3 = {
        "question_id": "ku3_abs", "question_type": "knowledge-update", "question": "What is my cat's name?",
        "answer": "unknown", "question_date": "2023/09/01 (Fri) 09:00",
        "haystack_session_ids": ["s3"], "haystack_dates": ["2023/04/01 (Sat) 09:00"],
        "haystack_sessions": [session(("user", "I have a dog.", False), ("assistant", "Cool.", False))],
        "answer_session_ids": ["s3"],
    }
    d1 = {
        "question_id": "d1", "question_type": "single-session-user", "question": "Q?", "answer": "A",
        "question_date": "2023/09/01 (Fri) 09:00",
        "haystack_session_ids": ["sd1"], "haystack_dates": ["2023/05/26 (Fri) 12:00"],
        "haystack_sessions": [session(("user", "My personal best in chess is a 1,850 rating.", True),
                                      ("assistant", "Wow.", False))],
        "answer_session_ids": ["sd1"],
    }
    d2 = {
        "question_id": "d2", "question_type": "multi-session", "question": "Q2?", "answer": "B",
        "question_date": "2023/09/01 (Fri) 09:00",
        "haystack_session_ids": ["sd2"], "haystack_dates": ["2023/01/01 (Sun) 08:00"],
        "haystack_sessions": [session(("user", "I like jazz.", False), ("assistant", "Me too.", False))],
        "answer_session_ids": ["sd2"],
    }
    return [q1, d1, q2, q3, d2]
