import json

import httpx
import pytest

from prefrev.llm import FakeModel, OllamaClient, TransportError

TAGS = {"models": [
    {"name": "llama3.2:3b", "model": "llama3.2:3b", "digest": "a80c4f17acd5" + "0" * 52,
     "details": {"quantization_level": "Q4_K_M", "parameter_size": "3.2B", "family": "llama"}},
    {"name": "qwen2.5:7b", "model": "qwen2.5:7b", "digest": "845dbda0ea48" + "1" * 52,
     "details": {"quantization_level": "Q4_K_M", "parameter_size": "7.6B", "family": "qwen2"}},
]}


def mock_ollama(seen: list, chat_reply="hello", status=200):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json=TAGS)
        if request.url.path == "/api/chat":
            seen.append(json.loads(request.content))
            if status != 200:
                return httpx.Response(status, json={"error": "boom"})
            return httpx.Response(200, json={"message": {"role": "assistant", "content": chat_reply}, "done": True})
        return httpx.Response(404)
    return httpx.MockTransport(handler)


def test_chat_sends_fixed_options_and_schema():
    seen = []
    c = OllamaClient("qwen2.5:7b", transport=mock_ollama(seen, '{"a": 1}'))
    schema = {"type": "object", "properties": {"a": {"type": "integer"}}}
    assert c.chat([{"role": "user", "content": "hi"}], schema) == '{"a": 1}'
    body = seen[0]
    assert body["model"] == "qwen2.5:7b"
    assert body["stream"] is False
    assert body["options"] == {"temperature": 0, "seed": 7, "num_ctx": 4096}
    assert body["format"] == schema


def test_chat_without_schema_sends_no_format_and_custom_num_ctx():
    seen = []
    c = OllamaClient("qwen2.5:7b", num_ctx=8192, options={"num_predict": 48}, transport=mock_ollama(seen))
    c.chat([{"role": "user", "content": "hi"}])
    assert "format" not in seen[0]
    assert seen[0]["options"] == {"num_predict": 48, "temperature": 0, "seed": 7, "num_ctx": 8192}


def test_temperature_and_seed_cannot_be_overridden():
    c = OllamaClient("qwen2.5:7b", options={"temperature": 0.7, "seed": 1}, transport=mock_ollama([]))
    assert c.options["temperature"] == 0 and c.options["seed"] == 7


def test_describe_reads_digest_and_quantisation_from_tags():
    c = OllamaClient("qwen2.5:7b", transport=mock_ollama([]))
    d = c.describe()
    assert d["tag"] == "qwen2.5:7b"
    assert d["digest"].startswith("845dbda0ea48")
    assert d["quantisation"] == "Q4_K_M"
    assert d["options"] == {"temperature": 0, "seed": 7, "num_ctx": 4096}


def test_describe_unknown_model_raises():
    with pytest.raises(TransportError):
        OllamaClient("nope:1b", transport=mock_ollama([])).describe()


@pytest.mark.parametrize("status", [500, 503, 404])
def test_http_error_status_is_transport_error(status):
    c = OllamaClient("qwen2.5:7b", transport=mock_ollama([], status=status))
    with pytest.raises(TransportError):
        c.chat([{"role": "user", "content": "hi"}])


@pytest.mark.parametrize("exc", [httpx.ConnectError("refused"), httpx.ReadTimeout("slow")])
def test_connection_failures_are_transport_errors(exc):
    def handler(request):
        raise exc
    c = OllamaClient("qwen2.5:7b", transport=httpx.MockTransport(handler))
    with pytest.raises(TransportError):
        c.chat([{"role": "user", "content": "hi"}])


def test_fake_model_script_and_exceptions():
    m = FakeModel(["a", TransportError("down"), "b"])
    assert m.chat([{"role": "user", "content": "1"}]) == "a"
    with pytest.raises(TransportError):
        m.chat([{"role": "user", "content": "2"}])
    assert m.chat([{"role": "user", "content": "3"}]) == "b"
    assert len(m.calls) == 3
    with pytest.raises(AssertionError):
        m.chat([{"role": "user", "content": "4"}])


def test_fake_model_function_script():
    m = FakeModel(lambda msgs, schema: msgs[-1]["content"].upper())
    assert m.chat([{"role": "user", "content": "x"}]) == "X"
