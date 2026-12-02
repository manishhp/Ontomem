import json

import pytest

from prefrev import gate1 as g
from prefrev.ask import RunStats
from prefrev.lme import KU, answer_turns, build_corpus
from prefrev.llm import FakeModel, TransportError
from prefrev.prompts import load, render
from prefrev.recorder import Recorder, UnrecordedRequest


# ---------------------------------------------------------------- normalisation and spans
@pytest.mark.parametrize("text,span,expected", [
    ("The meeting is on Dec 24", "Dec 2", False),
    ("The meeting is on Dec 2.", "Dec 2", True),
    ("Moved to December 2", "dec 2", True),
    ("wake at 7 am", "7am", True),
    ("We raised 1,000 dollars", "1000 dollars", True),
    ("time of 27:12. Any tips", "27:12", True),
    ("abc", "", False),
])
def test_contains_token_boundaries(text, span, expected):
    assert g.contains(text, span) is expected


def test_normalise_rules():
    assert g.normalise("March 3, 7 PM, 12,500 steps") == "mar 3, 7pm, 12500 steps"


@pytest.mark.parametrize("reply,clean", [('"25:50"', "25:50"), ("  27:12 \n", "27:12"), ("“Lisbon”", "Lisbon"),
                                         ("'a' and 'b'", "a' and 'b"), ("25:50.", "25:50.")])
def test_clean_span_strips_only_whitespace_and_one_quote_pair(reply, clean):
    assert g.clean_span(reply) == clean


def test_judge_spans(mini_questions):
    old, new = answer_turns(mini_questions[0], 0)
    assert g.judge_spans(old, new, "27:12", "25:50") == (True, "qualifies")
    assert g.judge_spans(old, new, "27:13", "25:50")[0] is False
    assert g.judge_spans(old, new, "personal best", "personal best")[1] == "spans identical"
    long = "I set a personal best time in a charity 5K run with"
    assert g.judge_spans(old, new, long, "25:50")[1].startswith("span longer")


# ---------------------------------------------------------------- key replies
@pytest.mark.parametrize("raw,expected", [
    ("null", None),
    ('{"entity": "user", "attribute": "5K personal best", "value": "25:50"}',
     {"entity": "user", "attribute": "5K personal best", "value": "25:50"}),
    ('```json\n{"entity": "User", "attribute": "city", "value": "Lisbon"}\n```',
     {"entity": "User", "attribute": "city", "value": "Lisbon"}),
    ('Here: {"entity": "x", "attribute": "y", "value": 3} done', {"entity": "x", "attribute": "y", "value": "3"}),
    ('{"entity": null, "attribute": null, "value": null}', None),
])
def test_parse_key_reply_valid(raw, expected):
    assert g.parse_key_reply(raw) == expected


@pytest.mark.parametrize("raw", ["The user likes jazz.", '{"entity": "user", "attribute": "ci', '{"entity": "user"}',
                                 '{"entity": "", "attribute": "a", "value": "v"}', "[1, 2]",
                                 '{"entity": 5, "attribute": "a", "value": "v"}'])
def test_parse_key_reply_invalid(raw):
    with pytest.raises(ValueError):
        g.parse_key_reply(raw)


def test_make_key_normalises():
    assert g.make_key("  The User!", "5K  Personal-Best") == "the user | 5k personal best"
    assert g.make_key("...", "city") is None


def test_rank_store_keys_overlap_then_recency():
    used = {"user | city": 1, "user | personal best time": 2, "user | 5k personal best": 5, "dog | name": 9}
    ranked = g.rank_store_keys("My personal best in the 5K is 25:50", used)
    assert ranked == ["user | 5k personal best", "user | personal best time"]   # 3 tokens, then 2
    assert g.rank_store_keys("nothing shared", used) == []
    many = {f"k{i} | best": i for i in range(15)}
    assert len(g.rank_store_keys("best", many)) == 10 and g.rank_store_keys("best", many)[0] == "k14 | best"


def test_prompts_render_from_docs():
    assert "<<TURN>>" in load("gate1_s2_stateless")
    msg = render("gate1_s2_storekeys", TURN="hi <<KEYS>>", KEYS="(none)")
    assert "hi <<KEYS>>" in msg and "(none)" in msg
    assert "Copy, verbatim and in at most eight words, the span that answered the question at that time." in load("gate1_span")
    with pytest.raises(ValueError):
        render("gate1_s2_stateless", TURN="x", KEYS="y")


# ---------------------------------------------------------------- assignment
def test_assign_keys_statuses_and_no_invalid_retry(mini_questions, tmp_path):
    turns, _ = build_corpus(mini_questions, n=2)
    replies = ["null", "not json at all", json.dumps({"entity": "user", "attribute": "city", "value": "Porto"}),
               json.dumps({"entity": "!!", "attribute": "x", "value": "y"})] + ["null"] * 20
    model = FakeModel(replies)
    stats = RunStats()
    res = g.assign_keys("stateless", turns[:4], Recorder(model, cassette_dir=tmp_path), stats)
    assert [r.status for r in res] == ["null", "invalid", "key", "empty_key"]
    assert len(model.calls) == 4 and stats.complete and stats.invalid_replies == 1


def test_assign_keys_transport_failure_marks_incomplete(mini_questions, tmp_path):
    turns, _ = build_corpus(mini_questions, n=2)
    model = FakeModel([TransportError("down"), TransportError("down"), "null"])
    stats = RunStats()
    res = g.assign_keys("stateless", turns[:2], Recorder(model, cassette_dir=tmp_path), stats)
    assert [r.status for r in res] == ["failure", "null"] and not stats.complete


def test_storekeys_shows_earlier_keys(mini_questions, tmp_path):
    turns, _ = build_corpus(mini_questions, n=2)
    seen = []

    def script(messages, schema):
        seen.append(messages[0]["content"])
        return json.dumps({"entity": "user", "attribute": "personal best time", "value": "x"})
    g.assign_keys("storekeys", turns, Recorder(FakeModel(script), cassette_dir=tmp_path), RunStats())
    assert "(none)" in seen[0]
    assert any("- user | personal best time" in s for s in seen[1:] if "personal best" in s.split("Message:")[1].lower())


# ---------------------------------------------------------------- facts, store, block
def test_sentences():
    assert g.sentences("I live in Porto. The food is great!\nBye") == ["I live in Porto.", "The food is great!", "Bye"]


def kr(tid, qid, key, value):
    return g.KeyResult(tid, qid, "key", key=key, value=value)


def test_build_facts_key_on_value_sentence_or_whole_turn(mini_questions):
    turns, _ = build_corpus(mini_questions, n=2)
    porto = next(t for t in turns if "Porto" in t.text)
    lisbon = next(t for t in turns if "Lisbon" in t.text)
    keys = {porto.tid: kr(porto.tid, "ku2", "user | city", "Porto"),
            lisbon.tid: kr(lisbon.tid, "ku2", "user | city", "somewhere else")}
    facts, counts = g.build_facts(turns, keys)
    pf = [f for f in facts if f.tid == porto.tid]
    assert [(f.text, f.key) for f in pf] == [("I live in Porto and love it.", "user | city"),
                                             ("The food is great.", None)]
    lf = [f for f in facts if f.tid == lisbon.tid]
    assert len(lf) == 1 and lf[0].whole_turn and lf[0].key == "user | city"
    assert counts["value_not_in_any_sentence"] == 1 and counts["value_in_sentence"] == 1


def test_supersession_closes_only_same_key():
    fs = [g.Fact(0, "a", "q", "2023-01-01", "old", "k"), g.Fact(1, "b", "q", "2023-01-02", "other", None),
          g.Fact(2, "c", "q", "2023-01-03", "new", "k"), g.Fact(3, "d", "q", "2023-01-04", "x", "j")]
    assert [f.fid for f in g.active_facts(fs)] == [1, 2, 3]
    assert [f.fid for f in g.active_facts(fs, resolve_updates=False)] == [0, 1, 2, 3]


def test_block_k_and_budget_bind():
    fs = [g.Fact(i, str(i), "q", "2023-01-01", f"jazz fact number {i} " + "x" * 40, None) for i in range(10)]
    block, chosen = g.Retriever(fs).block("jazz", k=6, budget=10_000)
    assert len(chosen) == 6 and block.startswith("[Relevant memory]\n- (2023-01-01) ")
    block, chosen = g.Retriever(fs).block("jazz", k=6, budget=200)
    assert len(block) <= 200 and len(chosen) == 2


def test_block_prefers_matching_fact():
    fs = [g.Fact(0, "a", "q", "2023-01-01", "I like jazz.", None),
          g.Fact(1, "b", "q", "2023-01-02", "My city is Lisbon now.", None),
          g.Fact(2, "c", "q", "2023-01-03", "Dogs are great.", None)]
    _, chosen = g.Retriever(fs).block("Which city is home?", k=1)
    assert chosen[0].fid == 1


# ---------------------------------------------------------------- metrics
def label(qid, q, old, new, os_, ns, ok=True):
    return g.SpanLabel(qid, q, old, new, os_, ns, ok, "qualifies" if ok else "x")


def test_merge_metrics():
    labels = [label("a", "", "a/o", "a/n", "1", "2"), label("b", "", "b/o", "b/n", "1", "2"),
              label("c", "", "c/o", "c/n", "1", "2"), label("d", "", "d/o", "d/n", "1", "2", ok=False)]
    keys = {"a/o": kr("a/o", "a", "k1", ""), "a/n": kr("a/n", "a", "k1", ""),
            "b/o": kr("b/o", "b", "k2", ""), "b/n": kr("b/n", "b", "k3", ""),
            "c/o": kr("c/o", "c", "k4", "")}
    m = g.merge_metrics(labels, keys)
    assert m["n_questions"] == 3 and m["both_keyed"] == pytest.approx(2 / 3)
    assert m["merged_given_both"] == 0.5 and m["merge_recall"] == pytest.approx(1 / 3)


def test_cross_question():
    ks = [kr("1", "a", "k1", ""), kr("2", "b", "k1", ""), kr("3", "a", "k2", ""), kr("4", "a", "k2", ""),
          g.KeyResult("5", "c", "null")]
    c = g.cross_question(ks)
    assert c["distinct_keys"] == 2 and c["cross_question"] == 0.5
    assert c["ours_cross_question_turn_share"] == 0.5 and c["keyed_turns"] == 4


def test_exposure_stale_current_clean():
    fs = [g.Fact(0, "a", "q", "2023-01-01", "My best is 27:12.", None),
          g.Fact(1, "b", "q", "2023-01-02", "My best is 25:50 now.", None)]
    lab = [label("q", "what is my best", "a", "b", "27:12", "25:50")]
    e, rows = g.exposure(lab, g.Retriever(fs))
    assert rows[0]["stale"] and rows[0]["current"] and not rows[0]["clean"]
    e, rows = g.exposure(lab, g.Retriever(fs[1:]))
    assert e == {"stale": 0.0, "current": 1.0, "clean": 1.0}


def test_marks():
    s = {"merge_recall": 0.0, "both_keyed": 0.45, "cross_question": 0.04}
    k = {"merge_recall": 0.1, "cross_question": 0.3}
    assert all(m["pass"] for m in g.marks(32, s, k))
    res = g.marks(41, {**s, "both_keyed": 0.2}, {**k, "cross_question": 0.01})
    assert [m["pass"] for m in res] == [False, True, False, True, False]


# ---------------------------------------------------------------- end to end with the fake model, then offline replay
def test_pipeline_fake_then_replay(mini_questions, tmp_path):
    turns, _ = build_corpus(mini_questions, n=2)
    opts = lambda n: {"num_predict": n, "temperature": 0, "seed": 7, "num_ctx": 4096}

    def script(messages, schema):
        text = messages[0]["content"]
        if "Copy, verbatim" in text:
            return '"27:12"' if "27:12" in text else '"25:50"' if "25:50" in text else \
                "Porto" if "Porto" in text else "Lisbon"
        if "Porto" in text or "Lisbon" in text:
            return json.dumps({"entity": "user", "attribute": "city", "value": "Lisbon" if "Lisbon" in text else "Porto"})
        if "27:12" in text or "25:50" in text:
            return json.dumps({"entity": "user", "attribute": "5k time", "value": "25:50" if "25:50" in text else "27:12"})
        return "null"

    span_rec = Recorder(FakeModel(script, options=opts(32)), cassette_dir=tmp_path)
    key_rec = Recorder(FakeModel(script, options=opts(48)), cassette_dir=tmp_path)
    r = g.run(mini_questions, turns, span_rec, key_rec)
    assert r["n_qualifying"] == 2
    m = r["metrics"]["stateless"]
    assert m["both_keyed"] == 1.0 and m["merge_recall"] == 1.0
    assert m["stale"] == 0.0 and m["clean"] == 1.0
    assert r["metrics"]["no_update_resolution"]["stale"] == 1.0
    assert "card §5 mark" in r["table"] and "paper: stateless, qwen2:7b" in r["table"]

    off = lambda n: Recorder.offline("fake:test", cassette_dir=tmp_path, options=opts(n))
    r2 = g.run(mini_questions, turns, off(32), off(48))
    assert r2["metrics"]["stateless"] == m and r2["table"] == r["table"]


def test_replay_fails_on_unrecorded(mini_questions, tmp_path):
    turns, _ = build_corpus(mini_questions, n=2)
    opts = {"num_predict": 32, "temperature": 0, "seed": 7, "num_ctx": 4096}
    Recorder(FakeModel(["x"], options=opts), cassette_dir=tmp_path).chat([{"role": "user", "content": "seed"}])
    rep = Recorder.offline("fake:test", cassette_dir=tmp_path, options=opts)
    with pytest.raises(UnrecordedRequest):
        g.run(mini_questions, turns, rep, rep)


def test_fake_reply_shapes():
    span = g.fake_reply([{"role": "user", "content": render("gate1_span", QUESTION="q", QUESTION_DATE="d",
                                                                    TURN_DATE="d", TURN="one two three four five six")}])
    assert span == "one two three four five"


# ---------------------------------------------------------------- revision 2 (Gate 1 run 2)
PAPER_SENTENCE = "Copy, verbatim and in at most eight words, the span that answered the question at that time."


def test_v2_key_prompts_have_no_null_option_and_differ_only_there():
    for v in ("stateless", "storekeys"):
        v1, v2 = load(g.PROMPT_SETS[1][v]), load(g.PROMPT_SETS[2][v])
        assert "null" in v1 and "null" not in v2
        assert v1.replace(" If the message states no property, return null.", "") == v2


def test_v2_span_prompt_quotes_turn_and_keeps_paper_sentence():
    msg = render("gate1_span_v2", QUESTION="Q?", QUESTION_DATE="d1", TURN_DATE="d0", TURN="line one\nline two")
    assert PAPER_SENTENCE in msg
    assert "MESSAGE START\nline one\nline two\nMESSAGE END" in msg
    assert msg.index("MESSAGE END") < msg.index("Question (asked on d1): Q?") < msg.index(PAPER_SENTENCE)
    assert PAPER_SENTENCE in load("gate1_span")


def test_fake_reply_handles_v2_span():
    msg = render("gate1_span_v2", QUESTION="q", QUESTION_DATE="d", TURN_DATE="d", TURN="one two three four five six")
    assert g.fake_reply([{"role": "user", "content": msg}]) == "one two three four five"


def test_revision_selects_prompts_and_fidelity_row(mini_questions, tmp_path):
    turns, _ = build_corpus(mini_questions, n=2)
    seen = []

    def script(messages, schema):
        seen.append(messages[0]["content"])
        return '"27:12"' if "Copy, verbatim" in messages[0]["content"] else "null"
    opts = lambda n: {"num_predict": n, "temperature": 0, "seed": 7, "num_ctx": 4096}
    r1 = g.run(mini_questions, turns, Recorder(FakeModel(script, options=opts(32)), cassette_dir=tmp_path / "a"),
               Recorder(FakeModel(script, options=opts(48)), cassette_dir=tmp_path / "a"), revision=1)
    assert r1["fidelity"] is None and "Fidelity" not in r1["table"]
    assert all("MESSAGE START" not in s for s in seen) and any("return null" in s for s in seen)
    seen.clear()
    r2 = g.run(mini_questions, turns, Recorder(FakeModel(script, options=opts(32)), cassette_dir=tmp_path / "b"),
               Recorder(FakeModel(script, options=opts(48)), cassette_dir=tmp_path / "b"), revision=2)
    spans = [s for s in seen if "Copy, verbatim" in s]
    keys = [s for s in seen if "Copy, verbatim" not in s]
    assert spans and all("MESSAGE START" in s for s in spans)
    assert keys and all("return null" not in s for s in keys)
    assert [f["paper"] for f in r2["fidelity"]] == [1198, 1657]
    assert all(f["paper_turns"] == 2369 and f["ours_turns"] == len(turns) for f in r2["fidelity"])
    assert "Fidelity (not a pass mark)" in r2["table"] and "1,198 / 2,369" in r2["table"]


def test_invalid_reply_classifier():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parent.parent / "scripts" / "gate1_invalid_report.py"
    spec = importlib.util.spec_from_file_location("gate1_invalid_report", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    c = mod.classify
    assert c('{"entity": "film", "attribute": "role", "value": "I would like to know') == "truncated JSON"
    assert c('{"entity": "x", "attribute": "y", "value') == "truncated JSON"
    assert c('{"entity": "x", "attribute": "y", "value": [{"day": "Tue", "time": "6:30') == "truncated JSON"
    assert c("The message does not contain a property.") == "prose"
    assert c('{"entity": "x", "value": "z"}') == "wrong fields"
    assert c('{"entity": 3, "attribute": "y", "value": "z"}') == "wrong fields"
    assert c('{"entity": "x", "attribute": "y", "value": "A" or "B"}') == "other"
