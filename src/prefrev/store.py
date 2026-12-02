"""The preference store shared by all systems: add, supersede by slot key, never delete.

The store is one rdflib Graph that also holds the ontology, so SPARQL (competency questions)
and SHACL (every add) see the same data. Key assignment is not done here; callers pass a Key.

Read-time stance (fixed Python, no model): among active preferences of the same holder and
intent that apply to the query (same concept or an ancestor, same context or a broader one, same
aspect or "general"), the most specific wins: fewest concept levels up (shortest path in the
polyhierarchy), then nearest context, then a specific aspect over "general". If the most specific
preferences include both likes and dislikes (e.g. dislikes seafood, likes japanese cuisine, asked
about sushi), the stance is MIXED and carries all of them; otherwise the latest of them wins.
A preference inherited from an ancestor concept gives an inferred stance ("probably likes/
dislikes") whose confidence is strength * inherit_decay per level, so any explicit statement on
the concept itself overrides it.

SHACL runs on every add by default. Bulk runs may pass validate=False and call check() once per
user instead, provided every stored preference is validated before metrics are computed.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import RDF

from prefrev import ontology as o

INHERIT_DECAY = 0.5  # default; a Store parameter for the -defaults ablation (notebook.md)
MIXED = o.POL.mixed  # read-time only: never stored (not in the shapes' polarity list)
OPPOSITE = {o.POL.likes: o.POL.dislikes, o.POL.dislikes: o.POL.likes}
_KEY_PROPS = ("holder", "concept", "aspect", "intent", "context")


class InvalidPreference(ValueError):
    """SHACL rejected the store state the add would produce; the store is unchanged."""


@dataclass(frozen=True)
class Key:
    holder: URIRef
    concept: URIRef
    aspect: URIRef = o.ASP.general
    intent: URIRef = o.INT.standing
    context: URIRef = o.CTX.any


@dataclass(frozen=True)
class Pref:
    key: Key
    polarity: URIRef
    strength: float
    valid_from: datetime


@dataclass(frozen=True)
class Record:
    iri: URIRef
    key: Key
    polarity: URIRef
    strength: float
    valid_from: datetime
    valid_to: datetime | None
    superseded_by: URIRef | None
    source: URIRef
    source_text: str

    def valid_at(self, t: datetime) -> bool:
        return self.valid_from <= t and (self.valid_to is None or t < self.valid_to)


@dataclass(frozen=True)
class Stance:
    polarity: URIRef               # likes, dislikes, neutral, or MIXED
    confidence: float | None       # None when MIXED
    inferred: bool                 # True if the deciding preferences sit on an ancestor concept
    levels_up: int
    sources: tuple[Record, ...]    # the winner, or every tied like and dislike when MIXED


class Store:
    def __init__(self, validate: bool = True, inherit_decay: float = INHERIT_DECAY):
        self.g: Graph = o.ontology()
        self.validate = validate
        self.inherit_decay = inherit_decay
        self._n = 0

    # ------------------------------------------------------------------ writing
    def add(self, pref: Pref, source_text: str, source_id: str) -> URIRef:
        """Store pref; an active preference with the same key gets validTo = pref.valid_from and
        supersededBy = the new one. Raises InvalidPreference (store unchanged) if SHACL rejects it."""
        if self.validate:
            g = o.bind(Graph())
            for t in self.g:
                g.add(t)
        else:
            g = self.g
        iri = o.PR[f"pref/{self._n + 1}"]
        src = self._source(g, source_id, source_text)
        g.add((iri, RDF.type, o.PR.Preference))
        for name in _KEY_PROPS:
            g.add((iri, o.PR[name], getattr(pref.key, name)))
        g.add((iri, o.PR.polarity, pref.polarity))
        g.add((iri, o.PR.strength, Literal(Decimal(str(pref.strength)))))
        g.add((iri, o.PR.validFrom, Literal(pref.valid_from)))
        g.add((iri, o.PROV.wasDerivedFrom, src))
        for old in self._active_with_key(g, pref.key, exclude=iri):
            g.add((old, o.PR.validTo, Literal(pref.valid_from)))
            g.add((old, o.PR.supersededBy, iri))
        if self.validate:
            ok, report = o.validate(g)
            if not ok:
                raise InvalidPreference(report)
        self.g, self._n = g, self._n + 1
        return iri

    def check(self) -> None:
        """SHACL over the whole store; raises InvalidPreference. For bulk runs with validate=False."""
        ok, report = o.validate(self.g)
        if not ok:
            raise InvalidPreference(report)

    @staticmethod
    def _source(g: Graph, source_id: str, text: str) -> URIRef:
        src = o.PR[f"source/{source_id}"]
        old = g.value(src, o.PR.text)
        if old is not None and str(old) != text:
            raise InvalidPreference(f"source {source_id!r} already stored with different text")
        g.add((src, RDF.type, o.PR.SourceSentence))
        g.add((src, o.PR.text, Literal(text)))
        g.add((src, o.PR.sourceId, Literal(source_id)))
        return src

    @staticmethod
    def _active_with_key(g: Graph, key: Key, exclude: URIRef) -> list[URIRef]:
        cands = set(g.subjects(o.PR.concept, key.concept))
        out = []
        for p in cands:
            if p == exclude or (p, o.PR.validTo, None) in g:
                continue
            if all(g.value(p, o.PR[n]) == getattr(key, n) for n in _KEY_PROPS):
                out.append(p)
        return out

    # ------------------------------------------------------------------ reading
    def records(self) -> list[Record]:
        out = []
        for p in self.g.subjects(RDF.type, o.PR.Preference):
            g = self.g
            vt, sb, src = g.value(p, o.PR.validTo), g.value(p, o.PR.supersededBy), g.value(p, o.PROV.wasDerivedFrom)
            out.append(Record(p, Key(*(g.value(p, o.PR[n]) for n in _KEY_PROPS)), g.value(p, o.PR.polarity),
                              float(g.value(p, o.PR.strength).toPython()), g.value(p, o.PR.validFrom).toPython(),
                              vt.toPython() if vt is not None else None, sb, src, str(g.value(src, o.PR.text))))
        return sorted(out, key=lambda r: (r.valid_from, int(str(r.iri).rsplit("/", 1)[1])))

    def active(self) -> list[Record]:
        return [r for r in self.records() if r.valid_to is None]

    def as_of(self, t: datetime) -> list[Record]:
        return [r for r in self.records() if r.valid_at(t)]

    def history(self, key: Key) -> list[Record]:
        return [r for r in self.records() if r.key == key]

    def stance(self, holder: URIRef, concept: URIRef, aspect: URIRef = o.ASP.general,
               intent: URIRef = o.INT.standing, context: URIRef = o.CTX.any, at: datetime | None = None
               ) -> Stance | None:
        up_c, up_x = o.up(concept), o.up(context)
        ranked = []
        for r in (self.as_of(at) if at else self.active()):
            k = r.key
            if k.holder != holder or k.intent != intent or k.concept not in up_c or k.context not in up_x:
                continue
            if k.aspect not in (aspect, o.ASP.general):
                continue
            ranked.append(((up_c[k.concept], up_x[k.context], k.aspect != aspect), r))
        if not ranked:
            return None
        best = min(spec for spec, _ in ranked)
        tied = [r for spec, r in ranked if spec == best]
        levels = best[0]
        opposed = [r for r in tied if r.polarity in OPPOSITE]
        if {r.polarity for r in opposed} == set(OPPOSITE):
            return Stance(MIXED, None, levels > 0, levels, tuple(sorted(opposed, key=lambda r: r.valid_from)))
        r = max(tied, key=lambda r: r.valid_from)
        return Stance(r.polarity, r.strength * self.inherit_decay ** levels, levels > 0, levels, (r,))

    def exceptions(self) -> list[tuple[Record, Record]]:
        """(narrower, broader) pairs of active preferences with opposite polarity, same holder and
        intent, where the broader one applies wherever the narrower one does."""
        act = self.active()
        out = []
        for n in act:
            for b in act:
                if (b is not n and b.key.holder == n.key.holder and b.key.intent == n.key.intent
                        and b.key.concept != n.key.concept and b.key.concept in o.up(n.key.concept)
                        and b.key.context in o.up(n.key.context)
                        and b.key.aspect in (n.key.aspect, o.ASP.general)
                        and OPPOSITE.get(b.polarity) == n.polarity):
                    out.append((n, b))
        return out
