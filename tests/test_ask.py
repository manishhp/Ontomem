import pytest

from prefrev.ask import Answer, Failure, RunStats, ask
from prefrev.llm import FakeModel, TransportError
from prefrev.recorder import Recorder, UnrecordedRequest

MSG = [{"role": "user", "content": "pick"}]
SCHEMA = {"type": "object", "properties": {"choice": {"type": "string"}}, "required": ["choice"]}


def choice(reply: str) -> str:
    import json
    try:
        v = json.loads(reply)["choice"]
    except (ValueError, KeyError, TypeError) as e:
        raise ValueError(str(e)) from e
    if v not in {"ADD", "UPDATE", "DELETE", "NONE"}:
        raise ValueError(f"bad choice {v!r}")
    return v


def test_first_try_succeeds(tmp_path):
    stats = RunStats()
    out = ask(Recorder(FakeModel(['{"choice": "ADD"}']), cassette_dir=tmp_path), MSG, schema=SCHEMA,
              validate=choice, stats=stats)
    assert out == Answer(value="ADD", raw='{"choice": "ADD"}', tries=1)
    assert stats.complete and stats.answered == 1 and stats.retried == 0


def test_retry_after_invalid_reply_succeeds_and_replays(tmp_path):
    stats = RunStats()
    rec = Recorder(FakeModel(['{"choice": "MAYBE"}', '{"choice": "UPDATE"}']), cassette_dir=tmp_path)
    out = ask(rec, MSG, schema=SCHEMA, validate=choice, stats=stats)
    assert isinstance(out, Answer) and out.value == "UPDATE" and out.tries == 2
    assert stats.complete and stats.retried == 1 and stats.invalid_replies == 1

    stats2 = RunStats()
    out2 = ask(Recorder.offline("fake:test", cassette_dir=tmp_path), MSG, schema=SCHEMA, validate=choice, stats=stats2)
    assert out2 == out and stats2.as_dict() == stats.as_dict()


def test_retry_after_transport_error_succeeds(tmp_path):
    stats = RunStats()
    rec = Recorder(FakeModel([TransportError("refused"), '{"choice": "NONE"}']), cassette_dir=tmp_path)
    out = ask(rec, MSG, schema=SCHEMA, validate=choice, stats=stats)
    assert isinstance(out, Answer) and out.value == "NONE"
    assert stats.transport_errors == 1 and stats.complete
    # the outage left no trace in the cassette; the good reply is attempt 0
    assert Recorder.offline("fake:test", cassette_dir=tmp_path).chat(MSG, SCHEMA, attempt=0) == '{"choice": "NONE"}'


def test_two_invalid_replies_fail_counted_no_default(tmp_path):
    stats = RunStats()
    rec = Recorder(FakeModel(["garbage", '{"choice": "maybe"}']), cassette_dir=tmp_path)
    out = ask(rec, MSG, schema=SCHEMA, validate=choice, stats=stats, item_id="q1")
    assert isinstance(out, Failure)
    assert not hasattr(out, "value")
    assert out.raw == '{"choice": "maybe"}' and out.reason.startswith("invalid")
    assert stats.failed == 1 and not stats.complete
    assert stats.failures[0]["item"] == "q1" and len(stats.failures[0]["reasons"]) == 2


def test_two_transport_errors_fail_and_write_nothing(tmp_path):
    stats = RunStats()
    rec = Recorder(FakeModel([TransportError("refused"), TransportError("timeout")]), cassette_dir=tmp_path)
    out = ask(rec, MSG, stats=stats)
    assert isinstance(out, Failure) and out.raw is None and out.reason.startswith("transport")
    assert not stats.complete and stats.transport_errors == 2
    assert not rec.path.exists()


def test_failure_replays_identically_offline(tmp_path):
    ask(Recorder(FakeModel(["x", "y"]), cassette_dir=tmp_path), MSG, schema=SCHEMA, stats=RunStats())
    stats = RunStats()
    out = ask(Recorder.offline("fake:test", cassette_dir=tmp_path), MSG, schema=SCHEMA, stats=stats)
    assert isinstance(out, Failure) and out.raw == "y" and not stats.complete


def test_default_validation_without_schema_accepts_text(tmp_path):
    out = ask(Recorder(FakeModel(["free text"]), cassette_dir=tmp_path), MSG, stats=RunStats())
    assert out.value == "free text"


def test_unrecorded_in_replay_propagates(tmp_path):
    rec = Recorder(FakeModel([]), mode="replay", cassette_dir=tmp_path)
    stats = RunStats()
    with pytest.raises(UnrecordedRequest):
        ask(rec, MSG, stats=stats)


def test_invalid_without_retry_is_final_and_not_a_run_failure(tmp_path):
    from prefrev.ask import Invalid
    model = FakeModel(["prose, not JSON"])
    stats = RunStats()
    out = ask(Recorder(model, cassette_dir=tmp_path), MSG, schema=SCHEMA, stats=stats, retry_invalid=False)
    assert isinstance(out, Invalid) and out.raw == "prose, not JSON"
    assert len(model.calls) == 1 and stats.retried == 0
    assert stats.invalid_replies == 1 and stats.complete


def test_transport_errors_still_fail_run_without_invalid_retry(tmp_path):
    stats = RunStats()
    rec = Recorder(FakeModel([TransportError("a"), TransportError("b")]), cassette_dir=tmp_path)
    out = ask(rec, MSG, stats=stats, retry_invalid=False)
    assert isinstance(out, Failure) and not stats.complete
