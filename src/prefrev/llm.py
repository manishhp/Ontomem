"""Model clients: a real Ollama client and a scripted fake for tests.

Every client exposes
    describe() -> dict   tag, digest, quantisation, options (cache identity + provenance)
    chat(messages, schema=None) -> str   the model's reply text
    embed(text) -> list[float]           one embedding (embedding models only)

`chat` raises TransportError when no model reply was obtained (timeout,
connection refused, HTTP error status, unparsable envelope). A reply that the
model did return, however malformed, is returned as text; judging it is the
caller's job (see prefrev.ask).
"""
from __future__ import annotations

from typing import Any, Callable, Sequence

import httpx

DEFAULT_URL = "http://localhost:11434"
DEFAULT_NUM_CTX = 4096
TEMPERATURE = 0
SEED = 7

Message = dict[str, str]


class TransportError(RuntimeError):
    """No reply came back from the model. Never cached; a re-run tries again."""


class OllamaClient:
    def __init__(
        self,
        tag: str,
        *,
        num_ctx: int = DEFAULT_NUM_CTX,
        options: dict[str, Any] | None = None,
        base_url: str = DEFAULT_URL,
        timeout: float = 120.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.tag = tag
        # temperature 0, seed 7 and an explicit num_ctx are always sent
        self.options: dict[str, Any] = {**(options or {}), "temperature": TEMPERATURE, "seed": SEED,
                                        "num_ctx": int(num_ctx)}
        self._http = httpx.Client(base_url=base_url, timeout=timeout, transport=transport)
        self._description: dict[str, Any] | None = None

    def describe(self) -> dict[str, Any]:
        if self._description is None:
            data = self._get_json("/api/tags")
            entry = next((m for m in data.get("models", []) if self.tag in (m.get("name"), m.get("model"))), None)
            if entry is None:
                raise TransportError(f"model {self.tag!r} not listed by {self._http.base_url}/api/tags")
            details = entry.get("details") or {}
            self._description = {
                "backend": "ollama",
                "tag": self.tag,
                "digest": entry["digest"],
                "quantisation": details.get("quantization_level"),
                "parameter_size": details.get("parameter_size"),
                "family": details.get("family"),
                "options": dict(self.options),
            }
        return self._description

    def chat(self, messages: Sequence[Message], schema: dict | None = None) -> str:
        body: dict[str, Any] = {"model": self.tag, "messages": list(messages), "stream": False,
                                "options": self.options}
        if schema is not None:
            body["format"] = schema
        data = self._post_json("/api/chat", body)
        try:
            return data["message"]["content"]
        except (KeyError, TypeError) as e:
            raise TransportError(f"no message in Ollama response: {str(data)[:200]}") from e

    def embed(self, text: str) -> list[float]:
        data = self._post_json("/api/embed", {"model": self.tag, "input": text, "options": self.options})
        try:
            vecs = data["embeddings"]
            if len(vecs) != 1 or not vecs[0]:
                raise ValueError(f"expected one embedding, got {len(vecs)}")
            return [float(x) for x in vecs[0]]
        except (KeyError, TypeError, ValueError) as e:
            raise TransportError(f"no embedding in Ollama response: {str(data)[:200]}") from e

    # -- http helpers: every failure to get a reply becomes TransportError
    def _get_json(self, path: str) -> dict:
        try:
            r = self._http.get(path)
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise TransportError(f"GET {path}: {e!r}") from e

    def _post_json(self, path: str, body: dict) -> dict:
        try:
            r = self._http.post(path, json=body)
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise TransportError(f"POST {path}: {e!r}") from e


Script = Sequence["str | BaseException"] | Callable[[Sequence[Message], "dict | None"], "str | BaseException"]


class FakeModel:
    """Scripted stand-in for tests.

    `script` is either a sequence consumed one item per call, or a function
    (messages, schema) -> item. An item that is an exception is raised
    (use TransportError to simulate a dead server); a string is the reply.
    `embedder`, if given, is text -> list[float] (or an exception) for embed().
    """

    def __init__(self, script: Script, *, tag: str = "fake:test", digest: str = "f" * 64,
                 quantisation: str = "none", options: dict | None = None,
                 embedder: Callable[[str], "list[float] | BaseException"] | None = None) -> None:
        self._script = script
        self._embedder = embedder
        self.embeds: list[str] = []
        self._i = 0
        self.calls: list[tuple[list[Message], dict | None]] = []
        self._description = {"backend": "fake", "tag": tag, "digest": digest, "quantisation": quantisation,
                             "options": dict(options or {"temperature": TEMPERATURE, "seed": SEED,
                                                         "num_ctx": DEFAULT_NUM_CTX})}

    def describe(self) -> dict[str, Any]:
        return dict(self._description)

    def chat(self, messages: Sequence[Message], schema: dict | None = None) -> str:
        self.calls.append((list(messages), schema))
        if callable(self._script):
            item = self._script(messages, schema)
        else:
            if self._i >= len(self._script):
                raise AssertionError(f"FakeModel script exhausted after {self._i} calls")
            item = self._script[self._i]
            self._i += 1
        if isinstance(item, BaseException):
            raise item
        return item

    def embed(self, text: str) -> list[float]:
        self.embeds.append(text)
        if self._embedder is None:
            raise AssertionError("FakeModel has no embedder")
        item = self._embedder(text)
        if isinstance(item, BaseException):
            raise item
        return [float(x) for x in item]
