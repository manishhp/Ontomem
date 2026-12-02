"""Rewording pass (card §4): a model rewrites each preference statement; a rewrite is kept only if it passes every
check, otherwise the template sentence stays. Small talk is not rewritten. Prompt: docs/prompts/reword.md.

Spans that must survive verbatim are recovered from the statement's split pools (the generator does not store
them): the concept phrase, the holder words, and the strength adverb, context phrase and aspect wording.

Checks (each one can be switched off by name; every rejection records all failing checks):
- hard (Harsh, Gate-2 item 4; card §4):
  - `phrase`: the concept phrase survives verbatim (case-insensitive, whole words);
  - `holder`: the holder words survive verbatim (holder != self);
  - `label`: the rewrite adds no ontology label (prefLabel or altLabel) that the original lacked;
- proposed (pending Harsh's sign-off; all on by default):
  - `context`: the context phrase survives verbatim (context != any), and the rewrite adds no context cue word;
  - `intent`: plan needs a plan cue and no past cue; past needs a past cue and no plan cue; standing has neither;
  - `polarity`: the net polarity of positive/negative cue words (a negation just before a cue flips it) equals
    the gold polarity;
  - `strength`, `aspect`: the strength adverb and the aspect wording survive verbatim ("every value survives").
The cue lists are hand-written English plus every cue word our templates use; a test checks that each check
accepts every template sentence of train and dev unchanged.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from prefrev.ask import Answer, Failure, RunStats, ask
from prefrev.prompts import render

from .lexicon import Lexicon, all_labels, tokens

HARD = ("phrase", "holder", "label")
PROPOSED = ("context", "intent", "polarity", "strength", "aspect")
CHECKS = HARD + PROPOSED
CAP = 80

PLAN_CUES = {"intend", "intends", "intending", "plan", "plans", "planning", "hope", "hopes", "hoping", "want", "wants",
             "wanting", "mean", "means", "decided", "soon", "next", "will", "ll", "going", "forward", "aim", "aims",
             "aiming", "future", "coming", "pursue", "explore", "eventually", "someday", "upcoming", "tomorrow",
             "thinking", "considering", "seek"}
PAST_CUES = {"tried", "did", "gave", "last", "experienced", "went", "was", "were", "had", "ago", "recently",
             "visited", "attended", "regretted", "previous", "previously", "once", "yesterday"}
# polarity: strong verbs decide on their own; weak cues count only when no strong cue is present
STRONG_POS = {"like", "likes", "liked", "love", "loves", "loved", "enjoy", "enjoys", "enjoyed", "appreciate",
              "appreciates", "appreciated", "fond", "adore", "adores", "fan", "prefer", "prefers", "favourite",
              "favorite", "great", "happy", "glad", "pleased", "excited"}
STRONG_NEG = {"dislike", "dislikes", "disliked", "hate", "hates", "hated", "detest", "detests", "detested", "avoid",
              "avoids", "avoided", "steer", "steers", "regret", "regretted", "disappointed", "unhappy", "rotten",
              "stand", "bored", "annoyed", "dread", "dreads", "awful", "terrible", "down", "loathe", "loathes",
              "loathed"}
WEAK_POS = {"into", "keen", "go", "goes", "more", "seek", "pursue", "explore", "try", "take", "bigger", "room",
            "fancy", "fancies"}
WEAK_NEG = {"drop", "quit", "cut", "phase", "away", "less", "give", "skip", "skips", "off", "clear"}
NEGATIONS = {"not", "never", "no", "nt", "longer", "without"}
CONTEXT_CUES = {"home", "house", "work", "workday", "workdays", "office", "job", "workplace", "trip", "trips",
                "travel", "travelling", "traveling", "vacation", "vacations", "holiday", "holidays", "abroad", "road",
                "friends", "party", "parties", "togethers", "group", "colleagues"}


def has_span(text: str, span: str) -> bool:
    t, s = tokens(text), tokens(span)
    return bool(s) and any(t[i:i + len(s)] == s for i in range(len(t) - len(s) + 1))


def _cue_words(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower().replace("n't", " nt"))


@dataclass
class Spans:
    phrase: str
    holder: str | None
    strength: str | None
    context: str | None
    aspect: str | None          # the aspect wording with the phrase in place, e.g. "the price of sushi"

    def keep(self) -> list[str]:
        return [s for s in (self.holder, self.strength, self.aspect or self.phrase, self.context) if s]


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


def outside(text: str, sp: "Spans") -> str:
    """The text with every kept span removed (cue words inside the concept phrase etc. don't count)."""
    t = text.lower()
    for span in sorted((x for x in (sp.aspect, sp.phrase, sp.holder, sp.context, sp.strength) if x), key=len, reverse=True):
        t = re.sub(r"(?<![a-z0-9])" + re.escape(span.lower()) + r"(?![a-z0-9])", " | ", t)
    return t


def intent_of(text: str) -> str:
    w = set(_cue_words(text))
    plan, past = bool(w & PLAN_CUES), bool(w & PAST_CUES)
    return "plan" if plan and not past else "past" if past and not plan else "standing" if not (plan or past) else "mixed"


def polarity_of(text: str) -> str:
    w = _cue_words(text)

    def score(pos, neg):
        total = 0
        for i, x in enumerate(w):
            v = 1 if x in pos else -1 if x in neg else 0
            if v and NEGATIONS & set(w[max(0, i - 3):i]):
                v = -v
            total += v
        return total
    sc = score(STRONG_POS, STRONG_NEG) or score(WEAK_POS, WEAK_NEG)
    return "likes" if sc > 0 else "dislikes" if sc < 0 else "unclear"


def labels_in(text: str) -> set[str]:
    return {lab for lab in all_labels() if has_span(text, lab)}


def check(rewrite: str, stmt: dict, sp: Spans, enabled=CHECKS) -> list[str]:
    """Names of the failed checks (empty = accepted)."""
    g, orig = stmt["gold"], stmt["text"]
    bad = []
    if "phrase" in enabled and not has_span(rewrite, sp.phrase):
        bad.append("phrase")
    if "holder" in enabled and sp.holder and not has_span(rewrite, sp.holder):
        bad.append("holder")
    if "label" in enabled and labels_in(rewrite) - labels_in(orig):
        bad.append("label")
    rw_out, orig_out = outside(rewrite, sp), outside(orig, sp)
    if "context" in enabled:
        added = (set(_cue_words(rw_out)) & CONTEXT_CUES) - set(_cue_words(orig_out))
        if (sp.context and not has_span(rewrite, sp.context)) or added:
            bad.append("context")
    if "intent" in enabled and intent_of(rw_out) != g["intent"]:
        bad.append("intent")
    if "polarity" in enabled and polarity_of(rw_out) != g["polarity"]:
        bad.append("polarity")
    if "strength" in enabled and sp.strength and not has_span(rewrite, sp.strength):
        bad.append("strength")
    if "aspect" in enabled and sp.aspect and not has_span(rewrite, sp.aspect):
        bad.append("aspect")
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
    """New statement rows: an accepted rewrite replaces `text`; every preference row gets `template_text` and a
    `rewrite` record {status: accepted | rejected | invalid | failure, failed: [...], reply}. Small talk is
    unchanged and gets status `not_rewritten`."""
    out = []
    for s in statements:
        if not s["is_preference"]:
            out.append({**s, "template_text": s["text"], "rewrite": {"status": "not_rewritten"}})
            continue
        sp = spans(s, lex, split)
        r = ask(recorder, messages(s["text"], sp), stats=stats, validate=clean_reply, retry_invalid=False,
                item_id=f"reword:{s['sid']}")
        if isinstance(r, Answer):
            failed = check(r.value, s, sp, enabled)
            rec = {"status": "rejected" if failed else "accepted", "failed": failed, "reply": r.value}
            text = s["text"] if failed else r.value
        else:
            rec = {"status": "failure" if isinstance(r, Failure) else "invalid", "failed": [], "reply": r.raw,
                   "reason": r.reason}
            text = s["text"]
        out.append({**s, "text": text, "template_text": s["text"], "rewrite": rec})
    return out
