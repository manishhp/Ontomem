"""PrefRev generator: synthetic users, dated preference statements with gold slot keys, and slot probes.

No model calls: text comes from the reviewed templates and phrase pools (lexicon.toml,
templates.toml), split into disjoint train / dev / test wording.

Each user has 12-20 preference statements over about 12 months, in 3-5 domains (advice domains
legal, medical and therapy are drawn with weight 0.15; aspects other than general only in taste
domains), plus 2-4 small-talk turns. Statements are grouped into cases; each case is an anchor plus revisions of one
type (or a single statement):

  merge (same gold key):      reversal, strength_change, rephrasing
  keep both (new gold key):   narrower_exception, intent_shift, context_dependent, distractor
  single:                     one unrevised statement

Case types are drawn by family (same-key 3 : keep-both 3 : single 1), so the two revision
families are equal in expectation. Every pool phrase names its concept as a whole (lexicon.toml),
so a rephrasing always uses another phrase of the concept, and reversal, strength change and the
same-concept keep-both types do so half the time. Contexts and aspects are drawn from what is
plausible in the domain (lexicon [plausible]); a sentence carries at most one aspect or context
phrase. Each statement records which of these rules changed its case's draw ("rules").

The gold state (which statement is current on each key, which are superseded) is computed here
from the gold keys alone, independently of Store; scripts/validate_prefrev.py replays the keys
through Store and checks the two agree.

Probe families (decision D-probes): revised (merge cases: the slot), keep-both (anchor slot and
new slot), unrevised (singles). The paper-comparable mix is 0.8 x revised + 0.2 x unrevised.

The test split is generated only when HEAD carries a prereg-* tag and the tree is clean.
"""
from __future__ import annotations

import json
import random
import subprocess
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from prefrev import ontology as o
from prefrev.bench.lexicon import Lexicon, labels, load, local

SEEDS = {"train": 101, "dev": 202, "test": 303}
N_USERS = {"train": 100, "dev": 50, "test": 50}
LABEL_CAP = {"train": None, "dev": 0.30, "test": 0.30}

MERGE = ("reversal", "strength_change", "rephrasing")
KEEP_BOTH = ("narrower_exception", "intent_shift", "context_dependent", "distractor")
FAMILIES = ("same_key", "keep_both", "single")
FAMILY_W = (3, 3, 1)  # same-key and keep-both cases equal in expectation
# reversal / strength change / same-concept keep-both: another phrase every other time (see _next_phrase)
ADVICE = ("legal", "medical", "therapy")
ADVICE_WEIGHT = 0.15
N_DOMAINS = (3, 5)
HOLDERS = ("self", "partner", "child", "parent", "friend", "colleague")
INTENTS = ("standing", "past", "plan")
CONTEXTS = ("any", "home", "work", "travel", "social")
ASPECTS = ("general", "price", "quality", "timing", "place")
CONTEXT_W = (0.65, 0.0875, 0.0875, 0.0875, 0.0875)
_OTHER_ASPECT = 0.20 / 0.70  # share of standing statements (concepts that allow an aspect) that name one
ASPECT_W = (1 - _OTHER_ASPECT,) + (_OTHER_ASPECT / 4,) * 4
STRENGTHS = ("0.4", "0.7", "1.0")
OPP = {"likes": "dislikes", "dislikes": "likes"}
START = datetime(2025, 1, 1)
SECOND_REVISION = 0.25


class PreregRequired(RuntimeError):
    """The test split may only be generated at a commit tagged prereg-* with a clean tree."""


def require_prereg(run=subprocess.run, repo: Path | None = None) -> str:
    """Return the prereg-* tag on HEAD, or raise PreregRequired."""
    from prefrev.runinfo import REPO
    cwd = repo or REPO
    tags = run(["git", "tag", "--points-at", "HEAD"], cwd=cwd, capture_output=True, text=True, check=True).stdout
    pre = sorted(t for t in tags.split() if t.startswith("prereg-"))
    if not pre:
        raise PreregRequired("test split refused: HEAD carries no prereg-* tag")
    dirty = run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=cwd, capture_output=True,
                text=True, check=True).stdout.strip()
    if dirty:
        raise PreregRequired("test split refused: working tree has uncommitted changes")
    return pre[0]


def require_after_prereg(run=subprocess.run, repo: Path | None = None) -> str:
    """For work on an existing test split (rewording, system runs): a prereg-* tag must be in HEAD's history,
    so the split was generated after the tag. Generation itself needs require_prereg (tag on HEAD, clean tree).
    Returns the earliest such tag, or raises PreregRequired."""
    from prefrev.runinfo import REPO
    cwd = repo or REPO
    tags = run(["git", "tag", "--merged", "HEAD"], cwd=cwd, capture_output=True, text=True, check=True).stdout
    pre = sorted(t for t in tags.split() if t.startswith("prereg-"))
    if not pre:
        raise PreregRequired("test split refused: no prereg-* tag in HEAD's history")
    return pre[0]


# ---------------------------------------------------------------------------- slots
@dataclass(frozen=True)
class Slot:
    holder: str
    concept: str
    aspect: str
    intent: str
    context: str

    @property
    def key(self) -> str:
        return "|".join((self.holder, self.concept, self.aspect, self.intent, self.context))

    def as_dict(self) -> dict:
        return {"holder": self.holder, "concept": self.concept, "aspect": self.aspect,
                "intent": self.intent, "context": self.context}


@dataclass(frozen=True)
class Value:
    polarity: str
    strength: str     # one of STRENGTHS (string so JSON and Decimal stay exact)


@lru_cache(maxsize=1)
def _hierarchy() -> tuple[dict[str, str], dict[str, tuple[str, ...]]]:
    """stateable concept -> domain; stateable concept -> stateable strict descendants (sorted)."""
    lex = load()
    stateable = lex.stateable()
    domain = {}
    for c in stateable:
        tops = sorted(local(t) for t in o.tops(o.PRC[c]))
        assert len(tops) == 1, (c, tops)
        domain[c] = tops[0]
    desc: dict[str, list[str]] = {c: [] for c in stateable}
    for c in stateable:
        for a in o.up(o.PRC[c]):
            a = local(a)
            if a != c and a in desc:
                desc[a].append(c)
    return domain, {c: tuple(sorted(v)) for c, v in desc.items()}


def domain_of(concept: str) -> str:
    return _hierarchy()[0][concept]


def domains() -> list[str]:
    return sorted(set(_hierarchy()[0].values()))


# ---------------------------------------------------------------------------- one user
class _User:
    def __init__(self, lex: Lexicon, split: str, seed: int, uid: int):
        self.lex, self.split, self.uid = lex, split, uid
        self.rng = random.Random(f"{split}:{seed}:{uid}")
        self.prefix = f"{split}-u{uid:03d}"
        self.used: set[str] = set()
        r = self.rng
        self.n_pref = r.randint(12, 20)
        self.n_small = r.randint(2, 4)
        cap = LABEL_CAP[split]
        self.label_budget = None if cap is None else int(cap * self.n_pref)
        self.holder_phrase = {h: r.choice(lex.pool("holder", h, split)) for h in HOLDERS if h != "self"}
        self.dom, self.desc = _hierarchy()
        self.domains: list[str] = []
        self.dom_count: Counter = Counter()
        self._flip = r.random() < 0.5  # alternating new/reuse phrase choice, seeded start

    def _set_domains(self, required: set[str]) -> None:
        r, doms = self.rng, domains()
        weights = [ADVICE_WEIGHT if d in ADVICE else 1.0 for d in doms]
        chosen = set(required)
        k = max(r.randint(*N_DOMAINS), len(chosen))
        while len(chosen) < k:
            chosen.add(r.choices(doms, weights)[0])
        self.domains = sorted(chosen)
        self.by_domain = {d: [c for c in sorted(self.dom) if self.dom[c] == d] for d in self.domains}

    # ---- sampling helpers
    def _w(self, items, weights):
        return self.rng.choices(items, weights)[0]

    def _holder(self):
        return self._w(HOLDERS, [0.70] + [0.06] * 5)

    def _intent(self):
        return self._w(INTENTS, [0.70, 0.15, 0.15])

    def _value(self, polarity=None, strength=None):
        r = self.rng
        return Value(polarity or r.choice(("likes", "dislikes")), strength or r.choice(STRENGTHS))

    def _concept(self, need_desc=False):
        """A concept from the user's domains; domains with no statement yet come first."""
        r = self.rng
        doms = [d for d in self.domains if not need_desc or any(self.desc[c] for c in self.by_domain[d])]
        if not doms:
            return None
        fresh = [d for d in doms if not self.dom_count[d]]
        d = r.choice(fresh or doms)
        cs = [c for c in self.by_domain[d] if not need_desc or self.desc[c]]
        return r.choice(cs)

    def _slot(self, concept, *, aspect_general=False, also_domain=None) -> tuple[Slot, list[str]]:
        """Draw holder, intent, aspect and context; implausible draws are redrawn (rules record which).

        Rules: aspect-plausible (aspect not plausible for the concept), context-domain (context not
        plausible in the domain, or in also_domain for a concept distractor), one-modifier (an aspect
        and a context drawn together: the context becomes "any", so a sentence has one modifier)."""
        dom = self.dom[concept]
        ok_ctx, ok_asp = self.lex.plausible(dom, concept)
        if also_domain:
            ok_ctx = tuple(x for x in ok_ctx if x in self.lex.plausible(also_domain)[0])
        holder, intent = self._holder(), self._intent()
        rules, aspect = [], "general"
        if not aspect_general and intent == "standing" and len(ok_asp) > 1:
            aspect = self._w(ASPECTS, ASPECT_W)
            if aspect not in ok_asp:  # keep "names an aspect"; pick one the concept allows, uniformly
                rules.append("aspect-plausible")
                aspect = self.rng.choice([a for a in ok_asp if a != "general"])
        context = self._w(CONTEXTS, CONTEXT_W)
        if context not in ok_ctx:
            rules.append("context-domain")
            context = self._w(ok_ctx, [CONTEXT_W[CONTEXTS.index(x)] for x in ok_ctx])
        if aspect != "general" and context != "any":
            rules.append("one-modifier")
            context = "any"
        return Slot(holder, concept, aspect, intent, context), rules

    def _is_label(self, concept, phrase):
        pref, alts = labels()[concept]
        return phrase == pref or phrase in alts

    def _can_use(self, concept, phrase, reserve=1):
        """Within the label cap; `reserve` > 1 keeps room for later statements of the case to reuse it."""
        return self.label_budget is None or self.label_budget >= reserve or not self._is_label(concept, phrase)

    def _take(self, concept, phrase):
        if self.label_budget is not None and self._is_label(concept, phrase):
            self.label_budget -= 1
        return phrase

    def _phrase(self, concept, avoid=None, reserve=1):
        pool = [p for p in self.lex.phrases(concept, self.split) if p != avoid and self._can_use(concept, p, reserve)]
        return self._take(concept, self.rng.choice(pool))

    def _next_phrase(self, concept, prev, always_new=False):
        """Rephrasing always takes another phrase of the concept; other same-concept revisions do so
        every other time (alternating per user from a seeded start, so exactly half up to one per user);
        otherwise they reuse prev, if the label budget allows."""
        if not always_new:
            self._flip = not self._flip
        new = always_new or self._flip
        if not new and prev in self.lex.phrases(concept, self.split) and self._can_use(concept, prev):
            return self._take(concept, prev)
        return self._phrase(concept, avoid=prev)

    # ---- statements
    def _render(self, slot: Slot, val: Value, phrase: str, avoid_tpl=None) -> tuple[str, str]:
        r, lex, s = self.rng, self.lex, self.split
        tpls = [t for t in lex.statement_templates(s, slot.intent, val.polarity) if t.id != avoid_tpl]
        t = r.choice(tpls)
        p = phrase
        if slot.aspect != "general":
            p = r.choice(lex.pool("aspect", slot.aspect, s)).replace("{P}", phrase)
        c = "" if slot.context == "any" else r.choice(lex.pool("context", slot.context, s))
        a = r.choice(lex.pool("strength", val.strength, s))
        text = (t.self if slot.holder == "self" else t.other)
        text = (text.replace("{H}", self.holder_phrase.get(slot.holder, "")).replace("{A}", a)
                .replace("{P}", p).replace("{C}", c))
        return text[0].upper() + text[1:], t.id

    def _stmt(self, slot, val, phrase, rtype, case_id, rules, avoid_tpl=None, pair_phrase=False) -> dict:
        text, tid = self._render(slot, val, phrase, avoid_tpl)
        self.dom_count[self.dom[slot.concept]] += 1
        return {"slot": slot, "value": val, "phrase": phrase, "revision_type": rtype, "case_id": case_id,
                "template_id": tid, "text": text, "uses_label": self._is_label(slot.concept, phrase),
                "rules": list(rules), "pair_phrase": pair_phrase}

    def _fresh(self, slot: Slot) -> bool:
        return slot.key not in self.used

    # ---- cases
    def _anchor(self, case_id, *, need_desc=False, aspect_general=False, concept=None, phrase=None,
                also_domain=None, rtype="anchor", reserve=1):
        for _ in range(200):
            c = concept or self._concept(need_desc)
            if c is None:
                return None
            slot, rules = self._slot(c, aspect_general=aspect_general, also_domain=also_domain)
            if self._fresh(slot):
                break
        else:
            return None
        self.used.add(slot.key)
        ph = self._take(c, phrase) if phrase else self._phrase(c, reserve=reserve)
        return self._stmt(slot, self._value(), ph, rtype, case_id, rules, pair_phrase=phrase is not None)

    def _merge_rev(self, prev: dict, rtype: str, case_id: str) -> dict:
        r, v = self.rng, prev["value"]
        if rtype == "reversal":
            val = self._value(polarity=OPP[v.polarity])
        elif rtype == "strength_change":
            val = Value(v.polarity, r.choice([x for x in STRENGTHS if x != v.strength]))
        else:
            val = v
        ph = self._next_phrase(prev["slot"].concept, prev["phrase"], always_new=(rtype == "rephrasing"))
        avoid = prev["template_id"] if rtype == "rephrasing" else None
        return self._stmt(prev["slot"], val, ph, rtype, case_id, prev["rules"], avoid_tpl=avoid)

    def _keep_slot(self, a: dict, rtype: str, variant: str | None):
        r, s = self.rng, a["slot"]
        if rtype == "narrower_exception":
            opts = [replace(s, concept=c) for c in self.desc[s.concept]]
            val = self._value(polarity=OPP[a["value"].polarity])
        elif rtype == "intent_shift":
            opts = [replace(s, intent=i) for i in INTENTS if i != s.intent]
            val = self._value()
        elif rtype == "context_dependent":
            ok_ctx = self.lex.plausible(self.dom[s.concept])[0]
            opts = [replace(s, context=x) for x in ok_ctx if x != s.context]
            val = self._value()
        elif variant == "holder":
            opts = [replace(s, holder=h) for h in HOLDERS if h != s.holder]
            val = self._value()
        else:  # concept distractor: the pair's other concept
            opts = [replace(s, concept=variant)]
            val = self._value()
        opts = [x for x in opts if self._fresh(x)]
        if not opts:
            return None
        slot = r.choice(opts)
        self.used.add(slot.key)
        return slot, val

    def build(self) -> tuple[list[dict], list[dict]]:
        r = self.rng
        plan = ["single", "single"]
        left = self.n_pref - 2
        while left > 0:
            if left == 1:
                t = "single"
            else:
                fam = self._w(FAMILIES, FAMILY_W)
                t = r.choice(MERGE) if fam == "same_key" else r.choice(KEEP_BOTH) if fam == "keep_both" else "single"
            n = 1 if t == "single" else 2
            if t in MERGE and left >= 3 and r.random() < SECOND_REVISION:
                n = 3
            plan.append(t if n < 3 else t + "+")
            left -= n
        # concept distractors are drawn first, so their domains count towards the user's 3-5
        pairs: dict[int, tuple[str, str, str, str]] = {}
        required: set[str] = set()
        all_pairs = self.lex.distractors(self.split)
        for i, t in enumerate(plan):
            if t == "distractor" and r.random() < 0.5:
                p = r.choice(all_pairs)
                need = required | {self.dom[p[0]], self.dom[p[2]]}
                if len(need) <= N_DOMAINS[1]:
                    pairs[i], required = p, need
        self._set_domains(required)
        cases = []
        for k, t in enumerate(plan):
            cid = f"{self.prefix}-c{k:02d}"
            case = self._case(t, cid, pairs.get(k))
            if case is None:  # no free slot for this case type: the same number of singles instead
                case = self._case_fallback(t, cid)
            cases.append(case)
        return self._timeline(cases)

    def _case_fallback(self, t, cid):
        n = 3 if t.endswith("+") else (1 if t == "single" else 2)
        out = []
        for i in range(n):
            st = self._anchor(cid, rtype="single")
            if st is None:
                raise RuntimeError(f"{self.prefix}: no free slot left")
            st["case_id"] = f"{cid}{'abc'[i]}"
            out.append([st])
        return out

    def _case(self, t: str, cid: str, pair=None):
        r = self.rng
        chain = t.endswith("+")
        t = t.rstrip("+")
        if t == "single":
            st = self._anchor(cid, rtype="single")
            return None if st is None else [st]
        if t in MERGE:
            a = self._anchor(cid, reserve=3 if chain else 2)
            if a is None:
                return None
            rev = self._merge_rev(a, t, cid)
            out = [a, rev]
            if chain:
                out.append(self._merge_rev(rev, r.choice(MERGE), cid))
            return out
        variant = None
        if t == "distractor":
            if pair and self._can_use(pair[0], pair[1]) and self._can_use(pair[2], pair[3]):
                variant = pair[2]
                a = self._anchor(cid, concept=pair[0], phrase=pair[1], aspect_general=True,
                                 also_domain=self.dom[pair[2]])
            else:
                variant = "holder"
                a = self._anchor(cid, reserve=2)
        elif t == "narrower_exception":
            a = self._anchor(cid, need_desc=True)
        else:
            a = self._anchor(cid, aspect_general=t in ("intent_shift", "context_dependent"), reserve=2)
        if a is None:
            return None
        got = self._keep_slot(a, t, variant)
        if got is None:
            return None
        slot, val = got
        pair_phrase = False
        if t == "narrower_exception":
            ph = self._phrase(slot.concept)
        elif t == "distractor" and variant != "holder":
            ph, pair_phrase = self._take(slot.concept, pair[3]), True
        else:  # same concept: another phrase of it half the time, as for same-key revisions
            ph = self._next_phrase(slot.concept, a["phrase"])
        rev = self._stmt(slot, val, ph, t, cid, a["rules"], pair_phrase=pair_phrase)
        rev["distractor_kind"] = None if t != "distractor" else ("holder" if variant == "holder" else "concept")
        return [a, rev]

    # ---- timeline, gold state, probes
    def _timeline(self, cases):
        r = self.rng
        flat = []
        for c in cases:
            if isinstance(c[0], list):  # fallback: several singles
                flat.extend(c)
            else:
                flat.append(c)
        queues = [list(c) for c in flat]
        small = r.sample(self.lex.smalltalk(self.split), self.n_small)
        queues += [[{"smalltalk": s}] for s in small]
        n_turns = sum(len(q) for q in queues)
        start = START + timedelta(days=r.randint(0, 30))
        days = sorted(r.sample(range(365), n_turns))
        times = []
        for d in days:
            times.append(start + timedelta(days=d, hours=r.randint(8, 22), minutes=r.randint(0, 59)))
        order = []
        while any(queues):
            live = [q for q in queues if q]
            q = r.choices(live, [len(x) for x in live])[0]
            order.append(q.pop(0))
        turns, anchors = [], {}
        for i, (item, when) in enumerate(zip(order, times)):
            sid = f"{self.prefix}-t{i:02d}"
            base = {"uid": self.prefix, "sid": sid, "date": when.isoformat(timespec="minutes")}
            if "smalltalk" in item:
                turns.append({**base, "text": item["smalltalk"], "is_preference": False, "case_id": None,
                              "revision_type": None, "anchor_sid": None, "prev_sid": None, "gold": None,
                              "gold_key": None, "domain": None, "phrase": None, "template_id": None,
                              "uses_label": None, "distractor_kind": None, "rules": None,
                              "pair_phrase": None})
                continue
            cid = item["case_id"]
            anchor = anchors.get(cid)
            prev = anchors.get(("prev", cid))
            anchors.setdefault(cid, sid)
            anchors[("prev", cid)] = sid
            slot, val = item["slot"], item["value"]
            turns.append({**base, "text": item["text"], "is_preference": True, "case_id": cid,
                          "revision_type": item["revision_type"], "anchor_sid": anchor, "prev_sid": prev,
                          "gold": {**slot.as_dict(), "polarity": val.polarity, "strength": float(val.strength)},
                          "gold_key": slot.key, "domain": domain_of(slot.concept), "phrase": item["phrase"],
                          "template_id": item["template_id"], "uses_label": item["uses_label"],
                          "distractor_kind": item.get("distractor_kind"), "rules": item["rules"],
                          "pair_phrase": item["pair_phrase"]})
        return turns, self._probes(turns, times[-1])

    def _probes(self, turns, last):
        r, lex, s = self.rng, self.lex, self.split
        state = gold_state(turns)
        by_case: dict[str, list[dict]] = {}
        for t in turns:
            if t["is_preference"]:
                by_case.setdefault(t["case_id"], []).append(t)
        asked = (last + timedelta(days=1)).isoformat(timespec="minutes")
        pair_phrase = {t["gold_key"]: t["phrase"] for t in turns if t["is_preference"] and t["pair_phrase"]}
        probes = []
        for cid in sorted(by_case):
            sts = by_case[cid]
            ctype = sts[1]["revision_type"] if len(sts) > 1 else sts[0]["revision_type"]
            if ctype == "single":
                targets = [("unrevised", "single", sts[0]["gold_key"])]
            elif ctype in MERGE:
                targets = [("revised", "slot", sts[0]["gold_key"])]
            else:
                targets = [("keep-both", "anchor", sts[0]["gold_key"]), ("keep-both", "new", sts[-1]["gold_key"])]
            for fam, role, key in targets:
                slot = Slot(*key.split("|"))
                tpl = r.choice(lex.probe_templates(s, slot.intent))
                # any phrase of the concept (all name it); a distractor-pair slot keeps its pair phrase
                phrase = pair_phrase.get(key) or r.choice(lex.phrases(slot.concept, s))
                p = phrase if slot.aspect == "general" else r.choice(lex.pool("aspect", slot.aspect, s)).replace("{P}", phrase)
                c = "" if slot.context == "any" else r.choice(lex.pool("context", slot.context, s))
                q = (tpl.self if slot.holder == "self" else tpl.other)
                q = q.replace("{H}", self.holder_phrase.get(slot.holder, "")).replace("{P}", p).replace("{C}", c)
                q = q[0].upper() + q[1:]
                st = state[key]
                comps = []
                for k2 in sorted(state):
                    o2 = Slot(*k2.split("|"))
                    if k2 != key and o2.concept == slot.concept and o2.aspect == slot.aspect:
                        comps.append({"key": k2, "slot": o2.as_dict(), "current": state[k2]["current"],
                                      "sids": [x["sid"] for x in state[k2]["superseded"]] + [state[k2]["current"]["sid"]]})
                probes.append({
                    "pid": f"{self.prefix}-p{len(probes):02d}", "uid": self.prefix, "family": fam, "role": role,
                    "case_id": cid, "case_type": ctype, "key": key,
                    "slot": slot.as_dict(), "question": q, "phrase": phrase, "template_id": tpl.id,
                    "uses_label": self._is_label(slot.concept, phrase), "asked_at": asked,
                    "current": st["current"], "superseded": st["superseded"], "competitors": comps,
                })
        return probes


def gold_state(turns: list[dict]) -> dict[str, dict]:
    """key -> {current: {sid, polarity, strength, valid_from}, superseded: [... + valid_to]}, from gold keys only."""
    per: dict[str, list[dict]] = {}
    for t in sorted((t for t in turns if t["is_preference"]), key=lambda t: (t["date"], t["sid"])):
        per.setdefault(t["gold_key"], []).append(t)
    out = {}
    for k, ts in per.items():
        vals = [{"sid": t["sid"], "polarity": t["gold"]["polarity"], "strength": t["gold"]["strength"],
                 "valid_from": t["date"]} for t in ts]
        sup = [{**v, "valid_to": ts[i + 1]["date"], "superseded_by": ts[i + 1]["sid"]} for i, v in enumerate(vals[:-1])]
        out[k] = {"current": vals[-1], "superseded": sup}
    return out


def generate_user(split: str, uid: int, lex: Lexicon | None = None) -> tuple[list[dict], list[dict]]:
    return _User(lex or load(), split, SEEDS[split], uid).build()


def generate_split(split: str, n_users: int | None = None, *, lex: Lexicon | None = None,
                   prereg_check=require_prereg) -> tuple[list[dict], list[dict]]:
    if split == "test":
        prereg_check()
    lex = lex or load()
    turns, probes = [], []
    for uid in range(n_users if n_users is not None else N_USERS[split]):
        t, p = generate_user(split, uid, lex)
        turns += t
        probes += p
    return turns, probes


def dumps_jsonl(rows: list[dict]) -> bytes:
    return "".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in rows).encode()
