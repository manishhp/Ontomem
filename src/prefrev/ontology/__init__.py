"""PrefRev ontology v0: SKOS concepts, the preference schema and its SHACL shapes.

The .ttl files in this folder are the source of truth; this module only loads them and
answers hierarchy questions (ancestors, depth) in plain Python.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from rdflib import Graph, Namespace, URIRef
from rdflib.namespace import SKOS

HERE = Path(__file__).resolve().parent
CONCEPTS_TTL = HERE / "concepts.ttl"
PREFS_TTL = HERE / "prefs.ttl"
SHAPES_TTL = HERE / "shapes.ttl"

PR = Namespace("http://example.org/prefrev/")
PRC = Namespace("http://example.org/prefrev/concept/")
HLD = Namespace("http://example.org/prefrev/holder/")
ASP = Namespace("http://example.org/prefrev/aspect/")
INT = Namespace("http://example.org/prefrev/intent/")
CTX = Namespace("http://example.org/prefrev/context/")
POL = Namespace("http://example.org/prefrev/polarity/")
PROV = Namespace("http://www.w3.org/ns/prov#")
SCHEME = PRC.scheme

PREFIXES = {"skos": SKOS, "prov": PROV, "pr": PR, "prc": PRC, "hld": HLD, "asp": ASP, "int": INT, "ctx": CTX,
            "pol": POL}


def bind(g: Graph) -> Graph:
    for p, ns in PREFIXES.items():
        g.bind(p, ns, override=True)
    return g


@lru_cache(maxsize=1)
def _ontology() -> Graph:
    g = bind(Graph())
    g.parse(CONCEPTS_TTL)
    g.parse(PREFS_TTL)
    return g


def ontology() -> Graph:
    """A fresh copy of concepts + schema + value sets."""
    g = bind(Graph())
    for t in _ontology():
        g.add(t)
    return g


@lru_cache(maxsize=1)
def shapes() -> Graph:
    return Graph().parse(SHAPES_TTL)


@lru_cache(maxsize=None)
def ancestors(node: URIRef) -> tuple[URIRef, ...]:
    """node itself, then its broader chain upwards (concepts and contexts both use skos:broader)."""
    g, out = _ontology(), [node]
    while True:
        up = list(g.objects(out[-1], SKOS.broader))
        if not up:
            return tuple(out)
        if len(up) > 1:
            raise ValueError(f"{out[-1]} has {len(up)} broader concepts; v0 is a tree")
        out.append(up[0])


def concepts() -> list[URIRef]:
    return sorted(_ontology().subjects(SKOS.inScheme, SCHEME))


def label(node: URIRef) -> str:
    return str(_ontology().value(node, SKOS.prefLabel))


def validate(data: Graph) -> tuple[bool, str]:
    """SHACL check of a graph that already holds the ontology (as the store's graph does)."""
    from pyshacl import validate as _validate
    conforms, _, text = _validate(data, shacl_graph=shapes(), inference="none", allow_warnings=False)
    return bool(conforms), text
