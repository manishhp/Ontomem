import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from prefrev.llm import FakeModel, TransportError
from prefrev.recorder import Recorder, UnrecordedRequest, cassette_name, request_key

MSG = [{"role": "user", "content": "hello"}]
DESC = {"tag": "fake:test", "digest": "f" * 64, "options": {"temperature": 0, "seed": 7, "num_ctx": 4096}}
SCHEMA = {"type": "object", "properties": {"k": {"type": "string"}}}


def test_cassette_name_sanitises_colon_and_uses_digest12():
    assert cassette_name("qwen2.5:7b", "845dbda0ea48abcdef") == "qwen2.5_7b-845dbda0ea48.jsonl"


@pytest.mark.parametrize("field,new", [
    ("tag", "fake:other"),
    ("digest", "e" * 64),
    ("options", {"temperature": 0, "seed": 7, "num_ctx": 8192}),
])
def test_key_changes_with_each_description_part(field, new):
    assert request_key({**DESC, field: new}, MSG, None) != request_key(DESC, MSG, None)


def test_key_changes_with_messages_and_schema():
    base = request_key(DESC, MSG, None)
    assert request_key(DESC, [{"role": "user", "content": "hello!"}], None) != base
    assert request_key(DESC, MSG, SCHEMA) != base


def test_key_ignores_fields_outside_identity():
    assert request_key({**DESC, "quantisation": "Q4_K_M", "backend": "x"}, MSG, None) == request_key(DESC, MSG, None)


json_leaf = st.one_of(st.none(), st.booleans(), st.integers(), st.text(max_size=5))
json_obj = st.dictionaries(st.text(max_size=5), json_leaf, max_size=6)


@given(json_obj)
def test_key_stable_under_dict_key_order(schema):
    reordered = dict(reversed(list(schema.items())))
    opts = DESC["options"]
    desc2 = {**DESC, "options": dict(reversed(list(opts.items())))}
    assert request_key(DESC, MSG, schema) == request_key(desc2, MSG, reordered)


def test_record_then_replay_offline_without_model_calls(tmp_path):
    model = FakeModel(["first reply"])
    rec = Recorder(model, cassette_dir=tmp_path)
    assert rec.chat(MSG) == "first reply"
    assert rec.model_calls == 1

    again = Recorder(FakeModel([]), cassette_dir=tmp_path)          # same tag+digest, empty script
    assert again.chat(MSG) == "first reply"
    assert again.model_calls == 0 and again.hits == 1

    off = Recorder.offline("fake:test", cassette_dir=tmp_path)      # no client at all
    assert off.chat(MSG) == "first reply"


def test_replay_of_unseen_request_raises(tmp_path):
    Recorder(FakeModel(["x"]), cassette_dir=tmp_path).chat(MSG)
    rep = Recorder(FakeModel([]), mode="replay", cassette_dir=tmp_path)
    with pytest.raises(UnrecordedRequest):
        rep.chat([{"role": "user", "content": "never asked"}])
    with pytest.raises(UnrecordedRequest):
        rep.chat(MSG, attempt=1)                                     # only attempt 0 recorded


def test_replay_never_calls_model(tmp_path):
    model = FakeModel(["should not be used"])
    rep = Recorder(model, mode="replay", cassette_dir=tmp_path)
    with pytest.raises(UnrecordedRequest):
        rep.chat(MSG)
    assert model.calls == []


def test_transport_error_is_not_written(tmp_path):
    rec = Recorder(FakeModel([TransportError("connection refused"), "late reply"]), cassette_dir=tmp_path)
    with pytest.raises(TransportError):
        rec.chat(MSG)
    assert not rec.path.exists()
    assert rec.chat(MSG) == "late reply"                              # re-run retries the call
    lines = rec.path.read_text().splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["response"] == "late reply"


def test_malformed_reply_is_written(tmp_path):
    rec = Recorder(FakeModel(["{not json"]), cassette_dir=tmp_path)
    assert rec.chat(MSG, SCHEMA) == "{not json"
    line = json.loads(rec.path.read_text())
    assert line["response"] == "{not json" and line["request"]["schema"] == SCHEMA
    assert line["model"]["digest"] == "f" * 64


def test_attempts_are_ordered_replies(tmp_path):
    rec = Recorder(FakeModel(["bad", "good"]), cassette_dir=tmp_path)
    assert rec.chat(MSG, attempt=0) == "bad"
    assert rec.chat(MSG, attempt=1) == "good"
    rep = Recorder.offline("fake:test", cassette_dir=tmp_path)
    assert [rep.chat(MSG, attempt=0), rep.chat(MSG, attempt=1)] == ["bad", "good"]


def test_cannot_skip_an_attempt(tmp_path):
    rec = Recorder(FakeModel(["x"]), cassette_dir=tmp_path)
    with pytest.raises(ValueError):
        rec.chat(MSG, attempt=1)


def test_different_digest_uses_different_cassette(tmp_path):
    Recorder(FakeModel(["a"]), cassette_dir=tmp_path).chat(MSG)
    other = Recorder(FakeModel([], digest="e" * 64), mode="replay", cassette_dir=tmp_path)
    with pytest.raises(UnrecordedRequest):
        other.chat(MSG)


def test_offline_picks_description_by_options(tmp_path):
    a = FakeModel(["x"], options={"num_predict": 32, "temperature": 0, "seed": 7, "num_ctx": 4096})
    b = FakeModel(["y"], options={"num_predict": 48, "temperature": 0, "seed": 7, "num_ctx": 4096})
    Recorder(a, cassette_dir=tmp_path).chat(MSG)
    Recorder(b, cassette_dir=tmp_path).chat(MSG)
    rep = Recorder.offline("fake:test", cassette_dir=tmp_path, options=b.describe()["options"])
    assert rep.chat(MSG) == "y"
    with pytest.raises(UnrecordedRequest):
        Recorder.offline("fake:test", cassette_dir=tmp_path, options={"num_predict": 1})


def test_embed_record_replay_and_elapsed(tmp_path):
    model = FakeModel([], embedder=lambda t: [1.0, 2.0])
    rec = Recorder(model, cassette_dir=tmp_path)
    assert rec.embed("hi") == [1.0, 2.0] and rec.model_calls == 1
    line = json.loads(rec.path.read_text().splitlines()[0])
    assert line["request"] == {"endpoint": "embed", "input": "hi"} and line["elapsed_s"] >= 0
    off = Recorder.offline("fake:test", cassette_dir=tmp_path)
    assert off.embed("hi") == [1.0, 2.0] and off.timed_replies == 1
    with pytest.raises(UnrecordedRequest):
        off.embed("other")
    # chat and embed share one cassette without clashing
    rec2 = Recorder(FakeModel(["r"]), cassette_dir=tmp_path)
    rec2.chat([{"role": "user", "content": "hi"}])
    assert rec2.embed("hi") == [1.0, 2.0]


def test_old_cassette_without_elapsed_still_replays(tmp_path):
    rec = Recorder(FakeModel(["r"]), cassette_dir=tmp_path)
    rec.chat(MSG)
    lines = [json.loads(l) for l in rec.path.read_text().splitlines()]
    for l in lines:
        del l["elapsed_s"]
    rec.path.write_text("".join(json.dumps(l) + "\n" for l in lines))
    off = Recorder.offline("fake:test", cassette_dir=tmp_path)
    assert off.chat(MSG) == "r" and off.timed_replies == 0 and off.seconds_per_reply() is None


def test_offline_does_not_confuse_tag_prefixes(tmp_path):
    Recorder(FakeModel(["a"], tag="fake:f5", digest="0" * 64), cassette_dir=tmp_path).chat(MSG)
    Recorder(FakeModel(["b"], tag="fake:f5-embed", digest="1" * 64), cassette_dir=tmp_path).chat(MSG)
    assert Recorder.offline("fake:f5", cassette_dir=tmp_path).chat(MSG) == "a"
    assert Recorder.offline("fake:f5-embed", cassette_dir=tmp_path).chat(MSG) == "b"


def test_run_dirs_replay_never_writes_into_the_live_folder(tmp_path):
    from prefrev.runinfo import run_dirs
    results, shared = tmp_path / "results", tmp_path / "results" / "cassettes"
    live = results / "some-run"
    assert run_dirs(live, False, results, shared) == (live, shared)
    assert run_dirs(live, True, results, shared) == (live / "replay", shared)    # same cassettes as the live run
    elsewhere = tmp_path / "scratch"
    assert run_dirs(elsewhere, True, results, shared) == (elsewhere / "replay", elsewhere / "cassettes")
