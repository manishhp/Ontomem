"""PersonaMem harness (exploratory): ingestion of user turns, as-of memory, answer parsing, fake smoke run."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from prefrev.harness import personamem as pm
from prefrev.harness.store import FactStore

ROOT = Path(__file__).resolve().parents[1]
HAVE_DATA = (pm.DATA / "questions_32k.csv").exists()


def test_user_turns_only_with_prefix_stripped():
    msgs = [{"role": "system", "content": "Current user persona: x"}, {"role": "user", "content": "User: I love jazz."},
            {"role": "assistant", "content": "Assistant: Nice."}, {"role": "user", "content": "I hate rap."},
            {"role": "user", "content": "User: later"}]
    t = pm.user_turns("abcdef0123", msgs, upto=4)
    assert [x["text"] for x in t] == ["I love jazz.", "I hate rap."]
    assert [x["sid"] for x in t] == ["pm-abcdef01-m001", "pm-abcdef01-m003"]
    assert t[0]["date"] < t[1]["date"] and t[0]["gold"] is None


def test_active_at_sees_only_facts_before_the_question():
    s = FactStore()
    s.add("a", pm.date_of(1), "likes jazz", ("k",))
    s.add("b", pm.date_of(5), "dislikes jazz", ("k",))       # supersedes a at index 5
    assert [f.sid for f in pm.active_at(s, 3)] == ["a"]
    assert [f.sid for f in pm.active_at(s, 5)] == ["a"]       # message 5 is not yet seen at index 5
    assert [f.sid for f in pm.active_at(s, 6)] == ["b"]


def test_options_and_answer_parsing():
    assert pm.parse_options('["(a) x", "(b) y"]') == pm.parse_options("['(a) x', '(b) y']") == ["(a) x", "(b) y"]
    v = pm.parse_answer(["a", "b"])
    assert v('{"answer": "b"}') == "b"
    with pytest.raises(ValueError):
        v('{"answer": "e"}')
    with pytest.raises(ValueError):
        pm.letters(["no letter"])


@pytest.mark.skipif(not HAVE_DATA, reason="PersonaMem data not downloaded")
def test_every_released_question_parses():
    qs = pm.load_questions()
    assert all(pm.letters(q["options"]) == ["a", "b", "c", "d"] and q["answer_letter"] in "abcd" for q in qs)


def run(*a):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "personamem_run.py"), *map(str, a)],
                          capture_output=True, text=True, cwd=ROOT)


@pytest.mark.skipif(not HAVE_DATA, reason="PersonaMem data not downloaded")
def test_fake_smoke_answers_control_types_only_and_replays(tmp_path):
    out = tmp_path / "pm"
    r = run("--smoke", "--fake", "--out", out)
    assert r.returncode == 0, r.stderr[-2000:]
    summary = json.loads((out / "summary.json").read_text())
    assert summary["complete"] and summary["smoke"] and len(summary["personas"]) == 1
    answered = {json.loads(l)["question_type"] for n in pm.SYSTEMS for l in (out / "answers" / f"{n}.jsonl").open()}
    assert answered and answered <= set(pm.CONTROL_TYPES)
    assert not answered & set(pm.UPDATE_TYPES + pm.SEPARATE_TYPES)
    assert {m["role"] for m in summary["model"]} == {"fields", "s2", "s4_choose", "pm_answer", "embed"}
    before = (out / "report.md").read_bytes()
    r = run("--smoke", "--replay", "--model", "fake:f5", "--embed-model", "fake:f5-embed", "--out", out)
    assert r.returncode == 0, r.stderr[-2000:]
    assert (out / "replay" / "report.md").read_bytes() == before
    assert (out / "report.md").read_bytes() == before
    r = run("--smoke", "--types", pm.UPDATE_TYPES[0], "--fake", "--out", tmp_path / "x")
    assert r.returncode != 0
    r = run("--smoke", "--fake", "--out", ROOT / "results" / "x-fake")
    assert r.returncode != 0 and not (ROOT / "results" / "x-fake").exists()


def test_budget_default_and_block_size():
    from prefrev.harness.retrieve import BUDGET as PREFREV_BUDGET, Retriever
    assert (pm.K, pm.BUDGET, PREFREV_BUDGET) == (6, 6000, 800)
    s = FactStore()
    for i in range(8):
        s.add(f"t{i}", pm.date_of(i), "I like jazz records " + "x" * 600, (str(i),))
    facts = pm.active_at(s, 100)
    assert len(Retriever(facts).block("jazz")[1]) == 1                      # PrefRev's B = 800: one fact
    assert len(Retriever(facts).block("jazz", k=pm.K, budget=pm.BUDGET)[1]) == 6


@pytest.mark.skipif(not HAVE_DATA, reason="PersonaMem data not downloaded")
def test_budget_is_recorded(tmp_path):
    out = tmp_path / "pm"
    assert run("--smoke", "--fake", "--budget", "1234", "--out", out).returncode == 0
    s = json.loads((out / "summary.json").read_text())
    assert (s["k"], s["budget"]) == (6, 1234) and "B = 1234" in (out / "report.md").read_text()
