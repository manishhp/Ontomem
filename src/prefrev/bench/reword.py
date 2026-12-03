"""Rewording pass (card §4): a rewrite of each preference statement is kept only if it passes every check,
otherwise the template sentence stays. Small talk is not rewritten.

Two rewriters share these checks (notebook D-reword):
- qwen2:7b, first run (prompt docs/prompts/reword.md; `reword()` below, kept so its cassette replays);
- the agent rewriter (frozen instructions docs/prompts/reword_agent.md; scripts/reword_agent_input.py and
  scripts/reword_apply.py), used for the reworded corpus.

Spans that must survive verbatim are recovered from the statement's split pools (the generator does not store
them): the concept phrase, the holder words, the strength adverb, and the aspect wording (the context phrase is
recovered too, because the qwen prompt listed it, but no check uses it).

Checks (Harsh, rewording brief items 3-4; every rejection records all failing checks):
- `phrase`, `holder`, `strength`, `aspect`: the span survives verbatim (case-insensitive, whole words);
  holder only when holder != self, aspect only when aspect != general;
- `label`: the rewrite adds no ontology label (prefLabel or altLabel) that the template lacked;
- `one_sentence`: one line, ends in . ! or ? (closing quotes allowed), no sentence break inside.
Polarity, intent and context are not checked in code (the cue-word checks rejected correct paraphrases); a hand
audit of accepted rewrites covers them. A test checks that every template sentence of train and dev passes.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from prefrev.ask import Answer, Failure, RunStats, ask
from prefrev.prompts import render

from .lexicon import Lexicon, all_labels, tokens

CHECKS = ("phrase", "holder", "strength", "aspect", "label", "one_sentence")
CAP = 80
_END = re.compile(r"[.!?][\"'”’)]*$")
_BREAK = re.compile(r"[.!?][\"'”’)]*\s+[\"'“‘(]*[A-Z]")


def has_span(text: str, span: str) -> bool:
    t, s = tokens(text), tokens(span)
    return bool(s) and any(t[i:i + len(s)] == s for i in range(len(t) - len(s) + 1))


@dataclass
class Spans:
    phrase: str
    holder: str | None
    strength: str | None
    context: str | None
    aspect: str | None          # the aspect wording with the phrase in place, e.g. "prices for sushi rolls"

    def keep(self) -> list[str]:
        """The qwen prompt's KEEP list (unchanged, so the first run's cassette replays)."""
        return [s for s in (self.holder, self.strength, self.aspect or self.phrase, self.context) if s]

    def must_keep(self) -> list[str]:
        """The agent rewriter's must-keep spans: holder, strength, and the aspect wording or the phrase."""
        return [s for s in (self.holder, self.strength, self.aspect or self.phrase) if s]


def spans(stmt: dict, lex: Lexicon, split: str) -> Spans:
    """The verbatim spans of a template statement, recovered from the split's pools."""
    g, text = stmt["gold"], stmt["text"]

    def find(cands):
        hits = [c.strip() for c in cands if has_span(text, c.strip())]
        return max(hits, key=len) if hits else None
    holder = None if g["holder"] == "self" else find(lex.pool("holder", g["holder"], split))
    strength = find(lex.pool("strength", str(float(g["strength"])), split))
    context = None if g["context"] == "any" else find(lex.pool("context", g["context"], split))
    aspect = (None if g["aspect"] == "general"
              else find([w.replace("{P}", stmt["phrase"]) for w in lex.pool("aspect", g["aspect"], split)]))
    return Spans(stmt["phrase"], holder, strength, context, aspect)


def labels_in(text: str) -> set[str]:
    return {lab for lab in all_labels() if has_span(text, lab)}


def one_sentence(text: str) -> bool:
    t = text.strip()
    return bool(t) and "\n" not in t and bool(_END.search(t)) and not _BREAK.search(t)


def check(rewrite: str, template: str, sp: Spans, enabled=CHECKS) -> list[str]:
    """Names of the failed checks (empty = accepted)."""
    bad = []
    for name, span in (("phrase", sp.phrase), ("holder", sp.holder), ("strength", sp.strength), ("aspect", sp.aspect)):
        if name in enabled and span and not has_span(rewrite, span):
            bad.append(name)
    if "label" in enabled and labels_in(rewrite) - labels_in(template):
        bad.append("label")
    if "one_sentence" in enabled and not one_sentence(rewrite):
        bad.append("one_sentence")
    return bad


def clean_reply(raw: str) -> str:
    """First non-empty line, without a 'Message:'/'Rewrite:' prefix or surrounding quotes."""
    line = next((x.strip() for x in raw.strip().splitlines() if x.strip()), "")
    line = re.sub(r"^(?:rewritten message|rewrite|message)\s*:\s*", "", line, flags=re.I)
    if len(line) >= 2 and line[0] in "\"'“" and line[-1] in "\"'”":
        line = line[1:-1].strip()
    if not line:
        raise ValueError("empty rewrite")
    return line


def messages(stmt_text: str, sp: Spans) -> list[dict]:
    return [{"role": "user", "content": render("reword", KEEP=", ".join(f'"{s}"' for s in sp.keep()), TEXT=stmt_text)}]


def reword(statements: list[dict], lex: Lexicon, split: str, recorder, stats: RunStats, enabled=CHECKS) -> list[dict]:
    """qwen rewriter. New statement rows: an accepted rewrite replaces `text`; every preference row gets
    `template_text` and a `rewrite` record {status: accepted | rejected | invalid | failure, failed: [...], reply}.
    Small talk is unchanged and gets status `not_rewritten`."""
    out = []
    for s in statements:
        if not s["is_preference"]:
            out.append({**s, "template_text": s["text"], "rewrite": {"status": "not_rewritten"}})
            continue
        sp = spans(s, lex, split)
        r = ask(recorder, messages(s["text"], sp), stats=stats, validate=clean_reply, retry_invalid=False,
                item_id=f"reword:{s['sid']}")
        if isinstance(r, Answer):
            failed = check(r.value, s["text"], sp, enabled)
            rec = {"status": "rejected" if failed else "accepted", "failed": failed, "reply": r.value}
            text = s["text"] if failed else r.value
        else:
            rec = {"status": "failure" if isinstance(r, Failure) else "invalid", "failed": [], "reply": r.raw,
                   "reason": r.reason}
            text = s["text"]
        out.append({**s, "text": text, "template_text": s["text"], "rewrite": rec})
    return out


def apply(statements: list[dict], rewrites: dict[str, dict], lex: Lexicon, split: str) -> list[dict]:
    """Agent rewriter. `rewrites`: sid -> {rewrite, model, date}. Same row format as `reword`, with status
    accepted | rejected | missing (no rewrite for the sid); a rejected or missing rewrite keeps the template."""
    out = []
    for s in statements:
        if not s["is_preference"]:
            out.append({**s, "template_text": s["text"], "rewrite": {"status": "not_rewritten"}})
            continue
        r = rewrites.get(s["sid"])
        if r is None:
            out.append({**s, "template_text": s["text"], "rewrite": {"status": "missing", "failed": []}})
            continue
        failed = check(r["rewrite"], s["text"], spans(s, lex, split))
        rec = {"status": "rejected" if failed else "accepted", "failed": failed, "reply": r["rewrite"],
               "by": r["model"], "date": r["date"]}
        out.append({**s, "text": s["text"] if failed else r["rewrite"], "template_text": s["text"], "rewrite": rec})
    return out
