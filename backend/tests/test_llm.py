"""Acceptance tests for the LLM client and offline fallback (Block 0)."""
from backend.llm.client import LLMClient


def test_offline_fallback_returns_orchestrator_plan():
    client = LLMClient(mode="offline")
    response = client.generate("Plan an exam for 120 students", schema_hint="plan")

    assert response["provider"] == "offline"
    assert "steps" in response
    assert len(response["steps"]) >= 3
    assert response["requires_human_approval"] is True
    assert response["fallback"] is True


def test_offline_fallback_returns_course_summary():
    client = LLMClient(mode="offline")
    response = client.generate("Summarize the database course", schema_hint="summary")

    assert response["provider"] == "offline"
    assert "key_concepts" in response
    assert "flashcards" in response
    assert response["fallback"] is True


def test_offline_fallback_is_deterministic_with_cache():
    client = LLMClient(mode="offline")
    prompt = "Generate a mock exam with 5 questions"

    first = client.generate(prompt, schema_hint="mock")
    second = client.generate(prompt, schema_hint="mock")

    assert first["questions"] == second["questions"]
    assert second.get("cached") is True


def test_unknown_mode_falls_back_to_offline():
    client = LLMClient(mode="unknown-provider")
    response = client.generate("Any prompt")

    assert response["provider"] == "unknown-provider"
    assert "mode_warning" in response
    assert response["fallback"] is True
