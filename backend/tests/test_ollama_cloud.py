"""Live connectivity tests for the Ollama Cloud provider.

These tests call the real hosted endpoint, so they are **opt-in**: the default
`uv run pytest` run stays deterministic and offline.

    cd backend
    EDUMIND_RUN_LIVE_PROVIDER_TESTS=1 uv run pytest tests/test_ollama_cloud.py -v

The API key is read from the environment and is never printed, asserted on
disk, or written to the audit log.
"""
import json
import os
from types import SimpleNamespace

import httpx
import pytest

from backend.config import settings
from backend.llm.client import LLMClient

pytestmark = pytest.mark.skipif(
    os.getenv("EDUMIND_RUN_LIVE_PROVIDER_TESTS") != "1",
    reason="Live provider tests are opt-in (EDUMIND_RUN_LIVE_PROVIDER_TESTS=1).",
)


@pytest.fixture(scope="module")
def api_key() -> str:
    key = settings.ollama_cloud_api_key
    if not key:
        pytest.skip("OLLAMA_CLOUD_API_KEY is not configured.")
    return key


@pytest.fixture(scope="module")
def base_url() -> str:
    return settings.ollama_cloud_base_url


def test_api_key_is_configured_without_being_exposed(api_key):
    """The key is present in the environment and never leaks into public config."""
    assert api_key

    # The public configuration objects that end up in traces and logs must not
    # carry the key.
    assert api_key not in repr(settings.llm_mode)
    assert api_key not in repr(settings.ollama_cloud_base_url)
    assert api_key not in repr(settings.ollama_cloud_model)
    assert api_key not in repr(settings.ollama_cloud_model)


def test_configured_model_is_available(api_key, base_url):
    """The configured model identifier exists in the account's model list."""
    with httpx.Client(timeout=30.0) as client:
        response = client.get(
            f"{base_url.rstrip('/')}/models",
            headers={"Authorization": f"Bearer {api_key}"},
        )
        response.raise_for_status()
        payload = response.json()

    models = [item.get("id") for item in payload.get("data", [])]
    assert models, "the account returned no model"
    assert settings.ollama_cloud_model in models


def test_chat_completion_returns_valid_json(api_key, base_url):
    """The provider answers with strict JSON, as the agent schemas require."""
    body = {
        "model": settings.ollama_cloud_model,
        "messages": [
            {
                "role": "user",
                "content": 'Réponds uniquement par un objet JSON strict : {"status": "ok"}.',
            }
        ],
        "temperature": 0,
        "max_tokens": 512,
    }
    with httpx.Client(timeout=60.0) as client:
        response = client.post(
            f"{base_url.rstrip('/')}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=body,
        )
        response.raise_for_status()
        payload = response.json()

    content = payload["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    assert isinstance(parsed, dict)
    assert api_key not in content

    usage = payload.get("usage") or {}
    assert usage.get("prompt_tokens") is not None
    assert usage.get("completion_tokens") is not None


def test_llm_client_uses_the_configured_model(api_key, base_url):
    """The shared LLMClient targets the Ollama Cloud endpoint and model."""
    client = LLMClient(mode="ollama")
    result = client.generate(
        prompt='Réponds uniquement par un objet JSON strict : {"status": "ok"}.',
        schema_hint="Connectivity check",
        use_cache=False,
    )
    assert result["provider"] == "ollama"
    assert result["model"] == settings.ollama_cloud_model
    assert result["prompt_tokens"] is not None
    # The provider answer must not echo the credential back.
    assert api_key not in json.dumps(result.get("raw_response", {}))
