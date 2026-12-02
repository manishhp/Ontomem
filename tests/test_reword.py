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
LEX = load()


def stmt(text, phrase, holder="self", intent="standing", polarity="likes", strength=0.7, context="any",
         aspect="general", concept="sushi", sid="dev-u000-t00"):
    return {"sid": sid, "text": text, "phrase": phrase, "is_preference": True, "revision_type": "single",
            "gold": {"holder": holder, "concept": concept, "aspect": aspect, "intent": intent, "context": context,
                     "polarity": polarity, "strength": strength}}


# dev pools: holder friend "my pal", strength 0.7 "definitely", context social "among friends"
BASE = stmt("My pal definitely enjoys sushi rolls among friends.", "sushi rolls", holder="friend", context="social")


def failed(rewrite, s=BASE, split="dev"):
    return rw.check(rewrite, s, rw.spans(s, LEX, split))


def test_spans_recovered_from_pools():
    sp = rw.spans(BASE, LEX, "dev")
    assert (sp.phrase, sp.holder, sp.strength, sp.context, sp.aspect) == ("sushi rolls", "my pal", "definitely",
                                                                          "among friends", None)
    assert sp.keep() == ["my pal", "definitely", "sushi rolls", "among friends"]


@pytest.mark.parametrize("split", ["train", "dev"])
def test_every_template_statement_passes_unchanged(split):
    rows = [json.loads(l) for l in (OUT / split / "statements.jsonl").open()]
    bad = [(r["sid"], c) for r in rows if r["is_preference"] for c in rw.check(r["text"], r, rw.spans(r, LEX, split))]
    assert bad == []


def test_every_template_form_reads_its_own_intent_and_polarity():
    sp = rw.Spans("zzq", "my mate", "slightly", None, None)
    for t in LEX.templates:
        if t.kind == "statement":
            for form in (t.self, t.other):
                o = rw.outside(form.replace("{H}", "my mate").replace("{A}", "slightly").replace("{P}", "zzq")
                               .replace("{C}", ""), sp)
                assert (rw.intent_of(o), rw.polarity_of(o)) == (t.intent, t.polarity), (t.id, o)


def test_accepts_a_real_paraphrase():
    assert failed("Among friends, my pal definitely loves having sushi rolls.") == []


@pytest.mark.parametrize("rewrite,check", [
    ("My pal definitely enjoys sushi among friends.", "phrase"),                       # phrase not verbatim
    ("My buddy definitely enjoys sushi rolls among friends.", "holder"),               # holder words changed
    ("My pal definitely enjoys sushi rolls and japanese cuisine among friends.", "label"),   # adds an ontology label
    ("My pal definitely enjoys sushi rolls.", "context"),                              # context phrase dropped
    ("My pal definitely enjoys sushi rolls among friends at home.", "context"),        # context cue added
    ("My pal definitely plans to have sushi rolls among friends.", "intent"),          # standing -> plan
    ("My pal tried sushi rolls among friends and definitely enjoyed it.", "intent"),   # standing -> past
    ("My pal definitely hates sushi rolls among friends.", "polarity"),                # likes -> dislikes
    ("My pal definitely doesn't enjoy sushi rolls among friends.", "polarity"),        # negation flips the cue
    ("My pal really enjoys sushi rolls among friends.", "strength"),                   # strength adverb changed
])
def test_each_check_rejects(rewrite, check):
    assert check in failed(rewrite)


def test_label_already_in_the_original_is_allowed_and_aspect_must_survive():
    s = stmt("I definitely enjoy sushi.", "sushi")                                   # "sushi" is itself a label
    assert failed("Sushi is something I definitely enjoy.", s) == []
    s = stmt("I definitely enjoy prices for sushi rolls.", "sushi rolls", aspect="price")
    assert rw.spans(s, LEX, "dev").aspect == "prices for sushi rolls"
    assert "aspect" in failed("I definitely enjoy sushi rolls when they're cheap.", s)


def test_checks_can_be_switched_off():
    s, r = BASE, "My pal really enjoys sushi rolls among friends."
    assert rw.check(r, s, rw.spans(s, LEX, "dev"), enabled=rw.HARD) == []


def recorder(script, tmp_path):
    return Recorder(FakeModel(script, tag="fake:reword", options={"num_predict": rw.CAP}), cassette_dir=tmp_path)


def test_reword_statuses_and_small_talk(tmp_path):
    def variant(i, phrase):     # distinct texts, so each row is its own request (identical requests are cached)
        return {**BASE, "sid": f"dev-u000-t0{i}", "phrase": phrase, "text": BASE["text"].replace("sushi rolls", phrase)}
    rows = [BASE, variant(1, "ramen bowls"), variant(2, "dim sum"),
            {"sid": "dev-u000-t03", "text": "Thanks!", "is_preference": False, "gold": None}, variant(4, "tapas plates")]
    replies = iter(["Among friends, my pal definitely loves having sushi rolls.",     # accepted
                    "My pal hates fish.",                                            # rejected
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
    assert set(out[1]["rewrite"]["failed"]) >= {"phrase", "polarity"} and "holder" not in out[1]["rewrite"]["failed"]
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
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "reword_prefrev.py"), "--fake", "--split", "test",
                        "--out", str(tmp_path / "t")], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode != 0 and not (tmp_path / "t" / "test").exists()
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "reword_prefrev.py"), "--fake", "--split", "dev",
                        "--out", str(ROOT / "results" / "x-fake")], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode != 0 and not (ROOT / "results" / "x-fake").exists()
