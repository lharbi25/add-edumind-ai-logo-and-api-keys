---
name: agentic-llm-integration
description: Integrate Z.ai and Ollama Cloud LLMs with deterministic offline fallback for EduMind AI.
version: 1.0.0
---

# Skill: agentic-llm-integration

## Purpose

Implement the LLM-powered agentic layer:
- Unified `LLMClient` adapter over Z.ai and Ollama Cloud.
- Provider selection configurable via environment variables.
- Tool-calling and agent orchestration where appropriate.
- Prompt management context handling structured outputs and failure handling.
- Deterministic offline fallback so the demo never depends on external services.

## Conventions

- Provider keys and endpoints are read from environment variables or `.env`.
- Never hardcode secrets in source code.
- Wrap every LLM call with timeout retry and schema validation.
- Fallback returns a deterministic logged response when the provider fails.
- All agent outputs (plans summaries diagnostics) are validated by Pydantic before use.

## Supported providers

- **Z.ai**: OpenAI-compatible endpoint (`https://api.z.ai/api/paas/v4` or `https://api.z.ai/api/coding/paas/v4`).
- **Ollama Cloud**: OpenAI-compatible endpoint (`https://ollama.com/v1`).

## When to invoke

- Implementing the orchestrator or any agent.
- Adding a new prompt or LLM workflow.
- Switching providers or debugging model responses.

## Workflow

1. Read `.env` and `backend/.env` for provider configuration.
2. Check `backend/src/backend/` for the existing `LLMClient` or agent modules.
3. Implement prompts as versioned functions or files under `backend/src/backend/prompts/`.
4. Add tests that exercise both real provider (if available) and offline fallback.
5. Record latency/cost observations in `docs/AI_PROVIDERS.md`.

## Invocation

> "Add a deterministic fallback for the room-selection agent when Z.ai is unavailable."

## Tests

- `LLMClient.generate()` returns a valid response using the configured provider.
- Fallback triggers and returns a deterministic plan when the provider fails.
- No API key appears in logs or source files.

## Location

`.zcode/skills/agentic-llm-integration/SKILL.md`
