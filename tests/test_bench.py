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


def test_shares_word():
    assert lx.shares_word("candles", "candlelit dinners")
    assert lx.shares_word("a glass of wine", "wine-country road trips")
    assert not lx.shares_word("swipe apps", "learning platforms")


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
            assert diff == set() and rev["phrase"] == a["phrase"]
        if typ == "reversal":
            assert gr["polarity"] != ga["polarity"]
        if typ == "strength_change":
            assert gr["polarity"] == ga["polarity"] and gr["strength"] != ga["strength"]
        if typ == "rephrasing":
            assert (gr["polarity"], gr["strength"]) == (ga["polarity"], ga["strength"])
            assert rev["template_id"] != a["template_id"]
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
                assert diff == {"concept"} and lx.shares_word(a["phrase"], rev["phrase"])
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
