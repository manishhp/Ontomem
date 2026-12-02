import collections
import csv
from pathlib import Path

import pytest
from rdflib.namespace import SKOS

from prefrev import ontology as o

DATA = Path(__file__).resolve().parents[1] / "data" / "personamem" / "questions_32k.csv"


def test_files_parse_and_concept_count():
    g = o.ontology()
    assert len(g) > 0
    assert 60 <= len(o.concepts()) <= 100


def test_tree_depth():
    depths = {c: len(o.ancestors(c)) for c in o.concepts()}
    assert max(depths.values()) == 4
    assert [c for c, d in depths.items() if d == 4] == [o.PRC.omakase]  # the only 4th level
    tops = set(o.ontology().subjects(SKOS.topConceptOf, o.SCHEME))
    assert {c for c in o.concepts() if len(o.ancestors(c)) == 1} == tops
    # every top concept has something under it
    assert all(any(o.ancestors(c)[-1] == t and c != t for c in o.concepts()) for t in tops)


def test_labels():
    g = o.ontology()
    seen = collections.Counter()
    for c in o.concepts():
        pref = list(g.objects(c, SKOS.prefLabel))
        alt = list(g.objects(c, SKOS.altLabel))
        assert len(pref) == 1, c
        assert 1 <= len(alt) <= 3, c
        seen.update(str(x).lower() for x in pref + alt)
    assert [l for l, n in seen.items() if n > 1] == []


def test_value_sets():
    g = o.ontology()
    def members(scheme):
        return {str(g.value(x, SKOS.prefLabel)) for x in g.subjects(SKOS.inScheme, scheme)}
    assert members(o.PR.holders) == {"self", "partner", "child", "parent", "friend", "colleague"}
    assert members(o.PR.aspects) == {"general", "price", "quality", "timing", "place"}
    assert members(o.PR.intents) == {"standing", "past", "plan"}
    assert members(o.PR.contexts) == {"any", "home", "work", "travel", "social"}
    assert members(o.PR.polarities) == {"likes", "dislikes", "neutral"}
    for c in g.subjects(SKOS.inScheme, o.PR.contexts):
        assert o.ancestors(c)[-1] == o.CTX.any


def test_domains_are_personamem_topics():
    g = o.ontology()
    topics = collections.Counter(str(t) for t in g.objects(None, o.PR.personaMemTopic))
    assert len(topics) == 13 and set(topics.values()) == {1}
    if not DATA.exists():
        pytest.skip("data/personamem not downloaded")
    with DATA.open(newline="") as f:
        assert {r["topic"] for r in csv.DictReader(f)} == set(topics)
