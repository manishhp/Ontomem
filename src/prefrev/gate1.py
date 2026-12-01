"""Gate 1: S2 (model-written keys) on LongMemEval knowledge-update questions.

Reproduces the setup of base-paper Table 4 (p. 7; App. E, p. 14). See
docs/PAPER-CARD-PFM.md §5 for the pass marks and notebook.md for logged
deviations.

Pieces:
  normalise / contains      App. B (p. 12) normalisation, token-boundary containment
  label_spans               one model call per answer turn; qualifying rule
  assign_keys               S2 stateless or store-keys, one call per ingested user turn
  build_facts               sentences of each turn; the key goes on the sentence holding the value
  active_facts / block      keyed supersession, BM25 over active facts, k = 6, B = 1,200
  metrics                   both keyed, merged | both, merge recall, cross-question, stale, clean
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from typing import Iterable, Sequence

from rank_bm25 import BM25Okapi

from .ask import Answer, Failure, Invalid, RunStats, ask
from .lme import KU, Turn, answer_turns
from .prompts import render
from .recorder import Recorder

K = 6
BUDGET = 1200           # characters, public corpora (§6, p. 5)
MAX_SPAN_TOKENS = 10    # App. E, p. 14
N_STORE_KEYS = 10       # App. E, p. 14
SPAN_NUM_PREDICT = 32   # App. F, p. 15
KEY_NUM_PREDICT = 32    # App. F, p. 15: "at most 32 tokens for an open-domain key" (§7.4); 48 is the
                        # controlled-benchmark key cap and does not apply here
INVALID_FLAG = 0.05

# Paper Table 4 (p. 7), copied from docs/PAPER-CARD-PFM.md §3.
PAPER_TABLE4 = [
    {"row": "paper: stateless, qwen2:7b", "both_keyed": 0.438, "merged_given_both": 0.000, "merge_recall": 0.000,
     "cross_question": 0.042, "stale": 0.688, "clean": 0.219},
    {"row": "paper: + store in the prompt", "both_keyed": 0.500, "merged_given_both": 0.125, "merge_recall": 0.062,
     "cross_question": 0.294, "stale": 0.594, "clean": 0.250},
    {"row": "paper: stateless, qwen2.5:7b", "both_keyed": 0.219, "merged_given_both": 0.143, "merge_recall": 0.031,
     "cross_question": 0.012, "stale": 0.688, "clean": 0.188},
    {"row": "paper: no update resolution", "both_keyed": None, "merged_given_both": None, "merge_recall": None,
     "cross_question": None, "stale": 0.719, "clean": 0.156},
]
PAPER_QUALIFYING = 32
# Keyed turns, qwen2:7b: "1,198, 1,657 and 438 of 2,369 turns" (App. E, p. 14; also §7.4, p. 7). Fidelity row only.
PAPER_KEYED_TURNS = {"stateless": 1198, "storekeys": 1657}
PAPER_CORPUS_TURNS = 2369

# Prompt sets per Gate 1 revision (docs/prompts/). Run 1 = v1; run 2 = the one permitted revision.
PROMPT_SETS = {
    1: {"span": "gate1_span", "stateless": "gate1_s2_stateless", "storekeys": "gate1_s2_storekeys"},
    2: {"span": "gate1_span_v2", "stateless": "gate1_s2_stateless_v2", "storekeys": "gate1_s2_storekeys_v2"},
}

# ---------------------------------------------------------------- normalisation (App. B, p. 12)
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
_MONTH = re.compile(r"\b(" + "|".join(MONTHS) + r")\b")


def normalise(s: str) -> str:
    """Lowercase, abbreviate month names, drop digit-grouping commas, drop the space before am/pm."""
    s = s.lower()
    s = _MONTH.sub(lambda m: m.group(1)[:3], s)
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)
    s = re.sub(r"(?<=\d)\s+(am|pm)\b", r"\1", s)
    return re.sub(r"\s+", " ", s).strip()


def contains(text: str, span: str) -> bool:
    """Token-boundary containment after normalisation: 'Dec 2' is not in 'Dec 24'."""
    t, p = normalise(text), normalise(span)
    if not p:
        return False
    return re.search(r"(?<![a-z0-9])" + re.escape(p) + r"(?![a-z0-9])", t) is not None


def n_tokens(span: str) -> int:
    return len(normalise(span).split())


_QUOTES = [('"', '"'), ("'", "'"), ("“", "”"), ("‘", "’"), ("`", "`")]


def clean_span(reply: str) -> str:
    """Strip surrounding whitespace and one pair of enclosing quotes; nothing else."""
    s = reply.strip()
    for a, b in _QUOTES:
        if len(s) >= 2 and s.startswith(a) and s.endswith(b):
            return s[1:-1].strip()
    return s


# ---------------------------------------------------------------- span labelling
@dataclass
class SpanLabel:
    qid: str
    question: str
    old_tid: str
    new_tid: str
    old_span: str | None = None
    new_span: str | None = None
    qualifies: bool = False
    reason: str = ""


def span_messages(question: str, question_date: str, turn: Turn, prompt: str = "gate1_span") -> list[dict]:
    return [{"role": "user", "content": render(prompt, QUESTION=question, QUESTION_DATE=question_date,
                                                TURN_DATE=turn.date_str, TURN=turn.text)}]


def judge_spans(old_turn: Turn, new_turn: Turn, old: str, new: str) -> tuple[bool, str]:
    if not contains(old_turn.text, old):
        return False, "old span not verbatim in its turn"
    if not contains(new_turn.text, new):
        return False, "new span not verbatim in its turn"
    if n_tokens(old) > MAX_SPAN_TOKENS or n_tokens(new) > MAX_SPAN_TOKENS:
        return False, f"span longer than {MAX_SPAN_TOKENS} tokens"
    if normalise(old) == normalise(new):
        return False, "spans identical"
    return True, "qualifies"


def label_spans(questions: Sequence[dict], answer_turns: dict[str, list[Turn]], recorder: Recorder,
                stats: RunStats, limit: int | None = None, prompt: str = "gate1_span") -> list[SpanLabel]:
    """For each question with exactly two answer turns, one call per turn."""
    out, calls = [], 0
    for q in questions:
        ats = answer_turns[q["question_id"]]
        if len(ats) != 2:
            continue
        old_t, new_t = ats
        lab = SpanLabel(q["question_id"], q["question"], old_t.tid, new_t.tid)
        spans = []
        for t in (old_t, new_t):
            if limit is not None and calls >= limit:
                break
            calls += 1
            r = ask(recorder, span_messages(q["question"], q["question_date"], t, prompt), stats=stats,
                    item_id=f"span:{t.tid}")
            spans.append(clean_span(r.raw) if isinstance(r, Answer) else None)
        if len(spans) < 2:
            lab.reason = "not labelled (limit)"
        elif None in spans:
            lab.old_span, lab.new_span = spans
            lab.reason = "model call failed"
        else:
            lab.old_span, lab.new_span = spans
            lab.qualifies, lab.reason = judge_spans(old_t, new_t, *spans)
        out.append(lab)
    return out


# ---------------------------------------------------------------- key assignment (S2)
def norm_key_part(s: str) -> str:
    s = re.sub(r"[^\w\s]|_", " ", str(s).lower())
    return re.sub(r"\s+", " ", s).strip()


def make_key(entity: str, attribute: str) -> str | None:
    e, a = norm_key_part(entity), norm_key_part(attribute)
    return f"{e} | {a}" if e and a else None


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def parse_key_reply(raw: str) -> dict | None:
    """null -> None (no property); an object with non-empty string entity and attribute -> dict.
    An object whose three fields are all null/empty counts as null. Anything else raises ValueError."""
    s = raw.strip()
    m = _FENCE.search(s)
    if m:
        s = m.group(1).strip()
    starts = [i for i in (s.find("{"), s.find("null")) if i >= 0]
    if not starts:
        raise ValueError("no JSON value")
    try:
        value, _ = json.JSONDecoder().raw_decode(s[min(starts):])
    except json.JSONDecodeError as e:
        raise ValueError(f"broken JSON: {e.msg}") from e
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError(f"JSON {type(value).__name__}, not an object")
    fields = [value.get(k) for k in ("entity", "attribute", "value")]
    if all(f in (None, "") for f in fields):
        return None
    ent, att = value.get("entity"), value.get("attribute")
    if not (isinstance(ent, str) and ent.strip() and isinstance(att, str) and att.strip()):
        raise ValueError("entity/attribute missing or not strings")
    val = value.get("value")
    return {"entity": ent, "attribute": att, "value": None if val is None else str(val)}


_TOK = re.compile(r"[a-z0-9]+")


def tokens(s: str) -> list[str]:
    return _TOK.findall(s.lower())


def rank_store_keys(turn_text: str, last_used: dict[str, int], n: int = N_STORE_KEYS) -> list[str]:
    """Existing keys by token overlap with the turn (>= 1), ties to the most recently used."""
    tt = set(tokens(turn_text))
    scored = [(len(set(tokens(k)) & tt), used, k) for k, used in last_used.items()]
    scored = [x for x in scored if x[0] >= 1]
    scored.sort(key=lambda x: (-x[0], -x[1]))
    return [k for _, _, k in scored[:n]]


def key_messages(variant: str, turn: Turn, store_keys: list[str] | None = None, prompt: str | None = None) -> list[dict]:
    prompt = prompt or PROMPT_SETS[1][variant]
    if variant == "stateless":
        content = render(prompt, TURN=turn.text)
    elif variant == "storekeys":
        keys = "\n".join(f"- {k}" for k in store_keys) if store_keys else "(none)"
        content = render(prompt, TURN=turn.text, KEYS=keys)
    else:
        raise ValueError(variant)
    return [{"role": "user", "content": content}]


@dataclass
class KeyResult:
    tid: str
    qid: str
    status: str                 # key | null | invalid | empty_key | failure
    key: str | None = None
    entity: str | None = None
    attribute: str | None = None
    value: str | None = None
    raw: str | None = None
    reason: str | None = None
    shown_keys: list[str] | None = None


def assign_keys(variant: str, turns: Sequence[Turn], recorder: Recorder, stats: RunStats,
                limit: int | None = None, prompt: str | None = None) -> list[KeyResult]:
    out: list[KeyResult] = []
    last_used: dict[str, int] = {}
    for i, t in enumerate(turns):
        if limit is not None and i >= limit:
            break
        shown = rank_store_keys(t.text, last_used) if variant == "storekeys" else None
        r = ask(recorder, key_messages(variant, t, shown, prompt), stats=stats, validate=parse_key_reply,
                retry_invalid=False, item_id=f"{variant}:{t.tid}")
        kr = KeyResult(t.tid, t.qid, "failure", shown_keys=shown)
        if isinstance(r, Failure):
            kr.reason = r.reason
        elif isinstance(r, Invalid):
            kr.status, kr.raw, kr.reason = "invalid", r.raw, r.reason
        elif r.value is None:
            kr.status, kr.raw = "null", r.raw
        else:
            kr.raw, kr.entity, kr.attribute, kr.value = r.raw, r.value["entity"], r.value["attribute"], r.value["value"]
            kr.key = make_key(kr.entity, kr.attribute)
            kr.status = "key" if kr.key else "empty_key"
            if kr.key:
                last_used[kr.key] = i
        out.append(kr)
    return out


# ---------------------------------------------------------------- store: sentences, keys, supersession
_SENT = re.compile(r"(?<=[.!?])\s+|\n+")


def sentences(text: str) -> list[str]:
    """Rule that keeps every sentence (App. E, p. 14): split after . ! ? and at line breaks."""
    return [s.strip() for s in _SENT.split(text) if s and s.strip()]


@dataclass
class Fact:
    fid: int
    tid: str
    qid: str
    date: str               # YYYY-MM-DD
    text: str
    key: str | None
    whole_turn: bool = False


def build_facts(turns: Sequence[Turn], keys: dict[str, KeyResult] | None) -> tuple[list[Fact], Counter]:
    """Sentences of every turn, in corpus order. A keyed turn's key goes on the first sentence that
    contains the returned value; if none does, the whole turn becomes one keyed fact (counted)."""
    facts: list[Fact] = []
    counts: Counter = Counter()
    for t in turns:
        kr = keys.get(t.tid) if keys else None
        sents = sentences(t.text) or [t.text]
        day = t.date.strftime("%Y-%m-%d")
        key = kr.key if kr is not None and kr.status == "key" else None
        if key is None:
            for s in sents:
                facts.append(Fact(len(facts), t.tid, t.qid, day, s, None))
            continue
        hit = next((i for i, s in enumerate(sents) if kr.value and contains(s, kr.value)), None)
        if hit is None:
            counts["value_not_in_any_sentence"] += 1
            facts.append(Fact(len(facts), t.tid, t.qid, day, t.text, key, whole_turn=True))
        else:
            counts["value_in_sentence"] += 1
            for i, s in enumerate(sents):
                facts.append(Fact(len(facts), t.tid, t.qid, day, s, key if i == hit else None))
    counts["facts"] = len(facts)
    return facts, counts


def active_facts(facts: Sequence[Fact], resolve_updates: bool = True) -> list[Fact]:
    """Ingest in order; a keyed fact closes the active fact with the same key (it stays as history)."""
    if not resolve_updates:
        return list(facts)
    closed: set[int] = set()
    current: dict[str, int] = {}
    for f in facts:
        if f.key is not None:
            if f.key in current:
                closed.add(current[f.key])
            current[f.key] = f.fid
    return [f for f in facts if f.fid not in closed]


class Retriever:
    """BM25 over active facts; block of at most K lines and BUDGET characters, greedy in score order."""

    def __init__(self, facts: Sequence[Fact]):
        self.facts = list(facts)
        self.bm25 = BM25Okapi([tokens(f.text) or ["<empty>"] for f in self.facts])

    def block(self, query: str, k: int = K, budget: int = BUDGET) -> tuple[str, list[Fact]]:
        scores = self.bm25.get_scores(tokens(query))
        order = sorted(range(len(self.facts)), key=lambda i: (-scores[i], i))
        lines, chosen = ["[Relevant memory]"], []
        for i in order:
            if len(chosen) >= k:
                break
            f = self.facts[i]
            line = f"- ({f.date}) {f.text}"
            if len("\n".join(lines + [line])) > budget:
                break           # "takes facts in score order until k or B binds" (p. 4)
            lines.append(line)
            chosen.append(f)
        return "\n".join(lines), chosen


# ---------------------------------------------------------------- metrics
def ratio(a: int, b: int) -> float | None:
    return a / b if b else None


def merge_metrics(labels: Sequence[SpanLabel], keys: dict[str, KeyResult]) -> dict:
    q = [l for l in labels if l.qualifies]
    both = [l for l in q if keys.get(l.old_tid) and keys[l.old_tid].status == "key"
            and keys.get(l.new_tid) and keys[l.new_tid].status == "key"]
    merged = [l for l in both if keys[l.old_tid].key == keys[l.new_tid].key]
    bk, mgb = ratio(len(both), len(q)), ratio(len(merged), len(both))
    return {"n_questions": len(q), "both_keyed_n": len(both), "merged_n": len(merged),
            "both_keyed": bk, "merged_given_both": mgb,
            "merge_recall": None if bk is None else bk * (mgb or 0.0)}


def cross_question(keys: Iterable[KeyResult]) -> dict:
    by_key: dict[str, set[str]] = defaultdict(set)
    keyed_turns = []
    for k in keys:
        if k.status == "key":
            by_key[k.key].add(k.qid)
            keyed_turns.append(k)
    shared = {k for k, qs in by_key.items() if len(qs) > 1}
    return {"keyed_turns": len(keyed_turns), "distinct_keys": len(by_key),
            "cross_question": ratio(len(shared), len(by_key)),
            "ours_cross_question_turn_share": ratio(sum(1 for k in keyed_turns if k.key in shared), len(keyed_turns))}


def exposure(labels: Sequence[SpanLabel], retriever: Retriever) -> tuple[dict, list[dict]]:
    rows = []
    for l in labels:
        if not l.qualifies:
            continue
        block, _ = retriever.block(l.question)
        stale, current = contains(block, l.old_span), contains(block, l.new_span)
        rows.append({"qid": l.qid, "stale": stale, "current": current, "clean": current and not stale,
                     "block_chars": len(block)})
    n = len(rows)
    return ({"stale": ratio(sum(r["stale"] for r in rows), n), "current": ratio(sum(r["current"] for r in rows), n),
             "clean": ratio(sum(r["clean"] for r in rows), n)}, rows)


def status_counts(keys: Sequence[KeyResult]) -> dict:
    c = Counter(k.status for k in keys)
    n = len(keys)
    return {"turns": n, **{s: c.get(s, 0) for s in ("key", "null", "invalid", "empty_key", "failure")},
            "invalid_share": ratio(c.get("invalid", 0), n),
            "invalid_flag": bool(n and c.get("invalid", 0) / n > INVALID_FLAG)}


# ---------------------------------------------------------------- gate marks (card §5)
def marks(n_qualifying: int, stateless: dict, storekeys: dict) -> list[dict]:
    def check(name, ok, detail):
        return {"mark": name, "pass": bool(ok), "detail": detail}
    s_mr, s_bk, k_mr = stateless.get("merge_recall"), stateless.get("both_keyed"), storekeys.get("merge_recall")
    s_cq, k_cq = stateless.get("cross_question"), storekeys.get("cross_question")
    return [
        check("25-40 questions qualify (paper 32)", 25 <= n_qualifying <= 40, n_qualifying),
        check("stateless merge recall <= 0.10 (paper 0.000)", s_mr is not None and s_mr <= 0.10, s_mr),
        check("stateless both keyed in 0.438 +/- 0.16", s_bk is not None and abs(s_bk - 0.438) <= 0.16, s_bk),
        check("store-keys merge recall <= 0.20 (paper 0.062)", k_mr is not None and k_mr <= 0.20, k_mr),
        check("store-keys cross-question > stateless (paper 0.294 vs 0.042)",
              s_cq is not None and k_cq is not None and k_cq > s_cq, (k_cq, s_cq)),
    ]


def fmt(x) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    return f"{x:.3f}" if isinstance(x, float) else str(x)


def table(rows: list[dict], gate: list[dict], extras: dict, fidelity: list[dict] | None = None) -> str:
    cols = ["both_keyed", "merged_given_both", "merge_recall", "cross_question", "stale", "clean"]
    head = "| row | n | " + " | ".join(cols) + " |"
    out = [head, "|" + " --- |" * (len(cols) + 2)]
    for r in rows:
        out.append(f"| {r['row']} | {r.get('n', '')} | " + " | ".join(fmt(r.get(c)) for c in cols) + " |")
    out += ["", "| card §5 mark | result | value |", "| --- | --- | --- |"]
    for g in gate:
        out.append(f"| {g['mark']} | {'PASS' if g['pass'] else 'FAIL'} | {fmt(g['detail']) if not isinstance(g['detail'], tuple) else ', '.join(fmt(x) for x in g['detail'])} |")
    out += ["", "| variant | turns | key | null | invalid | invalid share | flag (> 5%) | empty key | failure | value not in a sentence |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for name, e in extras.items():
        s = e["status"]
        out.append(f"| {name} | {s['turns']} | {s['key']} | {s['null']} | {s['invalid']} | {fmt(s['invalid_share'])} | "
                   f"{'FLAG' if s['invalid_flag'] else 'ok'} | {s['empty_key']} | {s['failure']} | "
                   f"{e['facts'].get('value_not_in_any_sentence', 0)} |")
    if fidelity:
        out += ["", "Fidelity (not a pass mark): keyed turns, ours vs the paper's qwen2:7b counts (App. E, p. 14).", "",
                "| variant | ours: keyed / turns | ours: share | paper: keyed / turns | paper: share |",
                "| --- | --- | --- | --- | --- |"]
        for f in fidelity:
            out.append(f"| {f['variant']} | {f['ours']:,} / {f['ours_turns']:,} | {fmt(f['ours'] / f['ours_turns'])} | "
                       f"{f['paper']:,} / {f['paper_turns']:,} | {fmt(f['paper'] / f['paper_turns'])} |")
    return "\n".join(out)


def to_jsonable(objs: Iterable) -> list[dict]:
    return [asdict(o) for o in objs]


# ---------------------------------------------------------------- pipeline
def run(questions: Sequence[dict], turns: Sequence[Turn], span_rec: Recorder, key_rec: Recorder,
        limit: int | None = None, model_name: str = "qwen2:7b", revision: int = 1) -> dict:
    """Spans, both S2 variants, metrics, marks and the printed table. No file IO.
    revision selects the prompt set; revision >= 2 adds the keyed-turn fidelity row to the table."""
    prompts = PROMPT_SETS[revision]
    order = {q["question_id"]: i for i, q in enumerate(questions)}
    ku = [q for q in questions if q["question_type"] == KU]
    ats = {q["question_id"]: answer_turns(q, order[q["question_id"]]) for q in ku}
    timing, stats = {}, {}

    t0, c0 = time.perf_counter(), span_rec.model_calls
    stats["spans"] = RunStats()
    labels = label_spans(ku, ats, span_rec, stats["spans"], limit=limit, prompt=prompts["span"])
    timing["spans"] = {"seconds": round(time.perf_counter() - t0, 1), "model_calls": span_rec.model_calls - c0,
                       "cache_hits": span_rec.hits}
    n_q = sum(l.qualifies for l in labels)
    spans_record = {
        "n_two_answer_turn_questions": len(labels),
        "n_qualifying": n_q,
        "reasons": dict(Counter(l.reason for l in labels).most_common()),
        "labels": to_jsonable(labels)}
    print(f"spans: {len(labels)} questions labelled, {n_q} qualify ({timing['spans']})")

    keys: dict[str, dict[str, KeyResult]] = {}
    for variant in ("stateless", "storekeys"):
        t0, c0, h0 = time.perf_counter(), key_rec.model_calls, key_rec.hits
        stats[variant] = RunStats()
        res = assign_keys(variant, turns, key_rec, stats[variant], limit=limit, prompt=prompts[variant])
        timing[variant] = {"seconds": round(time.perf_counter() - t0, 1), "model_calls": key_rec.model_calls - c0,
                           "cache_hits": key_rec.hits - h0}
        keys[variant] = {k.tid: k for k in res}
        print(f"{variant}: {status_counts(res)} ({timing[variant]})")

    rows, metrics, extras = [], {}, {}
    names = {"stateless": f"ours: stateless, {model_name}", "storekeys": "ours: + store in the prompt"}
    for variant in ("stateless", "storekeys"):
        facts, fcounts = build_facts(turns, keys[variant])
        active = active_facts(facts)
        exp, per_q = exposure(labels, Retriever(active))
        m = {**merge_metrics(labels, keys[variant]), **cross_question(keys[variant].values()), **exp,
             "facts": dict(fcounts), "active_facts": len(active),
             "status": status_counts(list(keys[variant].values())), "per_question": per_q}
        metrics[variant] = m
        extras[names[variant]] = {"status": m["status"], "facts": fcounts}
        rows.append({"row": names[variant], "n": m["n_questions"], **m})
    facts0, f0 = build_facts(turns, None)
    exp0, per_q0 = exposure(labels, Retriever(active_facts(facts0, resolve_updates=False)))
    metrics["no_update_resolution"] = {**exp0, "facts": dict(f0), "per_question": per_q0}
    rows.append({"row": "ours: no update resolution", "n": n_q, **exp0})
    rows += [{**r, "n": PAPER_QUALIFYING} for r in PAPER_TABLE4]
    gate = marks(n_q, metrics["stateless"], metrics["storekeys"])
    fidelity = None
    if revision >= 2:
        fidelity = [{"variant": names[v], "ours": metrics[v]["status"]["key"], "ours_turns": len(turns),
                     "paper": PAPER_KEYED_TURNS[v], "paper_turns": PAPER_CORPUS_TURNS} for v in ("stateless", "storekeys")]
    return {"fidelity": fidelity, "prompts": prompts,"labels": labels, "keys": keys, "stats": stats, "timing": timing, "metrics": metrics,
            "n_qualifying": n_q, "spans_record": spans_record, "gate": gate,
            "table": table(rows, gate, extras, fidelity)}


# ---------------------------------------------------------------- scripted fake model (dry runs, tests)
def fake_reply(messages, schema=None) -> str:
    text = messages[-1]["content"]
    h = int(hashlib.sha256(text.encode()).hexdigest(), 16)
    if "Copy, verbatim" in text:
        if "\nMESSAGE START\n" in text:   # v2 span prompt
            turn = text.split("\nMESSAGE START\n", 1)[1].split("\nMESSAGE END", 1)[0]
        else:
            turn = text.split(":\n", 1)[1].rsplit("\n\nCopy, verbatim", 1)[0]
        return " ".join(turn.split()[:5])
    turn = text.rsplit("Message: ", 1)[1]
    words = turn.split()
    if h % 10 == 0:
        return "The message talks about several things."              # invalid: prose
    if h % 10 == 1 or len(words) < 3:
        return "null"
    keys = re.findall(r"^- (.+?) \| (.+)$", text, re.M)
    if keys and h % 3 == 0:
        e, a = keys[0]
    else:
        e, a = "user", re.sub(r"\W", "", words[1]).lower() or "thing"
    return json.dumps({"entity": e, "attribute": a, "value": words[-2]})


