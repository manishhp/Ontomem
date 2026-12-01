"""Opt-in: `pytest -m ollama`. Needs a running Ollama with qwen2.5:7b.
Writes only to a temporary cassette folder, never results/cassettes."""
import pytest

from prefrev.ask import Answer, RunStats, ask
from prefrev.llm import OllamaClient
from prefrev.recorder import Recorder

pytestmark = pytest.mark.ollama


def test_real_call_records_and_replays_offline(tmp_path):
    client = OllamaClient("qwen2.5:7b", options={"num_predict": 16})
    rec = Recorder(client, cassette_dir=tmp_path)
    desc = rec.description
    assert desc["digest"] and desc["quantisation"]
    schema = {"type": "object", "properties": {"word": {"type": "string"}}, "required": ["word"]}
    msgs = [{"role": "user", "content": 'Reply as JSON: {"word": "ok"}'}]
    stats = RunStats()
    out = ask(rec, msgs, schema=schema, stats=stats)
    assert isinstance(out, Answer), stats.failures
    assert rec.model_calls >= 1 and rec.path.parent == tmp_path

    stats2 = RunStats()
    out2 = ask(Recorder.offline("qwen2.5:7b", cassette_dir=tmp_path), msgs, schema=schema, stats=stats2)
    assert out2 == out
