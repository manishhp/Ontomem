"""Run the SPARQL queries of docs/competency_questions.md on the example the doc describes."""
import re
from datetime import datetime
from pathlib import Path

import pytest

from prefrev import ontology as o
from prefrev.store import Key, Pref, Store

DOC = Path(__file__).resolve().parents[1] / "docs" / "competency_questions.md"
_BLOCK = re.compile(r"```sparql\n# id: (\S+)\n(.*?)```", re.S)


def queries() -> dict[str, str]:
    blocks = dict(_BLOCK.findall(DOC.read_text()))
    prefixes = blocks.pop("prefixes")
    return {k: prefixes + v for k, v in blocks.items()}


def P(concept, y, m, d, *, polarity=o.POL.likes, holder=o.HLD.self, intent=o.INT.standing, context=o.CTX.any):
    return Pref(Key(holder, concept, o.ASP.general, intent, context), polarity, 0.8, datetime(y, m, d))


EXAMPLE = [  # (source id, sentence, preferences): the table in the doc, in order
    ("s1", "I love horror films.", [P(o.PRC.horror_films, 2024, 1, 5)]),
    ("s2", "I love Japanese food.", [P(o.PRC.japanese_cuisine, 2024, 1, 10)]),
    ("s3", "Ramen is too salty for me.", [P(o.PRC.ramen, 2024, 2, 1, polarity=o.POL.dislikes)]),
    ("s4", "I've gone off horror films.", [P(o.PRC.horror_films, 2024, 3, 5, polarity=o.POL.dislikes)]),
    ("s5", "Last year I watched loads of documentaries and loved them.",
     [P(o.PRC.documentaries, 2024, 3, 20, intent=o.INT.past)]),
    ("s6", "I want to eat more sushi this year.", [P(o.PRC.sushi, 2024, 4, 1, intent=o.INT.plan)]),
    ("s7", "I can't stand the coffee at work.", [P(o.PRC.coffee, 2024, 4, 2, polarity=o.POL.dislikes,
                                                   context=o.CTX.work)]),
    ("s8", "My partner loves jazz.", [P(o.PRC.jazz, 2024, 4, 3, holder=o.HLD.partner)]),
    ("s9", "I enjoy hiking but I hate hotels.", [P(o.PRC.hiking, 2024, 4, 4),
                                                 P(o.PRC.hotels, 2024, 4, 4, polarity=o.POL.dislikes)]),
]


@pytest.fixture(scope="module")
def store():
    s = Store()
    for sid, text, prefs in EXAMPLE:
        for p in prefs:
            s.add(p, text, sid)
    return s


def run(store, cq):
    return [tuple(v.toPython() if v is not None else None for v in row) for row in store.g.query(queries()[cq])]


def test_doc_has_ten_questions():
    assert sorted(queries(), key=lambda k: int(k[2:])) == [f"CQ{i}" for i in range(1, 11)]


def test_example_store_is_valid(store):
    ok, text = o.validate(store.g)
    assert ok, text


def test_cq1_current_likes_in_domain(store):
    assert set(run(store, "CQ1")) == {(str(o.PRC.japanese_cuisine),)}


def test_cq2_preference_at_date(store):
    assert run(store, "CQ2") == [(str(o.POL.likes),)]


def test_cq3_exceptions(store):
    assert set(run(store, "CQ3")) == {(str(o.PRC.ramen), str(o.PRC.japanese_cuisine))}
    assert [(n.key.concept, b.key.concept) for n, b in store.exceptions()] == [(o.PRC.ramen, o.PRC.japanese_cuisine)]


def test_cq4_key_history(store):
    assert run(store, "CQ4") == [(str(o.POL.likes), datetime(2024, 1, 5), datetime(2024, 3, 5)),
                                 (str(o.POL.dislikes), datetime(2024, 3, 5), None)]


def test_cq5_reversals(store):
    assert run(store, "CQ5") == [(str(o.PRC.horror_films), str(o.POL.likes), str(o.POL.dislikes))]


def test_cq6_plans(store):
    assert run(store, "CQ6") == [(str(o.PRC.sushi), str(o.POL.likes))]


def test_cq7_dislikes_in_context(store):
    assert set(run(store, "CQ7")) == {(str(o.PRC.coffee), str(o.CTX.work)), (str(o.PRC.ramen), str(o.CTX.any)),
                                      (str(o.PRC.horror_films), str(o.CTX.any)), (str(o.PRC.hotels), str(o.CTX.any))}


def test_cq8_other_holders(store):
    assert run(store, "CQ8") == [(str(o.HLD.partner), str(o.PRC.jazz), str(o.POL.likes))]


def test_cq9_provenance(store):
    assert set(run(store, "CQ9")) == {(str(o.PRC.hiking), str(o.POL.likes)), (str(o.PRC.hotels), str(o.POL.dislikes))}


def test_cq10_coverage_gaps(store):
    names = ["food", "italian_cuisine", "pizza", "pasta", "spicy_food", "drinks", "wine", "omakase",
             "seafood", "prawns", "meat", "chicken", "beef"]
    assert set(run(store, "CQ10")) == {(str(o.PRC[n]),) for n in names}
