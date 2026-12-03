"""Rewording pass (card §4): acceptance checks and the rewrite loop, with scripted fake models only."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from prefrev.ask import RunStats
from prefrev.bench import reword as rw
from prefrev.bench.io import OUT
from prefrev.bench.lexicon import load
from prefrev.llm import FakeModel, TransportError
from prefrev.recorder import Recorder

ROOT = Path(__file__).resolve().parents[1]


def _after_prereg() -> bool:
    """True once a prereg-* tag is in HEAD's history: the test split may then be reworded, so the refusal checks
    below no longer apply (the guard itself is unit-tested in test_bench.py)."""
    from prefrev.bench.generate import PreregRequired, require_after_prereg
    try:
        require_after_prereg()
        return True
    except PreregRequired:
        return False


AFTER_PREREG = _after_prereg()
LEX = load()


def stmt(text, phrase, holder="self", intent="standing", polarity="likes", strength=0.7, context="any",
         aspect="general", concept="sushi", sid="dev-u000-t00"):
    return {"sid": sid, "text": text, "phrase": phrase, "is_preference": True, "revision_type": "single",
            "gold": {"holder": holder, "concept": concept, "aspect": aspect, "intent": intent, "context": context,
                     "polarity": polarity, "strength": strength}}


# dev pools: holder friend "my pal", strength 0.7 "definitely", context social "among friends"
BASE = stmt("My pal definitely enjoys sushi rolls among friends.", "sushi rolls", holder="friend", context="social")


def failed(rewrite, s=BASE, split="dev"):
    return rw.check(rewrite, s["text"], rw.spans(s, LEX, split))


def test_spans_recovered_from_pools():
    sp = rw.spans(BASE, LEX, "dev")
    assert (sp.phrase, sp.holder, sp.strength, sp.context, sp.aspect) == ("sushi rolls", "my pal", "definitely",
                                                                          "among friends", None)
    assert sp.keep() == ["my pal", "definitely", "sushi rolls", "among friends"]     # qwen prompt, unchanged
    assert sp.must_keep() == ["my pal", "definitely", "sushi rolls"]                 # agent rewriter: no context


@pytest.mark.parametrize("split", ["train", "dev"])
def test_every_template_statement_passes_unchanged(split):
    rows = [json.loads(l) for l in (OUT / split / "statements.jsonl").open()]
    bad = [(r["sid"], c) for r in rows if r["is_preference"]
           for c in rw.check(r["text"], r["text"], rw.spans(r, LEX, split))]
    assert bad == []


def test_accepts_a_real_paraphrase_without_cue_words():
    assert failed("Among friends, my pal definitely loves having sushi rolls.") == []
    assert failed("When the gang's together, my pal definitely can't get enough of sushi rolls!") == []
    assert failed("My pal definitely isn't keen on sushi rolls these days.") == []   # polarity is not checked in code


@pytest.mark.parametrize("rewrite,check", [
    ("My pal definitely enjoys sushi among friends.", "phrase"),                       # phrase not verbatim
    ("My buddy definitely enjoys sushi rolls among friends.", "holder"),               # holder words changed
    ("My pal really enjoys sushi rolls among friends.", "strength"),                   # strength adverb changed
    ("My pal definitely enjoys sushi rolls and japanese cuisine among friends.", "label"),   # adds an ontology label
    ("Hey there! My pal definitely enjoys sushi rolls.", "one_sentence"),              # greeting = second sentence
    ("My pal definitely enjoys sushi rolls. Just so you know.", "one_sentence"),       # padding sentence
    ("My pal definitely enjoys sushi rolls\namong friends.", "one_sentence"),          # line break
    ("My pal definitely enjoys sushi rolls", "one_sentence"),                          # no end punctuation
    ("", "one_sentence"),                                                              # empty
])
def test_each_check_rejects(rewrite, check):
    assert check in failed(rewrite)


def test_one_sentence_allows_closing_quotes_and_inner_punctuation():
    assert rw.one_sentence('My pal says "sushi rolls, definitely."')
    assert rw.one_sentence("Honestly? no, my pal definitely enjoys sushi rolls.")    # lower case after ? is no break
    assert rw.one_sentence("Honestly, my pal definitely enjoys sushi rolls!")


def test_label_already_in_the_original_is_allowed_and_aspect_must_survive():
    s = stmt("I definitely enjoy sushi.", "sushi")                                   # "sushi" is itself a label
    assert failed("Sushi is something I definitely enjoy.", s) == []
    s = stmt("I definitely enjoy prices for sushi rolls.", "sushi rolls", aspect="price")
    assert rw.spans(s, LEX, "dev").aspect == "prices for sushi rolls"
    assert rw.spans(s, LEX, "dev").must_keep() == ["definitely", "prices for sushi rolls"]
    assert "aspect" in failed("I definitely enjoy sushi rolls when they're cheap.", s)


def test_checks_can_be_switched_off():
    r = "My pal really enjoys sushi rolls among friends."
    assert rw.check(r, BASE["text"], rw.spans(BASE, LEX, "dev"), enabled=("phrase", "holder")) == []


def test_apply_keeps_template_on_failure_or_missing():
    talk = {"sid": "dev-u000-t01", "text": "Thanks!", "is_preference": False, "gold": None}
    other = {**BASE, "sid": "dev-u000-t02"}
    third = {**BASE, "sid": "dev-u000-t03"}
    rewrites = {BASE["sid"]: {"sid": BASE["sid"], "rewrite": "Among friends, my pal definitely loves sushi rolls.",
                              "model": "m", "date": "2026-12-03"},
                "dev-u000-t02": {"sid": "dev-u000-t02", "rewrite": "Hey! My pal loves sushi rolls.", "model": "m",
                                 "date": "2026-12-03"}}
    out = rw.apply([BASE, talk, other, third], rewrites, LEX, "dev")
    assert [r["rewrite"]["status"] for r in out] == ["accepted", "not_rewritten", "rejected", "missing"]
    assert out[0]["text"] == rewrites[BASE["sid"]]["rewrite"] and out[0]["template_text"] == BASE["text"]
    assert out[0]["rewrite"]["by"] == "m" and out[0]["rewrite"]["date"] == "2026-12-03"
    assert all(r["text"] == r["template_text"] for r in out[1:])
    assert set(out[2]["rewrite"]["failed"]) == {"strength", "one_sentence"}


def recorder(script, tmp_path):
    return Recorder(FakeModel(script, tag="fake:reword", options={"num_predict": rw.CAP}), cassette_dir=tmp_path)


def test_reword_statuses_and_small_talk(tmp_path):
    def variant(i, phrase):     # distinct texts, so each row is its own request (identical requests are cached)
        return {**BASE, "sid": f"dev-u000-t0{i}", "phrase": phrase, "text": BASE["text"].replace("sushi rolls", phrase)}
    rows = [BASE, variant(1, "ramen bowls"), variant(2, "dim sum"),
            {"sid": "dev-u000-t03", "text": "Thanks!", "is_preference": False, "gold": None}, variant(4, "tapas plates")]
    replies = iter(["Among friends, my pal definitely loves having sushi rolls.",     # accepted
                    "My pal loves fish.",                                            # rejected
                    "   ",                                                           # invalid (empty)
                    TransportError("down"), TransportError("down")])                # failure after one retry
    seen = []

    def script(m, schema):
        seen.append(m[-1]["content"])
        r = next(replies)
        if isinstance(r, BaseException):
            raise r
        return r
    stats = RunStats()
    out = rw.reword(rows, LEX, "dev", recorder(script, tmp_path), stats)
    assert [r["rewrite"]["status"] for r in out] == ["accepted", "rejected", "invalid", "not_rewritten", "failure"]
    assert out[0]["text"] != BASE["text"] and out[0]["template_text"] == BASE["text"]
    assert all(r["text"] == r["template_text"] for r in out[1:])
    assert set(out[1]["rewrite"]["failed"]) >= {"phrase", "strength"} and "holder" not in out[1]["rewrite"]["failed"]
    assert '"my pal", "definitely", "sushi rolls", "among friends"' in seen[0] and "Message: " + BASE["text"] in seen[0]
    assert stats.invalid_replies == 1 and stats.failed == 1 and not stats.complete     # failures counted, run incomplete


def test_clean_reply():
    assert rw.clean_reply('Rewrite: "I love sushi."\nExtra line') == "I love sushi."
    with pytest.raises(ValueError):
        rw.clean_reply("\n \n")


def test_script_fake_is_deterministic_and_refuses_test_split(tmp_path):
    outs = []
    for name in ("a", "b"):
        o = tmp_path / name
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "reword_prefrev.py"), "--fake", "--split", "dev",
                            "--out", str(o)], capture_output=True, text=True, cwd=ROOT)
        assert r.returncode == 0, r.stderr[-2000:]
        outs.append((o / "dev" / "statements.jsonl").read_bytes())
        assert (o / "dev" / "probes.jsonl").read_bytes() == (OUT / "dev" / "probes.jsonl").read_bytes()
    assert outs[0] == outs[1]
    if not AFTER_PREREG:
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "reword_prefrev.py"), "--fake", "--split", "test",
                            "--out", str(tmp_path / "t")], capture_output=True, text=True, cwd=ROOT)
        assert r.returncode != 0 and not (tmp_path / "t" / "test").exists()
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "reword_prefrev.py"), "--fake", "--split", "dev",
                        "--out", str(ROOT / "results" / "x-fake")], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode != 0 and not (ROOT / "results" / "x-fake").exists()


def run(script, *a):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / script), *map(str, a)], capture_output=True,
                          text=True, cwd=ROOT)


def test_agent_input_has_no_gold_and_matches_must_keep(tmp_path):
    r = run("reword_agent_input.py", "--split", "dev", "--out-dir", tmp_path)
    assert r.returncode == 0, r.stderr[-2000:]
    rows = [json.loads(l) for l in (tmp_path / "dev.input.jsonl").open()]
    stm = {s["sid"]: s for s in map(json.loads, (OUT / "dev" / "statements.jsonl").open())}
    assert len(rows) == sum(s["is_preference"] for s in stm.values())
    assert all(set(x) == {"sid", "sentence", "keep"} for x in rows)
    assert all(x["sentence"] == stm[x["sid"]]["text"] and x["keep"] for x in rows)
    assert all(rw.has_span(x["sentence"], k) for x in rows for k in x["keep"])
    if not AFTER_PREREG:
        r = run("reword_agent_input.py", "--split", "test", "--out-dir", tmp_path)
        assert r.returncode != 0 and not (tmp_path / "test.input.jsonl").exists()


def test_apply_script_report_and_audit(tmp_path):
    stm = [json.loads(l) for l in (OUT / "dev" / "statements.jsonl").open()]
    pref = [s for s in stm if s["is_preference"]]
    rw_file = tmp_path / "dev.jsonl"
    with rw_file.open("w") as f:      # identity rewrites pass every check; every 5th is broken; the last is missing
        for i, s in enumerate(pref[:-1]):
            text = "Hey there! " + s["text"] if i % 5 == 0 else s["text"]
            f.write(json.dumps({"sid": s["sid"], "rewrite": text, "model": "fake", "date": "2026-12-03"}) + "\n")
    outs = []
    for name in ("a", "b"):
        r = run("reword_apply.py", "--split", "dev", "--rewrites", rw_file, "--out", tmp_path / name)
        assert r.returncode == 0, r.stderr[-2000:]
        outs.append((tmp_path / name / "dev" / "audit.md").read_text())
    assert outs[0] == outs[1]                                                # the audit draw is deterministic
    rows = [json.loads(l) for l in (tmp_path / "a" / "dev" / "statements.jsonl").open()]
    st = {r["sid"]: r["rewrite"]["status"] for r in rows if r["is_preference"]}
    assert st[pref[-1]["sid"]] == "missing" and st[pref[0]["sid"]] == "rejected" and st[pref[1]["sid"]] == "accepted"
    audit = [l for l in outs[0].splitlines() if l.startswith("| ") and l[2].isdigit()]
    assert len(audit) == 50
    acc = {r["sid"] for r in rows if r["is_preference"] and r["rewrite"]["status"] == "accepted"}
    assert all(l.split(" | ")[1] in acc for l in audit)
    assert (tmp_path / "a" / "dev" / "probes.jsonl").read_bytes() == (OUT / "dev" / "probes.jsonl").read_bytes()
    if not AFTER_PREREG:
        r = run("reword_apply.py", "--split", "test", "--rewrites", rw_file, "--out", tmp_path / "t")
        assert r.returncode != 0 and not (tmp_path / "t" / "test").exists()
