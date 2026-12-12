"""Bridge between the agentic layer and the model adapter.

Responsibilities:
  * call the configured provider through the existing `LLMClient`;
  * constrain the answer to a JSON payload described by a Pydantic model;
  * measure latency and estimate cost for every call.

Two failure modes are explicit:
  * `LLMUnavailableError` — the provider could not be reached. The caller
    falls back to the deterministic substitute and says so in the trace.
  * `LLMOutputInvalidError` — the answer does not match the schema. The
    caller rejects the step and produces no side effect (AC-I3).

The audit row of a model call (`LLM_CALL`) is written by the orchestrator
after the step, so that it survives the rollback of a failed step.
"""
import json
import re
import time
from typing import Any, Dict, Optional, Type

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.config import settings
from backend.llm.client import llm_client
from backend.llm.config import llm_config
from backend.models import User


class LLMUnavailableError(Exception):
    code = "LLM_UNAVAILABLE"

    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class LLMOutputInvalidError(Exception):
    code = "LLM_OUTPUT_INVALID"

    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


def estimate_cost_usd(
    provider: str,
    prompt: str,
    content: str,
    prompt_tokens: Optional[int] = None,
    completion_tokens: Optional[int] = None,
) -> float:
    """Estimate the cost of a call.

    The provider's own token counters are used when available; otherwise a
    4-characters-per-token heuristic is applied.
    """
    if prompt_tokens is not None and completion_tokens is not None:
        tokens = int(prompt_tokens) + int(completion_tokens)
    else:
        tokens = (len(prompt) + len(content or "")) // 4
    if provider == "zai":
        rate = settings.zai_price_per_mtok_usd
    elif provider == "ollama":
        rate = settings.ollama_price_per_mtok_usd
    else:
        rate = 0.0
    return round(tokens / 1_000_000 * rate, 6)


def log_llm_call(
    *,
    db: Optional[Session],
    actor: Optional[User],
    purpose: str,
    provider: str,
    latency_ms: float,
    cost_usd: float,
    cached: bool,
    status: str,
    detail: Optional[dict] = None,
) -> None:
    """Record a model call in the audit journal (AC-I4)."""
    if db is None:
        return
    log_audit(
        db,
        actor,
        "LLM_CALL",
        "llm_call",
        None,
        {
            "purpose": purpose,
            "provider": provider,
            "mode": provider,
            "latency_ms": latency_ms,
            "estimated_cost_usd": cost_usd,
            "cached": cached,
            "status": status,
            **(detail or {}),
        },
    )


def _extract_json(content: str) -> Any:
    """Extract a JSON object from a model answer, tolerating code fences."""
    if content is None:
        raise LLMOutputInvalidError("Empty model answer")
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError as exc:
                raise LLMOutputInvalidError(
                    "Model answer is not valid JSON",
                    {"reason": str(exc)},
                ) from exc
        raise LLMOutputInvalidError(
            "Model answer is not valid JSON",
            {"answer_snippet": text[:200]},
        )


def call_model(
    *,
    purpose: str,
    prompt: str,
    output_model: Type[BaseModel],
    schema_hint: str,
    db: Optional[Session] = None,
    actor: Optional[User] = None,
    offline_result: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Call the model and validate the answer against `output_model`.

    In offline mode the deterministic substitute `offline_result` is used and
    validated exactly like a model answer, so the same guardrails apply.

    Raises `LLMUnavailableError` when the provider cannot be reached and
    `LLMOutputInvalidError` when the answer does not match the schema. Both
    exceptions carry the call metrics in `details`.
    """
    start = time.perf_counter()
    provider = llm_config.mode

    if provider == "offline":
        if offline_result is None:
            raise LLMOutputInvalidError(
                "No deterministic substitute provided for offline mode",
                {"purpose": purpose, "provider": provider, "latency_ms": 0.0},
            )
        try:
            validated = output_model.model_validate(offline_result)
        except ValidationError as exc:
            raise LLMOutputInvalidError(
                "Deterministic substitute does not match the expected schema",
                {
                    "purpose": purpose,
                    "provider": provider,
                    "latency_ms": round((time.perf_counter() - start) * 1000, 2),
                    "errors": exc.errors()[:5],
                },
            ) from exc

        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        return {
            "data": validated.model_dump(mode="json"),
            "provider": provider,
            "latency_ms": duration_ms,
            "estimated_cost_usd": 0.0,
            "cached": False,
            "fallback": True,
        }

    provider_error: Optional[str] = None
    # The schema is part of the prompt: the model must use the exact field
    # names of the contract, otherwise its answer cannot be validated.
    effective_prompt = (
        f"{prompt}\n\n"
        "Schéma JSON attendu — utilise exactement ces noms de champs, "
        "et n'ajoute aucun champ :\n"
        f"{schema_hint}"
    )
    try:
        result = llm_client.generate(
            prompt=effective_prompt, schema_hint=schema_hint
        )
    except Exception as exc:  # pragma: no cover - defensive, client already catches
        provider_error = str(exc)
        result = {"provider_error": provider_error}

    if result.get("provider_error"):
        provider_error = result["provider_error"]

    content = result.get("content") or ""
    cached = bool(result.get("cached"))
    prompt_tokens = result.get("prompt_tokens")
    completion_tokens = result.get("completion_tokens")
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    cost_usd = estimate_cost_usd(
        provider, effective_prompt, content, prompt_tokens, completion_tokens
    )

    if provider_error:
        raise LLMUnavailableError(
            "Model provider is unavailable",
            {
                "provider": provider,
                "error": provider_error,
                "latency_ms": duration_ms,
                "estimated_cost_usd": cost_usd,
                "cached": cached,
            },
        )

    try:
        data = _extract_json(content)
    except LLMOutputInvalidError as exc:
        exc.details.update(
            {
                "purpose": purpose,
                "provider": provider,
                "latency_ms": duration_ms,
                "estimated_cost_usd": cost_usd,
                "cached": cached,
            }
        )
        raise

    try:
        validated = output_model.model_validate(data)
    except ValidationError as exc:
        raise LLMOutputInvalidError(
            "Model answer does not match the expected schema",
            {
                "purpose": purpose,
                "provider": provider,
                "latency_ms": duration_ms,
                "estimated_cost_usd": cost_usd,
                "cached": cached,
                "errors": exc.errors()[:5],
            },
        ) from exc

    return {
        "data": validated.model_dump(mode="json"),
        "provider": provider,
        "model": result.get("model") or llm_config.model_for(provider),
        "latency_ms": duration_ms,
        "estimated_cost_usd": cost_usd,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "cached": cached,
    }
