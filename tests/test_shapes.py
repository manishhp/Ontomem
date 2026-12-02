from rdflib import BNode, Literal, URIRef
from rdflib.namespace import RDF, XSD

from prefrev import ontology as o


def pref(g, name, *, holder=o.HLD.self, concept=o.PRC.sushi, aspect=o.ASP.general, intent=o.INT.standing,
         context=o.CTX.any, polarity=o.POL.likes, strength="0.8", valid_from="2024-01-01T00:00:00",
         valid_to=None, superseded_by=None, omit=()):
    p = URIRef(f"http://example.org/test/{name}")
    src = BNode()
    g.add((src, RDF.type, o.PR.SourceSentence))
    g.add((src, o.PR.text, Literal(f"sentence for {name}")))
    vals = {o.PR.holder: holder, o.PR.concept: concept, o.PR.aspect: aspect, o.PR.intent: intent,
            o.PR.context: context, o.PR.polarity: polarity,
            o.PR.strength: Literal(strength, datatype=XSD.decimal),
            o.PR.validFrom: Literal(valid_from, datatype=XSD.dateTime), o.PROV.wasDerivedFrom: src}
    if valid_to:
        vals[o.PR.validTo] = Literal(valid_to, datatype=XSD.dateTime)
    if superseded_by:
        vals[o.PR.supersededBy] = URIRef(f"http://example.org/test/{superseded_by}")
    g.add((p, RDF.type, o.PR.Preference))
    for k, v in vals.items():
        if k not in omit:
            g.add((p, k, v))
    return p


def check(*specs):
    g = o.ontology()
    for name, kw in specs:
        pref(g, name, **kw)
    return o.validate(g)


def test_good_preference_conforms():
    ok, text = check(("a", {}))
    assert ok, text


def test_good_supersession_conforms():
    ok, text = check(("old", {"valid_to": "2024-06-01T00:00:00", "superseded_by": "new"}),
                     ("new", {"polarity": o.POL.dislikes, "valid_from": "2024-06-01T00:00:00"}))
    assert ok, text


def test_same_concept_different_intent_both_active():
    ok, text = check(("love", {}), ("want", {"intent": o.INT.plan}))
    assert ok, text


def bad(*specs, expect):
    ok, text = check(*specs)
    assert not ok
    assert expect in text, text


def test_unknown_concept():
    bad(("a", {"concept": o.PRC.no_such_thing}), expect="concept")


def test_strength_out_of_range():
    bad(("a", {"strength": "1.5"}), expect="MaxInclusive")


def test_missing_valid_from():
    bad(("a", {"omit": (o.PR.validFrom,)}), expect="validFrom")


def test_bad_holder():
    bad(("a", {"holder": o.HLD.neighbour}), expect="holder")


def test_valid_to_before_valid_from():
    bad(("old", {"valid_to": "2023-01-01T00:00:00", "superseded_by": "new"}), ("new", {}),
        expect="LessThanOrEquals")


def test_two_active_on_one_key():
    bad(("a", {}), ("b", {"polarity": o.POL.dislikes}), expect="same slot key")


def test_retired_without_successor():
    bad(("a", {"valid_to": "2024-06-01T00:00:00"}), expect="needs both")


def test_successor_with_different_key():
    bad(("old", {"valid_to": "2024-06-01T00:00:00", "superseded_by": "new"}),
        ("new", {"concept": o.PRC.ramen, "valid_from": "2024-06-01T00:00:00"}), expect="different slot key")
