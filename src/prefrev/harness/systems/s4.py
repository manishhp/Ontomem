"""S4 (ours): ontology keys. The model picks the concept from a 10-concept shortlist, or NONE (→ S3's key).

Shortlist (docs/prompts/f5_s4_choose.md): nomic-embed-text cosine between the phrase and every concept label
(a concept scores its best label), interleaved with BM25 hits over each concept's labels, embedding first,
10 unique concepts out of every concept in the scheme. Embeddings go through the recorder.

Phases, so Ollama swaps models as little as possible: prepare() embeds labels and phrases for every user
(embedding model), then run() asks the chooser per turn (chat model).
"""
from __future__ import annotations

import json
from functools import lru_cache

import numpy as np
from rank_bm25 import BM25Okapi
from rdflib.namespace import SKOS

from prefrev import ontology as o
from prefrev.ask import Answer, Failure, ask
from prefrev.bench.lexicon import labels
from prefrev.gate1 import tokens
from prefrev.llm import TransportError
from prefrev.prompts import render

from ..context import Ctx
from .base import ingest_keyed, s3_key
from .s4_lookup import onto_key

SHORTLIST = 10
NONE = "NONE"
Q_PREFIX, D_PREFIX = "search_query: ", "search_document: "


@lru_cache(maxsize=1)
def concepts() -> list[dict]:
    g, labs = o._ontology(), labels()
    out = []
    for cid in sorted(labs):
        pref, alts = labs[cid]
        broader = sorted(o.label(b).lower() for b in g.objects(o.PRC[cid], SKOS.broader))
        out.append({"id": cid, "pref": pref, "alts": sorted(alts), "broader": broader})
    return out


@lru_cache(maxsize=1)
def _bm25() -> BM25Okapi:
    return BM25Okapi([tokens(" ".join([c["pref"], *c["alts"]])) for c in concepts()])


def concept_line(c: dict) -> str:
    s = f"- {c['id']}: {c['pref']}"
    if c["alts"]:
        s += f" (also: {', '.join(c['alts'])})"
    if c["broader"]:
        s += f" [under: {', '.join(c['broader'])}]"
    return s


def embed(ctx: Ctx, text: str, item: str) -> list[float] | None:
    """One embedding; a transport error is retried once, then counted as a failure (run incomplete)."""
    st = ctx.stat("s4_embed")
    st.asked += 1
    reasons = []
    for tri in (1, 2):
        if tri == 2:
            st.retried += 1
        try:
            v = ctx.embed.embed(text)
            st.answered += 1
            return v
        except TransportError as e:
            st.transport_errors += 1
            reasons.append(f"transport: {e}")
    st.failures.append({"item": item, "reasons": reasons, "raw": None})
    return None


def label_vectors(ctx: Ctx) -> dict[str, list[np.ndarray]]:
    if "_labels" not in ctx.s4_prep:
        vecs: dict[str, list[np.ndarray]] = {}
        for c in concepts():
            for lab in (c["pref"], *c["alts"]):
                v = embed(ctx, D_PREFIX + lab, f"label:{lab}")
                if v is not None:
                    vecs.setdefault(c["id"], []).append(_unit(v))
        ctx.s4_prep["_labels"] = vecs
    return ctx.s4_prep["_labels"]


def _unit(v) -> np.ndarray:
    a = np.asarray(v, dtype=float)
    n = np.linalg.norm(a)
    return a / n if n else a


def shortlist(phrase_vec, phrase: str, lvecs: dict[str, list[np.ndarray]], n: int = SHORTLIST) -> dict:
    cs = concepts()
    q = _unit(phrase_vec)
    emb = [(max(float(q @ v) for v in lvecs[c["id"]]), c["id"]) for c in cs if c["id"] in lvecs]
    emb_rank = [cid for _, cid in sorted(emb, key=lambda x: (-x[0], x[1]))]
    scores = _bm25().get_scores(tokens(phrase))
    bm_rank = [cs[i]["id"] for i in sorted(range(len(cs)), key=lambda i: (-scores[i], cs[i]["id"])) if scores[i] > 0]
    out: list[str] = []
    for i in range(max(len(emb_rank), len(bm_rank))):
        for rank in (emb_rank, bm_rank):
            if i < len(rank) and rank[i] not in out and len(out) < n:
                out.append(rank[i])
    return {"shortlist": out, "emb_top": emb_rank[:n], "bm25_top": bm_rank[:n]}


def prepare(users, ctx: Ctx) -> None:
    """Embedding phase: label vectors once, then one phrase vector per usable turn."""
    lvecs = label_vectors(ctx)
    for u in users:
        for t in u.turns:
            f = ctx.fields[t["sid"]]
            if not f.usable or t["sid"] in ctx.s4_prep:
                continue
            v = embed(ctx, Q_PREFIX + f.phrase, f"phrase:{t['sid']}")
            ctx.s4_prep[t["sid"]] = shortlist(v, f.phrase, lvecs) if v is not None else {"failure": True}


def choose_messages(text: str, phrase: str, ids: list[str]) -> tuple[list[dict], dict]:
    by_id = {c["id"]: c for c in concepts()}
    lines = "\n".join(concept_line(by_id[i]) for i in ids)
    schema = {"type": "object", "properties": {"concept": {"enum": [*ids, NONE]}}, "required": ["concept"]}
    return [{"role": "user", "content": render("f5_s4_choose", TURN=text, PHRASE=phrase, CONCEPTS=lines)}], schema


def parse_choice(ids: list[str]):
    def validate(raw: str) -> str:
        try:
            v = json.loads(raw)
        except json.JSONDecodeError as e:
            raise ValueError(f"not JSON: {e.msg}") from e
        c = v.get("concept") if isinstance(v, dict) else None
        if c not in (*ids, NONE):
            raise ValueError(f"concept {c!r} not in the shortlist")
        return c
    return validate


def run(user, ctx: Ctx):
    def key(t):
        f = ctx.fields[t["sid"]]
        rec = {"fields": f.as_dict()}
        if not f.usable:
            return None, {"status": "no_key" if f.status in ("ok", "gold") else f.status, **rec}
        prep = ctx.s4_prep.get(t["sid"], {"failure": True})
        if prep.get("failure"):
            return None, {"status": "failure", "reason": "embedding failed", **rec}
        ids = prep["shortlist"]
        rec.update(shortlist=ids)
        msgs, schema = choose_messages(t["text"], f.phrase, ids)
        r = ask(ctx.chat["s4_choose"], msgs, stats=ctx.stat("s4_choose"), schema=schema, validate=parse_choice(ids),
                retry_invalid=False, item_id=f"s4:{t['sid']}")
        if isinstance(r, Failure):
            return None, {"status": "failure", "reason": r.reason, "raw": r.raw, **rec}
        if not isinstance(r, Answer):
            return None, {"status": "invalid", "reason": r.reason, "raw": r.raw, **rec}
        if r.value == NONE:
            return s3_key(f), {"status": "none_fallback", "concept": None, "raw": r.raw, **rec}
        return onto_key(f, r.value), {"status": "concept", "concept": r.value, "raw": r.raw, **rec}
    return ingest_keyed(user, key)
