"""Connectivity check for the Ollama Cloud provider.

The API key is read from the environment and is never printed, logged or
written to disk. The script reports:

  * whether the key is configured (without revealing it),
  * the models available to the account,
  * whether the configured model is available,
  * whether a chat completion works, with its latency and token usage.

Usage:

    cd backend
    uv run python scripts/check_ollama_cloud.py

Set ``LLM_MODE=ollama`` in ``backend/.env`` to switch the application to the
provider once the check succeeds.
"""
import json
import os
import sys
import time

import httpx

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from backend.config import settings  # noqa: E402


def _masked(value: str) -> str:
    """Describe a secret without disclosing it."""
    if not value:
        return "absent"
    return f"present ({len(value)} characters, last 4 hidden)"


def check_models(base_url: str, api_key: str) -> list:
    """Return the model identifiers available to the account."""
    with httpx.Client(timeout=30.0) as client:
        response = client.get(
            f"{base_url.rstrip('/')}/models",
            headers={"Authorization": f"Bearer {api_key}"},
        )
        response.raise_for_status()
        payload = response.json()
    return [item.get("id") for item in payload.get("data", []) if item.get("id")]


def check_completion(base_url: str, api_key: str, model: str) -> dict:
    """Send one small chat completion and return its metadata."""
    body = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": (
                    "Réponds uniquement par un objet JSON strict avec la clé "
                    '"status" valant "ok".'
                ),
            }
        ],
        "temperature": 0,
        "max_tokens": 512,
    }
    started = time.perf_counter()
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
    latency_ms = round((time.perf_counter() - started) * 1000, 2)

    message = payload.get("choices", [{}])[0].get("message", {}) or {}
    usage = payload.get("usage") or {}
    content = message.get("content") or ""
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        parsed = None

    return {
        "model": payload.get("model") or model,
        "latency_ms": latency_ms,
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "json_ok": isinstance(parsed, dict),
        "content_preview": content[:120],
    }


def main() -> int:
    api_key = settings.ollama_cloud_api_key
    base_url = settings.ollama_cloud_base_url
    model = settings.ollama_cloud_model

    print("EduMind AI — Ollama Cloud connectivity check")
    print("-" * 56)
    print(f"endpoint        : {base_url}")
    print(f"configured model: {model}")
    print(f"api key         : {_masked(api_key)}")
    print(f"LLM_MODE        : {settings.llm_mode}")

    if not api_key:
        print("\nRESULT: FAILED — OLLAMA_CLOUD_API_KEY is not set.")
        print("Set it in backend/.env (never commit that file).")
        return 1

    try:
        models = check_models(base_url, api_key)
    except Exception as exc:
        print(f"\nRESULT: FAILED — the models endpoint is unreachable: {exc}")
        return 1

    print(f"\nmodels available: {len(models)}")
    if model in models:
        print(f"  -> '{model}' is available")
    else:
        print(f"  -> WARNING: '{model}' is NOT in the account's model list")
        print("     pick one of:", ", ".join(models[:10]))

    try:
        result = check_completion(base_url, api_key, model)
    except Exception as exc:
        print(f"\nRESULT: FAILED — the chat completion failed: {exc}")
        return 1

    print("\nchat completion:")
    print(f"  model              : {result['model']}")
    print(f"  latency            : {result['latency_ms']} ms")
    print(f"  prompt tokens      : {result['prompt_tokens']}")
    print(f"  completion tokens  : {result['completion_tokens']}")
    print(f"  strict JSON answer : {result['json_ok']}")
    print(f"  content preview    : {result['content_preview']!r}")

    if api_key in result["content_preview"]:
        print("\nRESULT: FAILED — the provider echoed the API key.")
        return 1

    if not result["json_ok"]:
        print("\nRESULT: FAILED — the answer is not strict JSON.")
        return 1

    print("\nRESULT: OK — Ollama Cloud is reachable and returns valid JSON.")
    print("Switch the application to it with LLM_MODE=ollama in backend/.env.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
