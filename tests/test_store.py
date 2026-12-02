from datetime import datetime

import pytest
from rdflib.namespace import RDF

from prefrev import ontology as o
from prefrev.store import INHERIT_DECAY, MIXED, InvalidPreference, Key, Pref, Store

D = lambda *a: datetime(2024, *a)  # noqa: E731


def like(concept, when, *, polarity=o.POL.likes, strength=0.8, **key):
    return Pref(Key(key.pop("holder", o.HLD.self), concept, **key), polarity, strength, when)


@pytest.fixture
def s():
    return Store()


def test_add_then_supersede_keeps_history(s):
    a = s.add(like(o.PRC.sushi, D(1, 1)), "I love sushi.", "t1")
    b = s.add(like(o.PRC.sushi, D(3, 1), polarity=o.POL.dislikes), "I've gone off sushi.", "t2")
    recs = {r.iri: r for r in s.records()}
    assert set(recs) == {a, b}  # nothing deleted
    assert recs[a].valid_to == D(3, 1) and recs[a].superseded_by == b
    assert recs[b].valid_to is None and recs[b].polarity == o.POL.dislikes  # reversal, same key
    assert [r.iri for r in s.active()] == [b]
    assert [r.iri for r in s.history(Key(o.HLD.self, o.PRC.sushi))] == [a, b]


def test_as_of(s):
    a = s.add(like(o.PRC.sushi, D(1, 1)), "I love sushi.", "t1")
    b = s.add(like(o.PRC.sushi, D(3, 1), polarity=o.POL.dislikes), "Not sushi any more.", "t2")
    assert [r.iri for r in s.as_of(D(2, 1))] == [a]
    assert [r.iri for r in s.as_of(D(3, 1))] == [b]
    assert s.as_of(D(1, 1).replace(year=2023)) == []


def test_different_intent_does_not_supersede(s):
    """D-intent: "I want to eat more sushi this year" must not retire "I love sushi"."""
    s.add(like(o.PRC.sushi, D(1, 1)), "I love sushi.", "t1")
    s.add(like(o.PRC.sushi, D(2, 1), intent=o.INT.past), "I tried the new sushi bar and loved it.", "t2")
    s.add(like(o.PRC.sushi, D(3, 1), intent=o.INT.plan), "I want to eat more sushi this year.", "t3")
    assert len(s.active()) == 3


def test_different_holder_context_aspect_do_not_supersede(s):
    s.add(like(o.PRC.sushi, D(1, 1)), "I love sushi.", "t1")
    s.add(like(o.PRC.sushi, D(2, 1), holder=o.HLD.partner, polarity=o.POL.dislikes), "My partner hates sushi.", "t2")
    s.add(like(o.PRC.sushi, D(3, 1), context=o.CTX.work, polarity=o.POL.dislikes), "Not sushi at work.", "t3")
    s.add(like(o.PRC.sushi, D(4, 1), aspect=o.ASP.price, polarity=o.POL.dislikes), "Sushi costs too much.", "t4")
    assert len(s.active()) == 4


def test_invalid_rejected_and_store_unchanged(s):
    s.add(like(o.PRC.sushi, D(1, 1)), "I love sushi.", "t1")
    before = set(s.g)
    with pytest.raises(InvalidPreference):
        s.add(like(o.PRC.sushi, D(2, 1), strength=1.5), "I really really love sushi.", "t2")
    with pytest.raises(InvalidPreference):
        s.add(like(o.PRC.no_such_thing, D(2, 1)), "?", "t3")
    with pytest.raises(InvalidPreference):  # earlier than the preference it would close
        s.add(like(o.PRC.sushi, D(1, 1).replace(year=2023)), "Back then.", "t4")
    assert set(s.g) == before


def test_one_sentence_two_preferences_share_source(s):
    s.add(like(o.PRC.sushi, D(1, 1)), "I love sushi but not ramen.", "t1")
    s.add(like(o.PRC.ramen, D(1, 1), polarity=o.POL.dislikes), "I love sushi but not ramen.", "t1")
    assert len(set(s.g.subjects(RDF.type, o.PR.SourceSentence))) == 1
    with pytest.raises(InvalidPreference):
        s.add(like(o.PRC.pizza, D(1, 1)), "different text", "t1")


def test_stance_inherits_category_dislike_with_lower_confidence(s):
    s.add(like(o.PRC.japanese_cuisine, D(1, 1), polarity=o.POL.dislikes, strength=0.8),
          "I don't like Japanese food.", "t1")
    st = s.stance(o.HLD.self, o.PRC.ramen)
    assert st.polarity == o.POL.dislikes and st.inferred and st.levels_up == 1
    assert st.confidence == pytest.approx(0.8 * INHERIT_DECAY) and st.confidence < 0.8
    st2 = s.stance(o.HLD.self, o.PRC.food)
    assert st2 is None  # a broader concept inherits nothing from a narrower one


def test_explicit_statement_overrides_inherited(s):
    s.add(like(o.PRC.japanese_cuisine, D(1, 1), polarity=o.POL.dislikes), "I don't like Japanese food.", "t1")
    s.add(like(o.PRC.sushi, D(1, 1).replace(year=2023)), "Sushi is the exception.", "t0")
    st = s.stance(o.HLD.self, o.PRC.sushi)
    assert st.polarity == o.POL.likes and not st.inferred and st.confidence == pytest.approx(0.8)
    assert s.stance(o.HLD.self, o.PRC.ramen).polarity == o.POL.dislikes


def test_most_specific_context_and_aspect_win(s):
    s.add(like(o.PRC.coffee, D(1, 1)), "I love coffee.", "t1")
    s.add(like(o.PRC.coffee, D(1, 1), context=o.CTX.work, polarity=o.POL.dislikes), "Office coffee is awful.", "t2")
    s.add(like(o.PRC.coffee, D(1, 1), aspect=o.ASP.price, polarity=o.POL.dislikes), "Coffee is overpriced.", "t3")
    assert s.stance(o.HLD.self, o.PRC.coffee).polarity == o.POL.likes
    assert s.stance(o.HLD.self, o.PRC.coffee, context=o.CTX.work).polarity == o.POL.dislikes
    assert s.stance(o.HLD.self, o.PRC.coffee, context=o.CTX.home).polarity == o.POL.likes
    assert s.stance(o.HLD.self, o.PRC.coffee, aspect=o.ASP.price).polarity == o.POL.dislikes
    # concept distance comes first: an explicit any-context statement beats an inherited work one
    s.add(like(o.PRC.drinks, D(1, 1), context=o.CTX.work, polarity=o.POL.dislikes), "No drinks at work.", "t4")
    assert s.stance(o.HLD.self, o.PRC.coffee, context=o.CTX.home).polarity == o.POL.likes


def test_stance_respects_holder_intent_and_time(s):
    s.add(like(o.PRC.sushi, D(1, 1)), "I love sushi.", "t1")
    s.add(like(o.PRC.sushi, D(5, 1), polarity=o.POL.dislikes), "I'm off sushi now.", "t2")
    assert s.stance(o.HLD.partner, o.PRC.sushi) is None
    assert s.stance(o.HLD.self, o.PRC.sushi, intent=o.INT.plan) is None
    assert s.stance(o.HLD.self, o.PRC.sushi).polarity == o.POL.dislikes
    assert s.stance(o.HLD.self, o.PRC.sushi, at=D(2, 1)).polarity == o.POL.likes


def test_exceptions(s):
    s.add(like(o.PRC.japanese_cuisine, D(1, 1), polarity=o.POL.dislikes), "I don't like Japanese food.", "t1")
    s.add(like(o.PRC.sushi, D(1, 2)), "Except sushi.", "t2")
    s.add(like(o.PRC.ramen, D(1, 3), polarity=o.POL.dislikes), "Ramen least of all.", "t3")
    s.add(like(o.PRC.pizza, D(1, 4), holder=o.HLD.partner), "My partner likes pizza.", "t4")
    pairs = [(n.key.concept, b.key.concept) for n, b in s.exceptions()]
    assert pairs == [(o.PRC.sushi, o.PRC.japanese_cuisine)]


def test_mixed_when_opposite_polarities_tie(s):
    """dislikes seafood + likes japanese cuisine: sushi sits under both, one level up from each."""
    a = s.add(like(o.PRC.seafood, D(1, 1), polarity=o.POL.dislikes), "I don't like seafood.", "t1")
    b = s.add(like(o.PRC.japanese_cuisine, D(2, 1)), "I love Japanese food.", "t2")
    st = s.stance(o.HLD.self, o.PRC.sushi)
    assert st.polarity == MIXED and st.confidence is None and st.inferred and st.levels_up == 1
    assert [r.iri for r in st.sources] == [a, b]
    om = s.stance(o.HLD.self, o.PRC.omakase)
    assert om.polarity == MIXED and om.levels_up == 2
    pr = s.stance(o.HLD.self, o.PRC.prawns)
    assert pr.polarity == o.POL.dislikes and pr.inferred and [r.iri for r in pr.sources] == [a]
    assert s.stance(o.HLD.self, o.PRC.ramen).polarity == o.POL.likes
    # an explicit statement on sushi ends the mix
    s.add(like(o.PRC.sushi, D(3, 1)), "Sushi is fine, though.", "t3")
    st2 = s.stance(o.HLD.self, o.PRC.sushi)
    assert st2.polarity == o.POL.likes and not st2.inferred
    assert s.stance(o.HLD.self, o.PRC.omakase).polarity == o.POL.likes  # one level up from sushi now wins


def test_same_polarity_tie_is_not_mixed(s):
    s.add(like(o.PRC.seafood, D(1, 1), polarity=o.POL.dislikes), "No seafood.", "t1")
    b = s.add(like(o.PRC.japanese_cuisine, D(2, 1), polarity=o.POL.dislikes), "No Japanese food.", "t2")
    st = s.stance(o.HLD.self, o.PRC.sushi)
    assert st.polarity == o.POL.dislikes and [r.iri for r in st.sources] == [b]  # latest of the tie


def test_mixed_is_never_stored(s):
    with pytest.raises(InvalidPreference):
        s.add(like(o.PRC.sushi, D(1, 1), polarity=MIXED), "?", "t1")


def test_inherit_decay_is_a_parameter():
    s = Store(inherit_decay=1.0)
    s.add(like(o.PRC.japanese_cuisine, D(1, 1), polarity=o.POL.dislikes, strength=0.6), "No Japanese food.", "t1")
    assert s.stance(o.HLD.self, o.PRC.ramen).confidence == pytest.approx(0.6)


def test_bulk_mode_validates_once():
    s = Store(validate=False)
    s.add(like(o.PRC.sushi, D(1, 1)), "I love sushi.", "t1")
    s.check()
    s.add(like(o.PRC.ramen, D(1, 1), strength=1.5), "I love ramen more than anything.", "t2")  # not checked yet
    with pytest.raises(InvalidPreference):
        s.check()
