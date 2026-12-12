"""Tests for the local Ollama provider (native `/api/chat`, no network)."""
import asyncio
from types import SimpleNamespace

import httpx

from backend.llm.client import LLMClient
from backend.llm.config import LLMConfig

LOCAL_CONFIG = SimpleNamespace(
    mode="local",
    local_base_url="http://localhost:11434",
    local_model="qwen3.5:4b",
    local_timeout_seconds=10.0,
    local_temperature=0.3,
    local_context_window=4096,
)


def _stub_config(monkeypatch):
    monkeypatch.setattr("backend.llm.client.llm_config", LOCAL_CONFIG)


def _answer() -> dict:
    return {
        "model": "qwen3.5:4b",
        "message": {"role": "assistant", "content": '{"status": "ok"}'},
        "prompt_eval_count": 12,
        "eval_count": 7,
    }


class _Response:
    def __init__(self, data, status_code=200, text="", url=""):
        self._data = data
        self.status_code = status_code
        self.text = text
        self._url = url

    def raise_for_status(self):
        if self.status_code >= 400:
            request = httpx.Request("POST", self._url or "http://localhost")
            response = httpx.Response(
                self.status_code, text=self.text, request=request
            )
            raise httpx.HTTPStatusError(
                "provider error", request=request, response=response
            )

    def json(self):
        return self._data


class _SyncClient:
    instances = []

    def __init__(self, timeout=None):
        self.timeout = timeout
        self.calls = []
        self.response = _Response(_answer(), url="http://localhost:11434/api/chat")
        _SyncClient.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, url, json):
        self.calls.append({"url": url, "json": json})
        self.response._url = url
        return self.response


class _AsyncClient:
    instances = []

    def __init__(self, timeout=None):
        self.timeout = timeout
        self.calls = []
        self.response = _Response(_answer(), url="http://localhost:11434/api/chat")
        _AsyncClient.instances.append(self)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, json):
        self.calls.append({"url": url, "json": json})
        self.response._url = url
        return self.response


def _use_client(monkeypatch, cls, attribute="Client"):
    cls.instances.clear()
    monkeypatch.setattr(f"backend.llm.client.httpx.{attribute}", cls)
    return cls


def test_local_provider_calls_native_chat_endpoint(monkeypatch):
    _stub_config(monkeypatch)
    sync_client = _use_client(monkeypatch, _SyncClient)

    client = LLMClient(mode="local")
    result = client.generate(
        prompt="Réponds en JSON: quel est le statut ?",
        schema_hint='{"status": "string"}',
        use_cache=False,
    )

    assert result["provider"] == "local"
    assert result["model"] == "qwen3.5:4b"
    assert result["content"] == '{"status": "ok"}'
    assert result["prompt_tokens"] == 12
    assert result["completion_tokens"] == 7

    call = sync_client.instances[0].calls[0]
    assert call["url"] == "http://localhost:11434/api/chat"
    payload = call["json"]
    assert payload["model"] == "qwen3.5:4b"
    assert payload["stream"] is False
    assert payload["format"] == "json"
    assert payload["options"]["temperature"] == 0.3
    assert payload["options"]["num_ctx"] == 4096
    assert payload["options"]["num_predict"] == 4096
    assert payload["messages"][0]["role"] == "system"
    assert "EduMind AI" in payload["messages"][0]["content"]
    assert payload["messages"][1] == {
        "role": "user",
        "content": "Réponds en JSON: quel est le statut ?",
    }


def test_local_provider_accepts_custom_system_prompt(monkeypatch):
    _stub_config(monkeypatch)
    sync_client = _use_client(monkeypatch, _SyncClient)

    LLMClient(mode="local").generate(
        "Bonjour",
        use_cache=False,
        system_prompt="Tuteur de SQL.",
    )

    payload = sync_client.instances[0].calls[0]["json"]
    assert payload["messages"][0] == {"role": "system", "content": "Tuteur de SQL."}
    assert "format" not in payload


def test_local_provider_forwards_conversation_history(monkeypatch):
    _stub_config(monkeypatch)
    sync_client = _use_client(monkeypatch, _SyncClient)

    LLMClient(mode="local").generate(
        "Donne un exemple.",
        use_cache=False,
        history=[
            {"role": "user", "content": "Qu'est-ce qu'une clé étrangère ?"},
            {"role": "assistant", "content": "Une contrainte d'intégrité."},
            {"role": "invalid", "content": "ignored"},
        ],
    )

    messages = sync_client.instances[0].calls[0]["json"]["messages"]
    assert messages[0]["role"] == "system"
    assert messages[1] == {
        "role": "user",
        "content": "Qu'est-ce qu'une clé étrangère ?",
    }
    assert messages[2] == {"role": "assistant", "content": "Une contrainte d'intégrité."}
    assert messages[3] == {"role": "user", "content": "Donne un exemple."}
    assert len(messages) == 4


def test_local_provider_async_uses_async_client(monkeypatch):
    _stub_config(monkeypatch)
    async_client = _use_client(monkeypatch, _AsyncClient, "AsyncClient")
    monkeypatch.setattr("backend.llm.client.httpx.AsyncClient", _AsyncClient)

    result = asyncio.run(
        LLMClient(mode="local").generate_async(
            'Réponds uniquement en JSON: {"status": "ok"}',
            schema_hint='{"status": "string"}',
            use_cache=False,
        )
    )

    assert result["provider"] == "local"
    assert result["content"] == '{"status": "ok"}'
    assert result["latency_ms"] >= 0
    assert async_client.instances[0].calls[0]["url"].endswith("/api/chat")


def test_local_provider_error_falls_back_and_reports_it(monkeypatch):
    _stub_config(monkeypatch)

    class FailingClient(_SyncClient):
        def post(self, url, json):
            raise httpx.ConnectError("connection refused")

    _use_client(monkeypatch, FailingClient)

    result = LLMClient(mode="local").generate(
        "Plan an exam for 120 students", schema_hint="plan", use_cache=False
    )

    assert result["provider"] == "local"
    assert result["fallback"] is True
    assert "connection refused" in result["provider_error"]
    assert "steps" in result


def test_local_provider_http_error_includes_status_and_body(monkeypatch):
    _stub_config(monkeypatch)

    class MissingModelClient(_SyncClient):
        def __init__(self, timeout=None):
            super().__init__(timeout)
            self.response = _Response(
                {"error": "model not found"}, status_code=404, text="model not found"
            )

    _use_client(monkeypatch, MissingModelClient)

    result = LLMClient(mode="local").generate(
        "Dis bonjour", use_cache=False
    )

    assert result["provider"] == "local"
    assert "HTTP 404" in result["provider_error"]
    assert "model not found" in result["provider_error"]


def test_local_model_is_part_of_resolved_configuration():
    config = LLMConfig()
    assert config.model_for("local") == config.local_model
    assert config.is_local() is (config.mode == "local")
