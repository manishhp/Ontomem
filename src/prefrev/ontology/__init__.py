"""PrefRev ontology v0: SKOS concepts, the preference schema and its SHACL shapes.

The .ttl files in this folder are the source of truth; this module only loads them and
answers hierarchy questions in plain Python. The hierarchy is a polyhierarchy (a concept may have
several skos:broader); it must be acyclic, which is checked on load. Distances up the hierarchy
are shortest paths.
"""
from __future__ import annotations

from collections import deque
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
    cycle = find_cycle(g)
    if cycle:
        raise ValueError(f"skos:broader cycle: {' -> '.join(map(str, cycle))}")
    return g


def find_cycle(g: Graph) -> list[URIRef] | None:
    """A skos:broader cycle as a node path (first node repeated at the end), or None."""
    WHITE, GREY, BLACK = 0, 1, 2
    colour: dict = {}
    for start in set(g.subjects(SKOS.broader, None)):
        if colour.get(start, WHITE) != WHITE:
            continue
        path, stack = [], [(start, iter(g.objects(start, SKOS.broader)))]
        colour[start] = GREY
        path.append(start)
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                colour[node] = BLACK
                stack.pop()
                path.pop()
            elif colour.get(nxt, WHITE) == GREY:
                return path[path.index(nxt):] + [nxt]
            elif colour.get(nxt, WHITE) == WHITE:
                colour[nxt] = GREY
                path.append(nxt)
                stack.append((nxt, iter(g.objects(nxt, SKOS.broader))))
    return None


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
def _up(node: URIRef) -> tuple[tuple[URIRef, int], ...]:
    g, dist, queue = _ontology(), {node: 0}, deque([node])
    while queue:
        n = queue.popleft()
        for b in g.objects(n, SKOS.broader):
            if b not in dist:
                dist[b] = dist[n] + 1
                queue.append(b)
    return tuple(dist.items())


def up(node: URIRef) -> dict[URIRef, int]:
    """node (at 0) and every ancestor, each with its shortest number of skos:broader steps.
    Concepts and contexts both use skos:broader."""
    return dict(_up(node))


@lru_cache(maxsize=None)
def depth(node: URIRef) -> int:
    """Levels on the longest path to a top concept (a top concept has depth 1)."""
    return 1 + max((depth(b) for b in _ontology().objects(node, SKOS.broader)), default=0)


def tops(node: URIRef) -> set[URIRef]:
    """The top concepts (no broader) above node."""
    g = _ontology()
    return {a for a in up(node) if (a, SKOS.broader, None) not in g}


def concepts() -> list[URIRef]:
    return sorted(_ontology().subjects(SKOS.inScheme, SCHEME))


def label(node: URIRef) -> str:
    return str(_ontology().value(node, SKOS.prefLabel))


def validate(data: Graph) -> tuple[bool, str]:
    """SHACL check of a graph that already holds the ontology (as the store's graph does)."""
    from pyshacl import validate as _validate
    conforms, _, text = _validate(data, shacl_graph=shapes(), inference="none", allow_warnings=False)
    return bool(conforms), text
