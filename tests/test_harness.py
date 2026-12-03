"""F5 harness: store, retrieval, metrics, every system with scripted fake models, Oracle/Sim, pipeline."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from prefrev.harness import metrics as mx
from prefrev.harness.context import CAPS, Ctx
from prefrev.harness.data import User, load_split
from prefrev.harness.retrieve import Retriever
from prefrev.harness.store import FactStore
from prefrev.harness.systems import gold, s0, s1, s2, s3, s4, s4_lookup
from prefrev.harness import fields as fx
from prefrev.llm import FakeModel, TransportError
from prefrev.prompts import load
from prefrev.recorder import Recorder

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- helpers
def turn(sid, text, key=None, pol="likes", strength=0.7, rtype="single", case=None, phrase=None, day=1):
    t = {"uid": "u", "sid": sid, "date": f"2025-01-{day:02d}T10:00", "text": text, "is_preference": key is not None,
         "gold_key": key, "revision_type": rtype if key else None, "case_id": case, "phrase": phrase}
    if key:
        h, c, a, i, x = key.split("|")
        t["gold"] = {"holder": h, "concept": c, "aspect": a, "intent": i, "context": x, "polarity": pol,
                     "strength": strength}
    else:
        t["gold"] = None
    return t


def probe(pid, key, cur_sid, pol="likes", strength=0.7, family="revised", question="Do I like sushi?"):
    h, c, a, i, x = key.split("|")
    return {"pid": pid, "uid": "u", "family": family, "case_type": "reversal", "role": "slot", "key": key,
            "question": question, "slot": {"holder": h, "concept": c, "aspect": a, "intent": i, "context": x},
            "current": {"sid": cur_sid, "polarity": pol, "strength": strength}}


def ctx_with(script, tmp_path, embedder=None, gold_fields=False) -> Ctx:
    chat = {}
    for role, cap in CAPS.items():
        opts = {"num_predict": cap, "temperature": 0, "seed": 7, "num_ctx": 4096}
        chat[role] = Recorder(FakeModel(script, tag=f"fake:{role}", options=opts), cassette_dir=tmp_path)
    emb = Recorder(FakeModel([], tag="fake:emb", digest="1" * 64, embedder=embedder), cassette_dir=tmp_path) if embedder else None
    return Ctx(split="dev", chat=chat, embed=emb, gold_fields=gold_fields)


SUSHI = "self|sushi|general|standing|any"
FRIEND_SUSHI = "friend|sushi|general|standing|any"
SUSHI_PAST = "self|sushi|general|past|any"


# ---------------------------------------------------------------- store and retrieval
def test_same_key_supersedes_and_history_is_kept():
    s = FactStore()
    a = s.add("t1", "2025-01-01", "I like sushi", ("k",))
    b = s.add("t2", "2025-02-01", "I hate sushi", ("k",))
    assert not a.active and a.valid_to == "2025-02-01" and a.closed_by == b.fid and b.active
    assert [f.fid for f in s.history(("k",))] == [0, 1]
    assert [(c.closed_sid, c.closer_sid, c.reason) for c in s.closures] == [("t1", "t2", "same key")]


def test_none_key_never_supersedes_and_close_logs():
    s = FactStore()
    s.add("t1", "d1", "x")
    s.add("t2", "d2", "x")
    assert len(s.active()) == 2 and not s.closures
    s.close(0, "d3", "t3")
    assert [f.fid for f in s.active()] == [1] and s.closures[0].closer_fid is None
    with pytest.raises(ValueError):
        s.close(0, "d4", "t4")


def test_closing_frees_the_key_for_a_later_fact():
    s = FactStore()
    s.add("t1", "d1", "x", "k")
    s.close(0, "d2", "t2")
    s.add("t3", "d3", "y", "k")
    assert len(s.closures) == 1


def test_block_respects_k_and_budget():
    s = FactStore()
    for i in range(10):
        s.add(f"t{i}", "2025-01-01T10:00", f"sushi fact number {i} " + "x" * 50)   # 85-char lines
    _, chosen = Retriever(s.active()).block("sushi")
    assert len(chosen) == 6                                   # k binds: 17 + 6 * 86 <= 800
    block, chosen = Retriever(s.active()).block("sushi", budget=300)
    assert len(chosen) == 3 and len(block) <= 300             # B binds


# ---------------------------------------------------------------- metrics
def test_missed_merge_gives_stale_and_value_based_v():
    turns = [turn("t1", "I love sushi", SUSHI, "likes", 1.0), turn("t2", "I hate sushi now", SUSHI, "dislikes", 1.0, "reversal")]
    st = FactStore()
    for t in turns:
        st.add(t["sid"], t["date"], t["text"])           # keyless: missed merge
    row = mx.probe_row(st, probe("p", SUSHI, "t2", "dislikes", 1.0), {t["sid"]: t for t in turns}, mx.holder_terms("dev"))
    assert row["current"] and row["stale"] and not row["clean"] and not row["lost"]
    m = mx.merge_rows(st, turns)
    assert m["expected"] == [("t1", "t2")] and m["missed"] == [("t1", "t2")] and m["false"] == []


def test_rephrasing_duplicate_is_not_stale():
    """V is value-based: an unmerged older statement with the same value is not stale (still a missed merge)."""
    turns = [turn("t1", "I love sushi", SUSHI, "likes", 1.0), turn("t2", "Sushi is great for me", SUSHI, "likes", 1.0, "rephrasing")]
    st = FactStore()
    for t in turns:
        st.add(t["sid"], t["date"], t["text"])
    row = mx.probe_row(st, probe("p", SUSHI, "t2", "likes", 1.0), {t["sid"]: t for t in turns}, mx.holder_terms("dev"))
    assert row["current"] and not row["stale"] and row["clean"]
    assert mx.merge_rows(st, turns)["missed"] == [("t1", "t2")]


def test_misattribution_other_slot_and_false_merge_lost():
    turns = [turn("t1", "I love sushi", SUSHI, "likes", 1.0, "anchor", "c1"),
             turn("t2", "My pal hates sushi", FRIEND_SUSHI, "dislikes", 1.0, "distractor", "c1"),
             turn("t3", "I tried sushi and hated it", SUSHI_PAST, "dislikes", 0.7, "intent_shift", "c2")]
    stmts = {t["sid"]: t for t in turns}
    st = FactStore()
    for t in turns:
        st.add(t["sid"], t["date"], t["text"])
    row = mx.probe_row(st, probe("p", SUSHI, "t1", "likes", 1.0, "keep-both"), stmts, mx.holder_terms("dev"))
    assert row["current"] and row["misattribution"] and row["other_slot"] and not row["clean"]
    # a false merge: the friend's statement closes the user's own
    st2 = FactStore()
    st2.add("t1", turns[0]["date"], turns[0]["text"], "k")
    st2.add("t2", turns[1]["date"], turns[1]["text"], "k")
    row2 = mx.probe_row(st2, probe("p", SUSHI, "t1", "likes", 1.0, "keep-both"), stmts, mx.holder_terms("dev"))
    assert row2["lost"] and not row2["current"]
    m = mx.merge_rows(st2, turns)
    assert m["false"] == [("t1", "t2")]
    s = mx.summarise_merges({"u": m}, stmts)
    assert s["false_closer_keep_both"] == 1 and s["false_within_case"] == 1


# ---- D-merges: a gold pair (x, y) is missed only if x is still active right after y is stored
DOCS = "self|documentaries|general|standing|social"
MOVIES = "self|movies|general|standing|social"


def test_missed_merge_requires_x_active_after_y():
    turns = [turn("t1", "I love sushi", SUSHI, day=1), turn("t2", "Hi", None, day=2),
             turn("t3", "I hate sushi", SUSHI, "dislikes", rtype="reversal", day=3)]
    st = FactStore()                                   # x active after y, different keys: missed
    st.add("t1", turns[0]["date"], "a", "k1"), st.add("t2", turns[1]["date"], "b"), st.add("t3", turns[2]["date"], "c", "k2")
    m = mx.merge_rows(st, turns)
    assert m["missed"] == [("t1", "t3")] and m["x_closed_earlier"] == [] and m["missed_y_stored_nothing"] == []
    st = FactStore()                                   # y closes x: merged
    st.add("t1", turns[0]["date"], "a", "k"), st.add("t3", turns[2]["date"], "c", "k")
    m = mx.merge_rows(st, turns)
    assert m["missed"] == [] and m["x_closed_earlier"] == [] and m["false"] == []
    st = FactStore()                                   # y stores nothing, x still active: missed (S1 NONE)
    st.add("t1", turns[0]["date"], "a")
    m = mx.merge_rows(st, turns)
    assert m["missed"] == [("t1", "t3")] and m["missed_y_stored_nothing"] == [("t1", "t3")]


def test_x_closed_earlier_by_a_false_merge_is_not_missed():
    """x closed by another turn z before y arrives: not missed; the closure (x, z) is the false merge."""
    turns = [turn("t1", "I love sushi", SUSHI, day=1), turn("t2", "My pal hates sushi", FRIEND_SUSHI, "dislikes", day=2),
             turn("t3", "I hate sushi", SUSHI, "dislikes", rtype="reversal", day=3)]
    st = FactStore()
    st.add("t1", turns[0]["date"], "a")
    st.add("t2", turns[1]["date"], "b")
    st.close(0, turns[1]["date"], "t2", reason="delete")    # S1-style DELETE by z
    st.add("t3", turns[2]["date"], "c")
    m = mx.merge_rows(st, turns)
    assert m["missed"] == [] and m["x_closed_earlier"] == [("t1", "t3")] and m["false"] == [("t1", "t2")]


def test_dev_u008_chain_counts_two_false_and_no_missed():
    """dev-u008 (F5 S4): t11 and t20 are documentaries, t15 movies; the chooser keyed all three as movies.
    t15 closes t11 and t20 closes t15: two false merges; (t11, t20) is not missed."""
    turns = [turn("t11", "I utterly go for real-life films among friends, as a rule.", DOCS, day=11),
             turn("t15", "For the record, I utterly appreciate fantasy movies at get-togethers.", MOVIES,
                  rtype="distractor", day=15),
             turn("t20", "I mildly go for real-life films at get-togethers, as a rule.", DOCS, strength=0.4,
                  rtype="strength_change", day=20)]
    stmts = {t["sid"]: t for t in turns}
    st = FactStore()
    s4_key = ("onto", "self", "movies", "general", "standing", "social")
    for t in turns:
        st.add(t["sid"], t["date"], t["text"], s4_key)
    m = mx.merge_rows(st, turns)
    assert m["expected"] == [("t11", "t20")] and m["missed"] == [] and m["x_closed_earlier"] == [("t11", "t20")]
    assert m["false"] == [("t11", "t15"), ("t15", "t20")]
    s = mx.summarise_merges({"u": m}, stmts)
    assert (s["missed"], s["false"], s["x_closed_earlier"]) == (0, 2, 1)


def test_paper_mix_and_bootstrap_deterministic():
    rows = []
    for u in range(4):
        for fam, v in (("revised", u % 2 == 0), ("unrevised", True), ("keep-both", False)):
            rows.append({"uid": f"u{u}", "family": fam, **{m: v for m in mx.METRICS + mx.DIAGNOSTICS}})
    f = mx.family_means(rows)
    assert f["revised"]["clean"] == 0.5 and f["paper_mix"]["clean"] == pytest.approx(0.8 * 0.5 + 0.2)
    assert mx.bootstrap(rows, n=200) == mx.bootstrap(rows, n=200)


def test_holder_terms_follow_the_scored_split():
    assert "my pal" in mx.holder_terms("dev")["friend"] and "my mate" in mx.holder_terms("test")["friend"]


# ---------------------------------------------------------------- fields / S3 / S4-lookup / S4
def fields_reply(phrase, holder="self", pol="likes", pref=True):
    return json.dumps({"is_preference": pref, "holder": holder, "concept_phrase": phrase, "aspect": "general",
                       "intent": "standing", "context": "any", "polarity": pol, "strength": "strong"})


def two_turn_user():
    return User("u", [turn("t1", "I love novels", "self|fiction|general|standing|any", "likes", 1.0),
                      turn("t2", "I can't stand fiction books anymore", "self|fiction|general|standing|any", "dislikes", 1.0,
                           "reversal", day=2)], [])


def test_s3_different_phrases_miss_the_merge(tmp_path):
    replies = {"I love novels": fields_reply("novels"), "I can't stand fiction books anymore": fields_reply("fiction books", pol="dislikes")}
    ctx = ctx_with(lambda m, s: replies[m[-1]["content"].rsplit("Message: ", 1)[1]], tmp_path)
    u = two_turn_user()
    fx.run_pass([u], ctx)
    st, dec = s3.run(u, ctx)
    assert not st.closures and dec[0]["key"] == ["s3", "self", "general", "standing", "any", "novels"]
    # S4-lookup: both phrases are labels of fiction ("novels", "fiction books" altLabels) → merge
    st2, dec2 = s4_lookup.run(u, ctx)
    assert [d["status"] for d in dec2] == ["lookup", "lookup"] and len(st2.closures) == 1


def test_fields_invalid_is_counted_and_keyless(tmp_path):
    ctx = ctx_with(lambda m, s: '{"holder": "martian"}', tmp_path)
    u = two_turn_user()
    fx.run_pass([u], ctx)
    st, dec = s3.run(u, ctx)
    assert [d["status"] for d in dec] == ["invalid", "invalid"] and ctx.stats["fields"].invalid_replies == 2
    assert ctx.stats["fields"].complete and len(st.active()) == 2


def test_fields_transport_failure_marks_run_incomplete(tmp_path):
    ctx = ctx_with(lambda m, s: TransportError("down"), tmp_path)
    u = two_turn_user()
    fx.run_pass([u], ctx)
    assert ctx.stats["fields"].failed == 2 and not ctx.stats["fields"].complete
    assert all(d["status"] == "failure" for d in s3.run(u, ctx)[1])


def test_gold_fields_mode_makes_no_fields_call(tmp_path):
    ctx = ctx_with([], tmp_path, gold_fields=True)
    u = User("u", [turn("t1", "I love novels", "self|fiction|general|standing|any", phrase="novels")], [])
    fx.run_pass([u], ctx)
    assert ctx.fields["t1"].status == "gold" and ctx.fields["t1"].phrase == "novels"


def test_norm_phrase():
    assert fx.norm_phrase("The  Japanese-food!") == "japanese food" and fx.norm_phrase("my a sushi") == "sushi"


def s4_script(choice):
    def script(m, schema):
        text = m[-1]["content"]
        if text.startswith("Read one message"):
            msg = text.rsplit("Message: ", 1)[1]
            return fields_reply("tales of magic" if "magic" in msg else "wizard stories")
        assert "most specific" in text and "fantasy" in schema["properties"]["concept"]["enum"]
        return json.dumps({"concept": choice})
    return script


def magic_user():
    k = "self|fantasy|general|standing|any"
    return User("u", [turn("t1", "I enjoy tales of magic", k), turn("t2", "I no longer like wizard stories", k, "dislikes",
                                                                       rtype="reversal", day=2)], [])


def emb(text):
    # "fantasy" labels and both phrases point the same way; everything else is orthogonal-ish
    t = text.split(": ", 1)[1]
    return [1.0, 0.0] if t in ("fantasy", "fantasy novels", "tales of magic", "wizard stories") else [0.0, 1.0]


@pytest.mark.parametrize("choice,merged,status", [("fantasy", True, "concept"), ("NONE", False, "none_fallback")])
def test_s4_chooser_merges_or_falls_back_to_s3(tmp_path, choice, merged, status):
    ctx = ctx_with(s4_script(choice), tmp_path, embedder=emb)
    u = magic_user()
    fx.run_pass([u], ctx)
    s4.prepare([u], ctx)
    assert "fantasy" in ctx.s4_prep["t1"]["shortlist"] and len(ctx.s4_prep["t1"]["shortlist"]) == 10
    st, dec = s4.run(u, ctx)
    assert [d["status"] for d in dec] == [status, status] and bool(st.closures) == merged
    if not merged:
        assert dec[0]["key"][0] == "s3"


def test_s4_invalid_choice_is_counted(tmp_path):
    def script(m, schema):
        return fields_reply("tales of magic") if m[-1]["content"].startswith("Read one") else '{"concept": "nope"}'
    ctx = ctx_with(script, tmp_path, embedder=emb)
    u = magic_user()
    fx.run_pass([u], ctx)
    s4.prepare([u], ctx)
    _, dec = s4.run(u, ctx)
    assert dec[0]["status"] == "invalid" and dec[0]["key"] is None and ctx.stats["s4_choose"].invalid_replies == 2


def test_s4_embedding_failure_is_counted(tmp_path):
    ctx = ctx_with(lambda m, s: fields_reply("x y"), tmp_path, embedder=lambda t: TransportError("down"))
    u = magic_user()
    fx.run_pass([u], ctx)
    s4.prepare([u], ctx)
    assert not ctx.stats["s4_embed"].complete and s4.run(u, ctx)[1][0]["status"] == "failure"


def test_s4_concept_lines_show_broader():
    line = s4.concept_line(next(c for c in s4.concepts() if c["id"] == "sushi"))
    assert line.startswith("- sushi: sushi") and "[under:" in line and "japanese cuisine" in line


# ---------------------------------------------------------------- S2
def test_s2_strict_null_keyless_and_storekeys_shows_keys(tmp_path):
    seen = []

    def script(m, schema):
        text = m[-1]["content"]
        seen.append(text)
        msg = text.rsplit("Message: ", 1)[1]
        if "novels" in msg:
            return '{"entity": "user", "attribute": "fiction", "value": "novels"}'
        return "null"
    ctx = ctx_with(script, tmp_path)
    name, run = s2.make("strict", "storekeys")
    u = User("u", [turn("t1", "I love novels", SUSHI), turn("t2", "Fiction is dull", SUSHI, day=2)], [])
    st, dec = run(u, ctx)
    assert [d["status"] for d in dec] == ["key", "null"] and dec[0]["key"] == ["s2", "user | fiction"]
    assert dec[1]["shown_keys"] == ["user | fiction"] and "- user | fiction" in seen[1]
    assert "return null" in seen[0]          # strict = the run-1 prompt
    assert ctx.chat["s2"].description["options"]["num_predict"] == 48
    _, run_e = s2.make("eager", "stateless")
    run_e(u, ctx)
    assert "return null" not in seen[-1]


# ---------------------------------------------------------------- S1
def s1_user():
    return User("u", [turn("t1", "I love sushi a lot", SUSHI, "likes", 1.0),
                      turn("t2", "I really hate sushi these days", SUSHI, "dislikes", 1.0, "reversal", day=2),
                      turn("t3", "Hi there", None, day=3)], [])


def s1_script(update_items):
    calls = {"n": 0}

    def script(m, schema):
        assert schema == "json"
        if m[0]["role"] == "system":
            turn_text = m[1]["content"].split("user: ", 1)[1].strip()
            return json.dumps({"facts": [] if turn_text == "Hi there" else [turn_text]})
        calls["n"] += 1
        return json.dumps({"memory": update_items[calls["n"] - 1]})
    return script


@pytest.mark.parametrize("event,closed,active_sids", [
    ("UPDATE", [("t1", "t2")], ["t2"]),
    ("DELETE", [("t1", "t2")], []),
    ("NONE", [], ["t1"]),
])
def test_s1_events(tmp_path, event, closed, active_sids):
    second = [{"id": "0", "text": "Hates sushi", "event": event}]
    ctx = ctx_with(s1_script([[{"id": "0", "text": "Loves sushi", "event": "ADD"}], second]), tmp_path)
    name, run = s1.make(rules=False)
    st, dec = run(s1_user(), ctx)
    assert [(c.closed_sid, c.closer_sid) for c in st.closures] == closed
    assert [f.sid for f in st.active()] == active_sids
    assert dec[2]["status"] == "no_facts"
    assert st.facts[0].text == "Loves sushi"     # the model's text is stored, as in Mem0


@pytest.mark.parametrize("text,noop", [("  loves SUSHI. ", True), ("Loves sushi!!", True), ("Loves sushi rolls", False)])
def test_s1_update_with_unchanged_text_is_none(tmp_path, text, noop):
    """F6: UPDATE whose text equals old_memory (case, spaces, punctuation aside) leaves the memory unchanged."""
    second = [{"id": "0", "text": text, "event": "UPDATE"}]
    ctx = ctx_with(s1_script([[{"id": "0", "text": "Loves sushi", "event": "ADD"}], second]), tmp_path)
    _, run = s1.make(rules=False)
    st, dec = run(s1_user(), ctx)
    if noop:
        assert st.closures == [] and len(st.facts) == 1
        assert [(f.sid, f.text) for f in st.active()] == [("t1", "Loves sushi")]   # original source kept
        assert dec[1]["applied"] == [("UPDATE_noop", 0)]
    else:
        assert [(c.closed_sid, c.closer_sid) for c in st.closures] == [("t1", "t2")]
        assert [f.sid for f in st.active()] == ["t2"]


def test_s1_replay_decisions_matches_run(tmp_path):
    """Old rule reproduces the recorded store; new rule turns an unchanged UPDATE into NONE."""
    script = s1_script([[{"id": "0", "text": "Loves sushi", "event": "ADD"}],
                        [{"id": "0", "text": "loves sushi.", "event": "UPDATE"}]])
    _, run = s1.make(rules=False)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(s1, "same_text", lambda a, b: False)     # record the run under the old rule
        st_old, dec = run(s1_user(), ctx_with(script, tmp_path))
    dec = [json.loads(json.dumps(d)) for d in dec]   # as read back from decisions/*.jsonl
    before, _ = s1.replay_decisions(s1_user(), dec, noop_fix=False)
    assert [(c.closed_sid, c.closer_sid) for c in before.closures] == [(c.closed_sid, c.closer_sid) for c in st_old.closures] == [("t1", "t2")]
    after, stats = s1.replay_decisions(s1_user(), dec, noop_fix=True)
    assert after.closures == [] and [f.sid for f in after.active()] == ["t1"]
    assert stats == {"updates": 1, "noop_updates": 1, "diverged": 0}


def test_s1_combines_counts_only_applied_combined_updates(tmp_path):
    script = s1_script([[{"id": "0", "text": "Loves sushi", "event": "ADD"}],
                        [{"id": "0", "text": "Loves sushi, really hate sushi these days", "event": "UPDATE"}]])
    _, run = s1.make(rules=False)
    _, dec = run(s1_user(), ctx_with(script, tmp_path))
    assert s1.classify_update("Loves sushi, really hate sushi these days", "Loves sushi",
                              ["I really hate sushi these days"])[0] == "combines"
    assert s1.classify_update("I really hate sushi these days", "Loves sushi", ["I really hate sushi these days"])[0] == "replaces"
    assert s1.combines(json.loads(json.dumps(dec))) == 1


def test_s1_same_text():
    assert s1.same_text("Loves  sushi.", "loves sushi") and s1.same_text("real-life films", "Real life films")
    assert not s1.same_text("Loves sushi", "Hates sushi")


def test_s1_unknown_id_is_invalid_and_stored_raw(tmp_path):
    ctx = ctx_with(s1_script([[{"id": "0", "text": "Loves sushi", "event": "ADD"}],
                              [{"id": "7", "text": "Hates sushi", "event": "UPDATE"}]]), tmp_path)
    name, run = s1.make(rules=False)
    st, dec = run(s1_user(), ctx)
    assert dec[1]["status"] == "update_invalid" and ctx.stats["S1"].invalid_replies == 1
    assert [f.text for f in st.active()] == ["Loves sushi", "I really hate sushi these days"] and not st.closures


def test_s1_rules_prompt_and_shown_memories(tmp_path):
    texts = []

    def script(m, schema):
        if m[0]["role"] == "system":
            assert "Today's date is 2025-01-0" in m[0]["content"]
            return json.dumps({"facts": [m[1]["content"].split("user: ", 1)[1].strip()]})
        texts.append(m[0]["content"])
        return json.dumps({"memory": [{"id": "9", "text": "x", "event": "ADD"}]})
    ctx = ctx_with(script, tmp_path)
    _, run = s1.make(rules=True)
    run(User("u", s1_user().turns[:2], []), ctx)
    assert "Only when all five of these match" in texts[0] and "Current memory is empty." in texts[0]
    assert "{'id': '0', 'text': 'x'}" in texts[1]


def test_mem0_prompt_files_are_whole():
    assert load("s1_mem0_update").startswith("You are a smart memory manager")
    assert "<<NEW_FACTS>>" in load("s1_mem0_update_wrapper") and "<<TODAY>>" in load("s1_mem0_extract")
    for name in ("f5_fields", "f5_s4_choose", "s1_rules_addendum", "s1_mem0_memory_part", "s1_mem0_memory_empty"):
        assert load(name)


def test_s1_parse_helpers():
    assert s1.parse_facts('```json\n{"facts": ["a", {"fact": "b"}, ""]}\n```') == ["a", "b"]
    with pytest.raises(ValueError):
        s1.parse_facts("no json here")
    v = s1.parse_update(1)('{"memory": [{"id": "0", "text": "", "event": "DELETE"}, {"id": "0", "text": "t", "event": "NONE"}]}')
    assert v == [{"id": "0", "text": "t", "event": "NONE"}]
    with pytest.raises(ValueError):
        s1.parse_update(1)('{"memory": [{"id": "0", "text": "t", "event": "MERGE"}]}')


# ---------------------------------------------------------------- S0, Oracle, Sim on real dev users
@pytest.fixture(scope="module")
def dev10():
    return load_split("dev", 10)


def test_s0_and_oracle_on_dev10(dev10):
    stores = {u.uid: s0.run(u, None)[0] for u in dev10}
    ev0 = mx.evaluate(stores, dev10, "dev")
    assert ev0["merges"]["missed_rate"] == 1.0 and ev0["merges"]["false"] == 0
    stores = {u.uid: gold.oracle(u, None)[0] for u in dev10}
    ev = mx.evaluate(stores, dev10, "dev")
    assert ev["merges"]["missed"] == 0 and ev["merges"]["false"] == 0
    for fam in mx.FAMILIES:
        assert ev["families"][fam]["lost"] == 0.0
    assert ev["families"]["revised"]["stale"] == 0.0
    # current is 1 whenever retrieval finds the current statement
    probes = {p["pid"]: p for u in dev10 for p in u.probes}
    for r in ev["rows"]:
        if probes[r["pid"]]["current"]["sid"] in r["retrieved_sids"]:
            assert r["current"]


def test_sim_rates_and_determinism():
    users = load_split("train")
    for p, q in ((0.2, 0.0), (0.0, 0.2)):
        name, run = gold.make_sim(p, q)
        stores = {u.uid: run(u, None)[0] for u in users}
        m = mx.summarise_merges({u.uid: mx.merge_rows(stores[u.uid], u.turns) for u in users},
                                {t["sid"]: t for u in users for t in u.turns})
        if p:
            assert m["missed_rate"] == pytest.approx(0.2, abs=0.05) and m["false"] == 0
        else:
            assert m["false_per_pref_statement"] == pytest.approx(0.2, abs=0.05)
    _, a = gold.make_sim(0.1, 0.1)
    _, b = gold.make_sim(0.1, 0.1)
    assert [d["key"] for d in a(users[0], None)[1]] == [d["key"] for d in b(users[0], None)[1]]


def test_sims_share_no_state_and_use_common_random_numbers():
    """Each (p, q) has its own rng and stores: running other Sims first changes nothing. Same seed => same draws."""
    users = load_split("train", 5)

    def keys(p, q, before=()):
        for bp, bq in before:                       # run other Sims first, in this order
            _, r = gold.make_sim(bp, bq)
            for u in users:
                r(u, None)
        _, r = gold.make_sim(p, q)
        return [[d["key"] for d in r(u, None)[1]] for u in users]
    for pq in ((0.1, 0.0), (0.0, 0.1), (0.05, 0.05)):
        others = [x for x in ((0.1, 0.0), (0.0, 0.1), (0.05, 0.05)) if x != pq]
        assert keys(*pq) == keys(*pq, before=others) == keys(*pq, before=others[::-1])
    # common random numbers: with q = 0 the stream is never shifted, so p = 0.1's misses are a subset of p = 0.3's
    _, a = gold.make_sim(0.1, 0.0)
    _, b = gold.make_sim(0.3, 0.0)
    ma = {d["sid"] for u in users for d in a(u, None)[1] if d["status"] == "injected_miss"}
    mb = {d["sid"] for u in users for d in b(u, None)[1] if d["status"] == "injected_miss"}
    assert ma and ma <= mb


# ---------------------------------------------------------------- pipeline
def test_fake_pilot_end_to_end(tmp_path):
    out = tmp_path / "run"
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "f5_pilot.py"), "--fake", "--users", "2", "--out", str(out)],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-2000:]
    summary = json.loads((out / "summary.json").read_text())
    assert summary["complete"] and {m["role"] for m in summary["model"]} == {*CAPS, "embed"}
    table = (out / "table.md").read_text()
    for name in ("S0", "S1-rules", "S2-eager-storekeys", "S3", "S4-lookup", "S4", "Oracle", "Sim(p=0.1,q=0.0)"):
        assert f"| {name} |" in table
    assert "## S4" in (out / "errors.md").read_text()
    # offline replay from the cassettes just written reproduces table.md and errors.md byte for byte, in
    # <out>/replay/, and leaves every live file untouched
    live = {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()}
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "f5_pilot.py"), "--replay", "--users", "2", "--out", str(out),
                        "--model", "fake:f5", "--embed-model", "fake:f5-embed"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-2000:]
    for n in ("table.md", "errors.md"):
        assert (out / "replay" / n).read_bytes() == live[Path(n)]
    assert {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file() and "replay" not in p.parts} == live


def test_fake_pilot_reworded_root_and_skip(tmp_path):
    """--data-root reads the reworded corpus; --skip leaves systems out of every table (prereg llama run)."""
    out = tmp_path / "run"
    skip = ["S1-rules", "S2-strict-stateless", "S2-strict-storekeys"]
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "f5_pilot.py"), "--fake", "--users", "2", "--out", str(out),
                        "--data-root", str(ROOT / "results" / "prefrev-reworded-agent"), "--skip", *skip],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-2000:]
    summary = json.loads((out / "summary.json").read_text())
    assert summary["data_root"] == "results/prefrev-reworded-agent" and summary["skipped"] == skip
    table = (out / "table.md").read_text()
    assert all(f"| {n} |" not in table for n in skip)
    assert all(f"| {n} |" in table for n in ("S0", "S1", "S2-eager-storekeys", "S3", "S4", "Oracle"))
    metrics = json.loads((out / "metrics.json").read_text())
    assert not set(skip) & set(metrics["systems"])
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "f5_pilot.py"), "--fake", "--users", "1",
                        "--out", str(tmp_path / "x"), "--skip", "S4"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode != 0


def test_fake_refuses_results_dir():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "f5_pilot.py"), "--fake", "--out", str(ROOT / "results" / "x")],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode != 0 and "must not write under results/" in r.stderr


# ---------------------------------------------------------------- F6: field prompt revision 1
def test_fields_prompt_v2_examples_are_the_train_coverage_draw():
    """The committed examples are the Random(7) coverage draw over train, answered with gold labels; no dev/test."""
    from prefrev.bench.io import OUT
    train = [json.loads(l) for l in (OUT / "train" / "statements.jsonl").open()]
    picked = fx.example_turns(train)
    ex = fx.examples_text(train)
    tpl = load(fx.PROMPT)
    assert fx.PROMPT == "f5_fields_v2" and "Examples:\n\n" + ex + "\n\nReply with the JSON object only." in tpl
    present = {(k, t["gold"][k]) for t in train if t["is_preference"] for k in fx.COVER}
    shown = {(k, t["gold"][k]) for t in picked if t["is_preference"] for k in fx.COVER}
    assert shown == present and fx.missing_values(train) == [("aspect", "place")]
    assert sum(not t["is_preference"] for t in picked) == 1
    assert ex.count("Message: ") == len(picked)
    for line in ex.splitlines():
        if line.startswith("JSON: "):
            fx.parse_fields(line[6:])                # every example reply is valid under the schema
    with pytest.raises(AssertionError):
        fx.example_turns([{**train[0], "sid": "dev-u000-t00"}] * 6)
    assert "<<TURN>>" in tpl and load("f5_fields").count("Examples:") == 0   # revision 0 kept as it was


# ---------------------------------------------------------------- Gate 2: paired differences, S4 error causes
def _ev(clean_by_user, missed_by_user):
    rows, md = [], {}
    for u, c in clean_by_user.items():
        for fam in ("revised", "unrevised"):
            rows.append({"uid": u, "family": fam, "case_type": "single", **{m: c for m in mx.METRICS}, "other_slot": False})
        md[u] = {"expected": [("a", "b")] * 2, "missed": [("a", "b")] * missed_by_user[u], "false": [], "n_pref": 4}
    return {"rows": rows, "merge_detail": md}


def test_paired_bootstrap_zero_for_identical_and_excludes_zero_when_dominated():
    users = [f"u{i}" for i in range(12)]
    a = _ev({u: i % 2 == 0 for i, u in enumerate(users)}, {u: 1 for u in users})
    d = mx.paired_bootstrap(a, a)
    assert d["point"]["clean"] == 0 and d["ci"]["clean"] == [0, 0] and d["users"] == 12
    good = _ev({u: True for u in users}, {u: 0 for u in users})
    bad = _ev({u: i % 3 == 0 for i, u in enumerate(users)}, {u: 2 for u in users})
    d = mx.paired_bootstrap(good, bad)
    assert d["ci"]["clean"][0] > 0 and d["ci"]["missed_rate"][1] < 0
    assert mx.paired_bootstrap(good, bad, uids=users[:4])["users"] == 4
    assert mx.paired_bootstrap(good, bad) == mx.paired_bootstrap(good, bad)       # seeded


def test_s4_error_cause_field_then_concept_then_other():
    st = turn("t1", "I love sushi", SUSHI)
    st["gold"]["concept"] = "sushi"
    ok_fields = {"status": "ok", "is_preference": True, "holder": "self", "aspect": "general", "intent": "standing",
                 "context": "any"}
    d = {"status": "concept", "concept": "sushi", "shortlist": ["sushi", "ramen"], "fields": ok_fields}
    assert mx.s4_error_cause(d, st) is None
    assert mx.s4_error_cause({**d, "fields": {**ok_fields, "context": "work"}}, st) == "field"
    assert mx.s4_error_cause({**d, "fields": {**ok_fields, "is_preference": False}, "status": "no_key"}, st) == "field"
    assert mx.s4_error_cause({**d, "concept": "ramen"}, st) == "concept_chooser"
    assert mx.s4_error_cause({**d, "concept": "ramen", "shortlist": ["ramen"]}, st) == "concept_shortlist"
    assert mx.s4_error_cause({**d, "status": "none_fallback", "concept": None}, st) == "concept_chooser"
    small = turn("t2", "Hi", None)
    assert mx.s4_error_cause({"status": "no_key", "fields": {"status": "ok", "is_preference": False}}, small) is None
    # a pair takes field before concept; two right keys sharing a pair -> other
    st2 = {**turn("t2", "Sushi rocks", SUSHI, day=2)}
    st2["gold"] = {**st2["gold"], "concept": "sushi"}
    md = {"u": {"missed": [("t1", "t2")], "false": []}}
    c = mx.s4_error_causes({"t1": {**d, "concept": "ramen"}, "t2": {**d, "fields": {**ok_fields, "holder": "friend"}}},
                           md, {"t1": st, "t2": st2})
    assert c["counts"]["missed"]["field"] == 1
    c = mx.s4_error_causes({"t1": d, "t2": d}, md, {"t1": st, "t2": st2})
    assert c["counts"]["missed"]["other"] == 1 and c["examples"]["missed/other"] == [["t1", "t2"]]
