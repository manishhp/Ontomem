"""S4-lookup (ablation): exact match of the normalised phrase to a concept's prefLabel or altLabel; else S3's key."""
from __future__ import annotations

from functools import lru_cache

from prefrev.bench.lexicon import labels

from ..fields import norm_phrase
from .base import ingest_keyed, s3_key


@lru_cache(maxsize=1)
def label_index() -> dict[str, str]:
    """normalised label -> concept id (labels are unique across concepts: tests/test_ontology.py)."""
    out: dict[str, str] = {}
    for cid, (pref, alts) in sorted(labels().items()):
        for lab in (pref, *sorted(alts)):
            n = norm_phrase(lab)
            if n in out and out[n] != cid:
                raise ValueError(f"label {lab!r} normalises onto two concepts: {out[n]}, {cid}")
            out[n] = cid
    return out


def onto_key(f, concept: str) -> tuple:
    return ("onto", f.holder, concept, f.aspect, f.intent, f.context)


def run(user, ctx):
    idx = label_index()

    def key(t):
        f = ctx.fields[t["sid"]]
        if not f.usable:
            return None, {"status": "no_key" if f.status in ("ok", "gold") else f.status, "fields": f.as_dict()}
        c = idx.get(norm_phrase(f.phrase))
        if c is not None:
            return onto_key(f, c), {"status": "lookup", "concept": c, "fields": f.as_dict()}
        return s3_key(f), {"status": "fallback", "concept": None, "fields": f.as_dict()}
    return ingest_keyed(user, key)
