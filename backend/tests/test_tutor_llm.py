"""Tutor ↔ LLM integration: real model text is used, failures fall back safely."""
import uuid

import pytest
from fastapi.testclient import TestClient

from backend.db import SessionLocal
from backend.llm.client import llm_client
from backend.llm.config import llm_config
from backend.main import app
from backend.models import Course
from backend.models_knowledge import TutorConversation, TutorMessage

client = TestClient(app)


def _login(email: str, password: str) -> dict:
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def student_headers():
    return _login("student@edumind.demo", "demo-student-48")


@pytest.fixture
def db201_id() -> uuid.UUID:
    db = SessionLocal()
    try:
        return db.query(Course).filter(Course.code == "DB201").first().id
    finally:
        db.close()


@pytest.fixture(autouse=True)
def cleanup():
    yield
    db = SessionLocal()
    try:
        db.query(TutorMessage).delete(synchronize_session=False)
        db.query(TutorConversation).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


@pytest.fixture
def live_mode(monkeypatch):
    monkeypatch.setattr(llm_config, "mode", "local")
    yield
    # monkeypatch restores the attribute automatically


class TestTutorUsesLiveModel:
    def test_model_reply_is_used_and_marked(self, monkeypatch, live_mode, student_headers, db201_id):
        async def fake_generate_async(**kwargs):
            assert kwargs["system_prompt"], "tutor system prompt must be supplied"
            return {
                "content": "Bonne intuition ! Peux-tu préciser ce qui se passe si la clé est absente ?",
                "model": "qwen3.5:4b",
                "provider": "local",
                "latency_ms": 1.0,
            }

        monkeypatch.setattr(llm_client, "generate_async", fake_generate_async)

        conv = client.post(
            "/api/v1/tutor/conversations",
            json={"course_id": str(db201_id)},
            headers=student_headers,
        ).json()
        assert "Stratégie pédagogique" not in conv["messages"][0]["content"]

        turn = client.post(
            f"/api/v1/tutor/conversations/{conv['id']}/messages",
            json={"text": "La clé étrangère référence la clé primaire"},
            headers=student_headers,
        ).json()

        assert "Bonne intuition" in turn["reply"], "model output must reach the student"
        assert "Stratégie pédagogique" not in turn["reply"], "internal directive must not leak to the student"
        assert turn["fallback"] is False
        assert turn["provider"] == "local"
        assert turn["model"] == "qwen3.5:4b"

    def test_provider_error_falls_back_without_fake_success(
        self, monkeypatch, live_mode, student_headers, db201_id
    ):
        async def failing_generate_async(**kwargs):
            return {
                "response": "This is a deterministic offline fallback response.",
                "provider_error": "connection refused",
                "fallback": True,
            }

        monkeypatch.setattr(llm_client, "generate_async", failing_generate_async)

        conv = client.post(
            "/api/v1/tutor/conversations",
            json={"course_id": str(db201_id)},
            headers=student_headers,
        ).json()
        turn = client.post(
            f"/api/v1/tutor/conversations/{conv['id']}/messages",
            json={"text": "Je ne comprends pas la notion de clé étrangère"},
            headers=student_headers,
        ).json()

        assert turn["fallback"] is True
        assert "Stratégie pédagogique" in turn["reply"]
        # never surface the provider error or a generic fake answer as the tutor
        assert "connection refused" not in turn["reply"]
        assert "deterministic offline fallback response" not in turn["reply"]
