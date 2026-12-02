"""Load and check the reviewed wording files (lexicon.toml, templates.toml).

`check()` returns a list of problems (empty when the files are valid); `load()` raises on any.
"""
from __future__ import annotations

import hashlib
import re
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from rdflib.namespace import SKOS

from prefrev import ontology as o

HERE = Path(__file__).resolve().parent
LEXICON_TOML = HERE / "lexicon.toml"
TEMPLATES_TOML = HERE / "templates.toml"
SPLITS = ("train", "dev", "test")
INTENTS = ("standing", "past", "plan")
POLARITIES = ("likes", "dislikes")
MIN_EXTRAS = 3
MIN_PAIRS = 20
CONTEXTS = ("home", "work", "travel", "social")          # besides "any", always allowed
ASPECTS = ("price", "quality", "timing", "place")       # besides "general", always allowed
STOPWORDS = frozenset("a an the of with my and on in to for at by from".split())


@dataclass(frozen=True)
class Template:
    id: str
    split: str
    kind: str          # statement | probe
    intent: str
    polarity: str | None
    self: str
    other: str


@dataclass(frozen=True)
class Lexicon:
    raw: dict
    templates: tuple[Template, ...]
    sha256: dict[str, str]

    @property
    def containers(self) -> frozenset[str]:
        return frozenset(self.raw["containers"])

    def stateable(self) -> list[str]:
        return sorted(self.raw["concept"])

    def phrases(self, concept: str, split: str) -> list[str]:
        return list(self.raw["concept"][concept][split])

    def pool(self, table: str, name: str, split: str) -> list[str]:
        return list(self.raw[table][name][split])

    def smalltalk(self, split: str) -> list[str]:
        return list(self.raw["smalltalk"][split])

    def plausible(self, domain: str, concept: str | None = None) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """(contexts, aspects) allowed in the domain, each including "any" / "general". With a concept,
        price, quality and place are added when [aspect_concepts] lists the concept."""
        p = self.raw["plausible"][domain]
        aspects = ("general", *p["aspects"])
        if concept is not None:
            aspects += tuple(a for a in ("price", "quality", "place") if concept in self.raw["aspect_concepts"][a])
        return ("any", *p["contexts"]), aspects

    def distractors(self, split: str) -> list[tuple[str, str, str, str]]:
        return [(*d["anchor"], *d["other"]) for d in self.raw.get("distractor", []) if d["split"] == split]

    def statement_templates(self, split: str, intent: str, polarity: str) -> list[Template]:
        return [t for t in self.templates if t.split == split and t.kind == "statement"
                and t.intent == intent and t.polarity == polarity]

    def probe_templates(self, split: str, intent: str) -> list[Template]:
        return [t for t in self.templates if t.split == split and t.kind == "probe" and t.intent == intent]


def local(iri) -> str:
    return str(iri).rsplit("/", 1)[1]


@lru_cache(maxsize=1)
def labels() -> dict[str, tuple[str, frozenset[str]]]:
    """concept id -> (prefLabel, altLabels), lower case."""
    g = o._ontology()
    return {local(c): (o.label(c).lower(), frozenset(str(a).lower() for a in g.objects(c, SKOS.altLabel)))
            for c in o.concepts()}


@lru_cache(maxsize=1)
def all_labels() -> frozenset[str]:
    return frozenset(x for p, alts in labels().values() for x in (p, *alts))


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def shared_words(a: str, b: str) -> set[str]:
    """Whole words (not stopwords) the two phrases have in common."""
    return (set(tokens(a)) & set(tokens(b))) - STOPWORDS


def _read(lex_path: Path, tpl_path: Path) -> tuple[dict, list[Template], dict[str, str]]:
    lb, tb = lex_path.read_bytes(), tpl_path.read_bytes()
    raw = tomllib.loads(lb.decode())
    traw = tomllib.loads(tb.decode())
    tpls = [Template(t["id"], t["split"], t["kind"], t["intent"], t.get("polarity"), t["self"], t["other"])
            for t in traw["t"]]
    sha = {lex_path.name: hashlib.sha256(lb).hexdigest(), tpl_path.name: hashlib.sha256(tb).hexdigest()}
    return raw, tpls, sha


def check(raw: dict, templates: list[Template]) -> list[str]:
    errs: list[str] = []
    lab = labels()
    concepts = raw.get("concept", {})
    containers = set(raw.get("containers", []))
    if unknown := (set(concepts) | containers) - set(lab):
        errs.append(f"unknown concepts: {sorted(unknown)}")
    if both := set(concepts) & containers:
        errs.append(f"concepts both stateable and container: {sorted(both)}")
    if missing := set(lab) - set(concepts) - containers:
        errs.append(f"concepts neither stateable nor container: {sorted(missing)}")

    # concept phrases: owner uniqueness, label placement, sizes
    owner: dict[str, tuple[str, str]] = {}
    for c, pools in concepts.items():
        pref, alts = lab.get(c, ("", frozenset()))
        own_labels = {pref, *alts}
        for s in SPLITS:
            ps = pools.get(s, [])
            if len(ps) != len(set(ps)):
                errs.append(f"{c}/{s}: duplicate phrase")
            for p in ps:
                if p != p.lower() or p != p.strip():
                    errs.append(f"{c}/{s}: phrase not lower case / stripped: {p!r}")
                if p in owner and owner[p] != (c, s):
                    errs.append(f"phrase {p!r} in {owner[p]} and {(c, s)}")
                owner.setdefault(p, (c, s))
                if p.startswith(("a ", "an ")):
                    errs.append(f"{c}/{s}: {p!r} starts with an article (name the concept, not one item)")
                if p in all_labels() and p not in own_labels:
                    errs.append(f"{c}/{s}: {p!r} is another concept's label")
            n_lab = sum(p in own_labels for p in ps)
            if len(ps) - n_lab < MIN_EXTRAS:
                errs.append(f"{c}/{s}: {len(ps) - n_lab} non-label phrases < {MIN_EXTRAS}")
            if s != "train" and n_lab > 1:
                errs.append(f"{c}/{s}: {n_lab} labels, at most 1 allowed")
        placed = [p for s in SPLITS for p in pools.get(s, []) if p in own_labels]
        if set(placed) != own_labels:
            errs.append(f"{c}: labels not placed: {sorted(own_labels - set(placed))}")
        if pref not in pools.get("train", []):
            errs.append(f"{c}: prefLabel {pref!r} not in train")

    # other pools: disjoint across splits and names
    for table in ("holder", "context", "aspect", "strength"):
        seen: dict[str, tuple[str, str]] = {}
        for name, pools in raw.get(table, {}).items():
            for s in SPLITS:
                ps = pools.get(s, [])
                if len(ps) < 2:
                    errs.append(f"{table}.{name}/{s}: fewer than 2 wordings")
                for p in ps:
                    if p in seen:
                        errs.append(f"{table}: {p!r} in {seen[p]} and {(name, s)}")
                    seen[p] = (name, s)
                    if table == "aspect" and "{P}" not in p:
                        errs.append(f"aspect {name}/{s}: {p!r} lacks {{P}}")
    st_seen: dict[str, str] = {}
    for s in SPLITS:
        for p in raw.get("smalltalk", {}).get(s, []):
            if p in st_seen:
                errs.append(f"smalltalk {p!r} in {st_seen[p]} and {s}")
            st_seen[p] = s

    # distractor pairs: own wording, disjoint across splits, a shared whole word, unrelated concepts
    pair_seen: dict[str, tuple[str, str]] = {}
    for d in raw.get("distractor", []):
        s = d["split"]
        (ac, ap), (oc, op) = d["anchor"], d["other"]
        if ac not in concepts or oc not in concepts:
            errs.append(f"distractor {d}: concept not stateable")
            continue
        if ac == oc or o.PRC[ac] in o.up(o.PRC[oc]) or o.PRC[oc] in o.up(o.PRC[ac]):
            errs.append(f"distractor {d}: same concept or ancestor/descendant")
        if ap.startswith(("a ", "an ")) or op.startswith(("a ", "an ")):
            errs.append(f"distractor {d}: phrase starts with an article")
        if not shared_words(ap, op):
            errs.append(f"distractor {d}: phrases share no whole word")
        for c, p in ((ac, ap), (oc, op)):
            if p in pair_seen and pair_seen[p] != (c, s):
                errs.append(f"distractor phrase {p!r} in {pair_seen[p]} and {(c, s)}")
            pair_seen.setdefault(p, (c, s))
            if p in owner and owner[p] != (c, s):
                errs.append(f"distractor phrase {p!r} ({c}/{s}) is a pool phrase of {owner[p]}")
            if p in all_labels() and p not in {lab[c][0], *lab[c][1]}:
                errs.append(f"distractor phrase {p!r} is another concept's label")
    for s in SPLITS:
        n = sum(d["split"] == s for d in raw.get("distractor", []))
        if n < MIN_PAIRS:
            errs.append(f"distractor/{s}: {n} pairs < {MIN_PAIRS}")

    # plausible contexts / aspects per domain
    doms = {local(t) for c in concepts for t in o.tops(o.PRC[c])}
    pl = raw.get("plausible", {})
    if set(pl) != doms:
        errs.append(f"plausible: domains {sorted(set(pl) ^ doms)} missing or unknown")
    ac = raw.get("aspect_concepts")
    if not isinstance(ac, dict) or set(ac) != {"price", "quality", "place"}:
        errs.append("aspect_concepts: top-level table with price, quality and place lists is required")
    else:
        for a, cs in ac.items():
            if not cs or set(cs) - set(concepts):
                errs.append(f"aspect_concepts.{a}: empty, or lists unknown or container concepts")
    for c, pools in concepts.items():
        if set(pools) != set(SPLITS):
            errs.append(f"concept.{c}: keys {sorted(set(pools) - set(SPLITS))} not allowed (misplaced top-level key?)")
    for dname, v in pl.items():
        if set(v.get("aspects", [])) - {"timing"}:
            errs.append(f"plausible.{dname}: price, quality and place are set per concept ([aspect_concepts])")
        if set(v.get("contexts", [])) - set(CONTEXTS):
            errs.append(f"plausible.{dname}: unknown contexts")
        if set(v.get("aspects", [])) - set(ASPECTS):
            errs.append(f"plausible.{dname}: unknown aspects")

    # templates
    ids, text_split = set(), {}
    for t in templates:
        if t.id in ids:
            errs.append(f"template id {t.id} repeated")
        ids.add(t.id)
        for txt in (t.self, t.other):
            if txt in text_split and text_split[txt] != t.split:
                errs.append(f"template text in {text_split[txt]} and {t.split}: {txt!r}")
            text_split[txt] = t.split
            need = ["{P}", "{C}"] + (["{A}"] if t.kind == "statement" else [])
            for slot in need:
                if txt.count(slot) != 1:
                    errs.append(f"template {t.id}: {slot} count != 1 in {txt!r}")
        if "{H}" not in t.other or "{H}" in t.self:
            errs.append(f"template {t.id}: {{H}} must be in other only")
    for s in SPLITS:
        for i in INTENTS:
            for pol in POLARITIES:
                n = sum(t.split == s and t.kind == "statement" and t.intent == i and t.polarity == pol
                        for t in templates)
                if n < 2:
                    errs.append(f"templates {s}/{i}/{pol}: {n} < 2")
            if not any(t.split == s and t.kind == "probe" and t.intent == i for t in templates):
                errs.append(f"templates {s}/probe/{i}: none")
    return errs


@lru_cache(maxsize=1)
def load() -> Lexicon:
    raw, tpls, sha = _read(LEXICON_TOML, TEMPLATES_TOML)
    errs = check(raw, tpls)
    if errs:
        raise ValueError("lexicon check failed:\n" + "\n".join(errs))
    return Lexicon(raw, tuple(tpls), sha)
