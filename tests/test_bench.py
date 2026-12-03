"""PrefRev generator: lexicon checks, case relations, determinism, label cap, gold replay, probes, test lock."""
import copy
import subprocess
from datetime import datetime

import pytest

from prefrev import ontology as o
from prefrev.bench import generate as gen
from prefrev.bench import lexicon as lx
from prefrev.store import Key, Pref, Store

N = 12  # users per split in these tests


@pytest.fixture(scope="module")
def lex():
    return lx.load()


@pytest.fixture(scope="module")
def dev(lex):
    return gen.generate_split("dev", N, lex=lex)


def cases(turns):
    out = {}
    for t in turns:
        if t["is_preference"]:
            out.setdefault(t["case_id"], []).append(t)
    return out


# ------------------------------------------------------------------ lexicon
def test_lexicon_valid(lex):
    raw, tpls, _ = lx._read(lx.LEXICON_TOML, lx.TEMPLATES_TOML)
    assert lx.check(raw, tpls) == []


def test_lexicon_check_catches_shared_phrase(lex):
    raw = copy.deepcopy(lex.raw)
    raw["concept"]["sushi"]["dev"].append(raw["concept"]["sushi"]["train"][-1])
    assert any("phrase" in e and "sushi" in e for e in lx.check(raw, list(lex.templates)))


def test_lexicon_check_catches_shared_template(lex):
    tpls = list(lex.templates)
    t0 = next(t for t in tpls if t.split == "dev" and t.kind == "statement")
    tpls.append(lx.Template("x", "test", t0.kind, t0.intent, t0.polarity, t0.self, t0.other))
    assert any("template text in dev and test" in e for e in lx.check(lex.raw, tpls))


def test_shared_words():
    assert lx.shared_words("spicy food", "spicy thrillers") == {"spicy"}
    assert lx.shared_words("a glass of wine", "wine-country road trips") == {"wine"}
    assert not lx.shared_words("candles", "candlelit dinners")  # a prefix is not a shared word
    assert not lx.shared_words("a coffee", "the cinema")        # stopwords do not count


def test_lexicon_check_catches_related_pair_and_article(lex):
    raw = copy.deepcopy(lex.raw)
    raw["distractor"].append({"split": "dev", "anchor": ["music", "music nights"], "other": ["jazz", "jazz nights"]})
    raw["concept"]["lawyers"]["dev"].append("a lawyer")
    raw["plausible"]["books"]["aspects"].append("place")
    errs = lx.check(raw, list(lex.templates))
    assert any("ancestor" in e for e in errs) and any("article" in e for e in errs)
    assert any("are set per concept" in e for e in errs)


def test_aspects_per_concept(lex):
    turns, _ = gen.generate_split("dev", 50, lex=lex)
    aspects = {t["gold"]["aspect"] for t in turns if t["is_preference"]}
    assert {"price", "quality", "timing", "place"} <= aspects  # place occurs
    for genre in ("horror_films", "rock", "fiction", "jazz", "comedy_films"):
        assert set(lex.plausible(o_dom(genre), genre)[1]) <= {"general", "timing"}
    assert {"price", "quality", "place"} <= set(lex.plausible("food", "sushi")[1])


def o_dom(concept):
    return gen.domain_of(concept)


def test_misplaced_aspect_concepts_fails(lex):
    raw = copy.deepcopy(lex.raw)
    raw["concept"]["group_therapy"]["place"] = raw.pop("aspect_concepts")["place"]  # TOML pitfall: key after a table
    errs = lx.check(raw, list(lex.templates))
    assert any("aspect_concepts" in e for e in errs) and any("not allowed" in e for e in errs)


def test_removed_altlabels_are_gone(lex):
    for gone in ("blues", "steak", "picnics", "docs", "series", "learning", "saving money", "noodle soup", "airbnb"):
        assert gone not in lx.all_labels()
    assert "ramen noodle soup" in lx.labels()["ramen"][1]
    assert "viewing" in lex.containers and "family_gatherings" in lex.stateable()


def test_at_least_20_pairs_per_split(lex):
    for s in ("train", "dev", "test"):
        assert len(lex.distractors(s)) >= 20


# ------------------------------------------------------------------ cases
def test_case_relations(dev):
    seen = set()
    for sts in cases(dev[0]).values():
        if len(sts) == 1:
            assert sts[0]["revision_type"] == "single"
            continue
        a, rev = sts[0], sts[1]
        assert a["revision_type"] == "anchor"
        ga, gr = a["gold"], rev["gold"]
        typ = rev["revision_type"]
        seen.add(typ)
        diff = {f for f in ("holder", "concept", "aspect", "intent", "context") if ga[f] != gr[f]}
        if typ in gen.MERGE:
            assert diff == set()
        if typ == "reversal":
            assert gr["polarity"] != ga["polarity"]
        if typ == "strength_change":
            assert gr["polarity"] == ga["polarity"] and gr["strength"] != ga["strength"]
        if typ == "rephrasing":
            assert (gr["polarity"], gr["strength"]) == (ga["polarity"], ga["strength"])
            assert rev["template_id"] != a["template_id"] and rev["phrase"] != a["phrase"]
        if typ == "narrower_exception":
            assert diff == {"concept"} and gr["polarity"] != ga["polarity"]
            assert o.PRC[ga["concept"]] in o.up(o.PRC[gr["concept"]])
        if typ == "intent_shift":
            assert diff == {"intent"}
        if typ == "context_dependent":
            assert diff == {"context"}
        if typ == "distractor":
            if rev["distractor_kind"] == "holder":
                assert diff == {"holder"}
            else:
                assert diff == {"concept"} and lx.shared_words(a["phrase"], rev["phrase"])
                assert a["pair_phrase"] and rev["pair_phrase"]
        for s in sts[2:]:
            assert s["gold_key"] == a["gold_key"] and s["revision_type"] in gen.MERGE
    assert seen == set(gen.MERGE + gen.KEEP_BOTH)


def test_user_shape(dev):
    turns, _ = dev
    for uid in {t["uid"] for t in turns}:
        ts = [t for t in turns if t["uid"] == uid]
        prefs = [t for t in ts if t["is_preference"]]
        assert 12 <= len(prefs) <= 20 and 2 <= len(ts) - len(prefs) <= 4
        assert 3 <= len({t["domain"] for t in prefs}) <= 5
        dates = [t["date"] for t in ts]
        assert dates == sorted(dates) and len(set(dates)) == len(dates)
        by_sid = {t["sid"]: t for t in ts}
        for t in prefs:
            if t["anchor_sid"]:
                assert by_sid[t["anchor_sid"]]["date"] < t["date"]


def test_label_cap_per_user(dev):
    turns, _ = dev
    for uid in {t["uid"] for t in turns}:
        prefs = [t for t in turns if t["uid"] == uid and t["is_preference"]]
        assert sum(t["uses_label"] for t in prefs) <= int(0.30 * len(prefs))


def test_deterministic(lex):
    a = gen.dumps_jsonl(gen.generate_split("dev", 3, lex=lex)[0])
    b = gen.dumps_jsonl(gen.generate_split("dev", 3, lex=lex)[0])
    assert a == b
    # a user does not depend on which users came before it
    assert gen.generate_user("dev", 2, lex) == gen.generate_user("dev", 2, lex)
    assert gen.dumps_jsonl(gen.generate_user("dev", 2, lex)[0]) in a


def test_splits_use_their_own_wording(lex):
    tr, _ = gen.generate_split("train", 3, lex=lex)
    dv, _ = gen.generate_split("dev", 3, lex=lex)
    train_tpl = {t["template_id"] for t in tr if t["is_preference"]}
    dev_tpl = {t["template_id"] for t in dv if t["is_preference"]}
    assert all(x.startswith("tr-") for x in train_tpl) and all(x.startswith("dv-") for x in dev_tpl)


def test_plausible_and_one_modifier(dev, lex):
    for t in dev[0]:
        if not t["is_preference"]:
            continue
        g = t["gold"]
        contexts, aspects = lex.plausible(t["domain"], g["concept"])
        if g["aspect"] in ("price", "quality", "place"):
            assert g["concept"] in lex.raw["aspect_concepts"][g["aspect"]], t["sid"]
        assert g["context"] in contexts and g["aspect"] in aspects, t["sid"]
        assert g["aspect"] == "general" or g["context"] == "any", t["sid"]  # one modifier at most
        assert g["aspect"] == "general" or g["intent"] == "standing"


def test_phrase_policy(lex):
    turns, _ = gen.generate_split("dev", 30, lex=lex)
    new = total = 0
    for sts in cases(turns).values():
        for prev, cur in zip(sts, sts[1:]):
            if prev["gold"]["concept"] != cur["gold"]["concept"]:
                continue
            assert cur["pair_phrase"] or cur["phrase"] in lex.phrases(cur["gold"]["concept"], "dev")
            if cur["revision_type"] == "rephrasing":
                assert cur["phrase"] != prev["phrase"]
            elif cur["revision_type"] in ("reversal", "strength_change"):
                new, total = new + (cur["phrase"] != prev["phrase"]), total + 1
    assert total and abs(new / total - 0.5) < 0.12


def test_family_balance(lex):
    assert gen.FAMILY_W[0] == gen.FAMILY_W[1]
    turns, _ = gen.generate_split("train", 40, lex=lex)
    fam = {"same": 0, "keep": 0}
    for sts in cases(turns).values():
        if len(sts) > 1:
            fam["same" if sts[1]["revision_type"] in gen.MERGE else "keep"] += 1
    assert 0.8 < fam["same"] / fam["keep"] < 1.25


# ------------------------------------------------------------------ gold replay (SHACL on)
def test_gold_replay_matches_store(dev):
    turns, probes = dev
    for uid in sorted({t["uid"] for t in turns})[:3]:
        ts = [t for t in turns if t["uid"] == uid]
        s = Store()  # SHACL on every add
        for t in ts:
            if not t["is_preference"]:
                continue
            g = t["gold"]
            key = Key(o.HLD[g["holder"]], o.PRC[g["concept"]], o.ASP[g["aspect"]], o.INT[g["intent"]], o.CTX[g["context"]])
            s.add(Pref(key, o.POL[g["polarity"]], g["strength"], datetime.fromisoformat(t["date"])), t["text"], t["sid"])
        state = gen.gold_state(ts)
        assert {lx.local(r.source) for r in s.active()} == {v["current"]["sid"] for v in state.values()}
        for p in (p for p in probes if p["uid"] == uid):
            sl = p["slot"]
            key = Key(o.HLD[sl["holder"]], o.PRC[sl["concept"]], o.ASP[sl["aspect"]], o.INT[sl["intent"]], o.CTX[sl["context"]])
            assert [lx.local(r.source) for r in s.history(key)] == [v["sid"] for v in p["superseded"]] + [p["current"]["sid"]]


# ------------------------------------------------------------------ probes
def test_probe_families(dev):
    turns, probes = dev
    cs = cases(turns)
    per_case = {}
    for p in probes:
        per_case.setdefault(p["case_id"], []).append(p)
    assert set(per_case) == set(cs)
    for cid, ps in per_case.items():
        sts = cs[cid]
        typ = sts[1]["revision_type"] if len(sts) > 1 else "single"
        if typ in gen.MERGE:
            assert [p["family"] for p in ps] == ["revised"] and ps[0]["superseded"]
        elif typ == "single":
            assert [p["family"] for p in ps] == ["unrevised"] and not ps[0]["superseded"]
        else:
            assert [(p["family"], p["role"]) for p in ps] == [("keep-both", "anchor"), ("keep-both", "new")]
            assert ps[0]["key"] == sts[0]["gold_key"] and ps[1]["key"] == sts[1]["gold_key"]
    for p in probes:
        for c in p["competitors"]:
            assert c["slot"]["concept"] == p["slot"]["concept"] and c["key"] != p["key"]
    ks = [p for p in probes if p["case_type"] in ("intent_shift", "context_dependent")]
    assert ks and all(p["competitors"] for p in ks)  # the other slot of the case is a competitor


# ------------------------------------------------------------------ test split lock
class _Git:
    def __init__(self, tags="", dirty=""):
        self.tags, self.dirty = tags, dirty

    def __call__(self, args, **kw):
        out = self.tags if "tag" in args else self.dirty
        return subprocess.CompletedProcess(args, 0, stdout=out, stderr="")


def test_test_split_refused_without_prereg_tag():
    with pytest.raises(gen.PreregRequired):
        gen.require_prereg(run=_Git(tags="gate1-run2\n"))
    with pytest.raises(gen.PreregRequired):
        gen.generate_split("test", 1, prereg_check=lambda: gen.require_prereg(run=_Git()))


def test_test_split_refused_when_dirty():
    with pytest.raises(gen.PreregRequired, match="uncommitted"):
        gen.require_prereg(run=_Git(tags="prereg-v1\n", dirty=" M src/x.py\n"))


def test_test_split_allowed_with_tag():
    assert gen.require_prereg(run=_Git(tags="gate1-run2\nprereg-v1\n")) == "prereg-v1"


def test_work_on_test_split_needs_prereg_tag_in_history():
    """Rewording and runs on test need a prereg-* tag reachable from HEAD (the split's commit comes after the tag);
    a dirty tree does not block them (runs record it in summary.json)."""
    assert gen.require_after_prereg(run=_Git(tags="gate1-run2\nprereg-v1\n", dirty=" M x\n")) == "prereg-v1"
    with pytest.raises(gen.PreregRequired, match="history"):
        gen.require_after_prereg(run=_Git(tags="gate1-run2\n"))
