"""Acceptance tests for the Personal AI Tutor (M2).

Proves the reused code actually executes: OpenTutor Socratic FSM (MIT port),
OpenTutor FSRS (MIT port), DeepTutor compute_mastery (Apache-2.0 port),
conversations with grounded citations, personalized exercises, and the
teacher-managed assistants (LAMB pattern).
"""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import SessionLocal
from backend.main import app
from backend.models import Course
from backend.models_knowledge import (
    TeacherAssistant,
    TutorConversation,
    TutorMessage,
)
from backend.tutoring.fsrs import FSRSCard, estimate_session_urgency, review_card
from backend.tutoring.mastery import compute_mastery
from backend.tutoring.socratic_engine import (
    SocraticEngine,
    SocraticState,
    classify_response_quality,
)

client = TestClient(app)


def _db() -> Session:
    return SessionLocal()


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
def teacher_headers():
    return _login("teacher@edumind.demo", "demo-teacher-48")


@pytest.fixture
def db201_id() -> uuid.UUID:
    db = _db()
    try:
        return db.query(Course).filter(Course.code == "DB201").first().id
    finally:
        db.close()


@pytest.fixture(autouse=True)
def cleanup():
    yield
    db = _db()
    try:
        db.query(TutorMessage).delete(synchronize_session=False)
        db.query(TutorConversation).delete(synchronize_session=False)
        db.query(TeacherAssistant).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Ported algorithm unit tests
# ---------------------------------------------------------------------------
class TestSocraticFsmPort:
    def test_initial_state_follows_mastery(self):
        assert SocraticEngine(mastery=0.2).state == SocraticState.SCAFFOLD
        assert SocraticEngine(mastery=0.8).state == SocraticState.PROBE
        assert SocraticEngine(mastery=0.5, error_type="conceptual").state == SocraticState.CONFRONT

    def test_transitions_match_opentutor_table(self):
        engine = SocraticEngine(mastery=0.6)
        engine.state = SocraticState.PROBE
        assert engine.transition("wrong") == SocraticState.CONFRONT
        assert engine.transition("correct") == SocraticState.CONFIRM
        assert engine.transition("correct") == SocraticState.PROBE

    def test_scaffold_escape_hatch_after_four_turns(self):
        engine = SocraticEngine(mastery=0.2)  # starts in SCAFFOLD
        engine.state = SocraticState.SCAFFOLD
        for _ in range(4):
            engine.transition("wrong")
        directive = engine.get_prompt_directive()
        assert "explication claire et directe" in directive

    def test_state_serialization_roundtrip(self):
        engine = SocraticEngine(mastery=0.4, state=SocraticState.CLARIFY, turns_in_state=2)
        restored = SocraticEngine.from_dict(engine.to_dict())
        assert restored.state == SocraticState.CLARIFY
        assert restored.turns_in_state == 2

    def test_quality_classifier_labels(self):
        assert classify_response_quality("?", "je ne comprends pas") == "confused"
        assert classify_response_quality("t", "ok") == "no_response"  # too short to be an answer
        assert classify_response_quality("t", "c'est vrai donc parce que la table référence oui") == "correct"


class TestFsrsPort:
    def test_first_review_sets_initial_stability(self):
        card = FSRSCard()
        card, log = review_card(card, 3)
        assert card.state == "review"
        assert card.stability > 0
        assert log.scheduled_days >= 1
        assert card.reps == 1

    def test_lapse_marks_relearning(self):
        card = FSRSCard()
        card, _ = review_card(card, 4)  # learn it
        card, _ = review_card(card, 1)  # forget it
        assert card.state == "relearning"
        assert card.lapses == 1
        assert card.due is not None

    def test_invalid_rating_rejected(self):
        with pytest.raises(ValueError):
            review_card(FSRSCard(), 5)

    def test_urgency_from_forgetting_cost(self):
        # stale cards reviewed 10 days ago with weak stability → high forgetting cost
        from datetime import datetime, timedelta, timezone

        now = datetime.now(timezone.utc)
        cards = []
        for _ in range(6):
            card = FSRSCard(difficulty=9, stability=0.4, reps=2, state="review")
            card.last_review = now - timedelta(days=10)
            card.due = now - timedelta(days=9)
            cards.append(card)
        urgency = estimate_session_urgency(cards)
        assert urgency["urgency"] in ("critical", "high")
        assert urgency["due_count"] == 6
        assert urgency["recommendation"]

        # fresh cards (just reviewed) carry no forgetting cost
        fresh = [review_card(FSRSCard(), 1)[0] for _ in range(3)]
        calm = estimate_session_urgency(fresh)
        assert calm["forgetting_cost"] == 0.0


class TestMasteryPort:
    def test_compute_mastery_deepTutor_semantics(self):
        # single lucky answer cannot master
        assert compute_mastery([1.0]) <= 0.5
        assert compute_mastery([1.0, 1.0]) <= 0.8
        # consistent history approaches 1
        assert compute_mastery([1.0] * 5) > 0.8
        # recency weighting: recovery after mistakes is rewarded
        assert compute_mastery([0, 0, 1, 1, 1]) > compute_mastery([1, 1, 0, 0, 0])
        assert compute_mastery([]) == 0.0


# ---------------------------------------------------------------------------
# API tests
# ---------------------------------------------------------------------------
def _build_tutor_pdf() -> bytes:
    """Small PDF with database content (local to this suite)."""
    from reportlab.pdfgen import canvas
    import io

    buffer = io.BytesIO()
    c = canvas.Canvas(buffer)
    page1 = [
        "Cles et integrales relationnelles",
        "",
        "Une cle etrangere reference la cle primaire d une autre table.",
        "L integrite referentielle interdit les orphelins.",
    ]
    y = 800
    for line in page1:
        c.drawString(72, y, line)
        y -= 20
    c.showPage()
    c.save()
    return buffer.getvalue()


def _ingest_db201(teacher_headers, db201_id) -> None:
    """Index a document so the tutor has grounded sources (order-independent)."""
    response = client.post(
        f"/api/v1/knowledge/courses/{db201_id}/documents",
        headers=teacher_headers,
        files={"file": ("tutor-ground.pdf", _build_tutor_pdf(), "application/pdf")},
    )
    assert response.status_code == 201


class TestConversationsApi:
    def test_start_conversation_grounded_with_citations(self, student_headers, teacher_headers, db201_id):
        _ingest_db201(teacher_headers, db201_id)
        response = client.post(
            "/api/v1/tutor/conversations",
            json={"course_id": str(db201_id)},
            headers=student_headers,
        )
        assert response.status_code == 201
        body = response.json()
        assert body["socratic_state"] in ("probe", "clarify", "confront", "scaffold", "confirm")
        assert body["messages"], "opening turn present"
        opening = body["messages"][0]
        assert opening["role"] == "tutor"
        assert "Stratégie pédagogique" in opening["content"]
        # grounded in the knowledge base (document uploaded by the M1 suite)
        assert opening["citations"], "citations attached when sources exist"

    def test_send_message_advances_fsm(self, student_headers, db201_id):
        conv = client.post(
            "/api/v1/tutor/conversations",
            json={"course_id": str(db201_id)},
            headers=student_headers,
        ).json()

        response = client.post(
            f"/api/v1/tutor/conversations/{conv['id']}/messages",
            json={"text": "La clé étrangère référence la clé primaire d'une autre table donc c'est bon"},
            headers=student_headers,
        )
        assert response.status_code == 200
        body = response.json()
        assert body["quality"] in ("correct", "partial", "wrong", "confused", "no_response")
        assert body["socratic_state"] in ("probe", "clarify", "confront", "scaffold", "confirm")
        assert "Stratégie pédagogique" in body["reply"]
        assert body["citations"] is not None

    def test_conversations_are_own_only(self, student_headers, db201_id):
        conv = client.post(
            "/api/v1/tutor/conversations",
            json={"course_id": str(db201_id)},
            headers=student_headers,
        ).json()
        # another student cannot read it (generated student, shared seed password)
        other = _login("s001@edumind.demo", "edumind-demo")
        response = client.get(
            f"/api/v1/tutor/conversations/{conv['id']}", headers=other
        )
        assert response.status_code == 403

    def test_empty_message_rejected(self, student_headers, db201_id):
        conv = client.post(
            "/api/v1/tutor/conversations",
            json={"course_id": str(db201_id)},
            headers=student_headers,
        ).json()
        response = client.post(
            f"/api/v1/tutor/conversations/{conv['id']}/messages",
            json={"text": ""},
            headers=student_headers,
        )
        assert response.status_code in (400, 422)  # schema guard or service guard


class TestExerciseAndReviewApi:
    def test_exercise_targeting_weak_concept(self, student_headers, db201_id):
        response = client.post(
            f"/api/v1/tutor/courses/{db201_id}/exercise",
            json={},
            headers=student_headers,
        )
        assert response.status_code == 200
        body = response.json()
        assert body["target_concept"]
        assert body["student_mastery"] is not None
        assert body["grounded"] in (True, False)

    def test_review_plan_returns_fsrs_schedule(self, student_headers, db201_id):
        response = client.get(
            f"/api/v1/tutor/courses/{db201_id}/review-plan",
            headers=student_headers,
        )
        assert response.status_code == 200
        body = response.json()
        assert body["urgency"]["urgency"] in ("none", "low", "normal", "high", "critical")
        assert body["urgency"]["recommendation"]
        for concept in body["concepts"]:
            assert concept["fsrs_rating"] in (1, 2, 3, 4)
            assert concept["due"]
            assert concept["stability_days"] >= 0


class TestAssistantsApi:
    def test_teacher_creates_and_students_list(self, teacher_headers, student_headers, db201_id):
        response = client.post(
            "/api/v1/tutor/assistants",
            json={
                "course_id": str(db201_id),
                "name": "Tuteur SQL de test",
                "difficulty_level": "advanced",
                "teaching_instructions": "Toujours donner un exemple.",
                "allowed_capabilities": ["explain", "quiz", "socratic"],
            },
            headers=teacher_headers,
        )
        assert response.status_code == 201
        assistant = response.json()
        assert assistant["difficulty_level"] == "advanced"
        assert assistant["allowed_capabilities"] == ["explain", "quiz", "socratic"]

        listing = client.get(
            f"/api/v1/tutor/assistants?course_id={db201_id}", headers=student_headers
        ).json()
        names = [a["name"] for a in listing["items"]]
        assert "Tuteur SQL de test" in names

    def test_duplicate_name_rejected(self, teacher_headers, db201_id):
        payload = {
            "course_id": str(db201_id),
            "name": "Tuteur unique",
            "difficulty_level": "beginner",
        }
        first = client.post(
            "/api/v1/tutor/assistants", json=payload, headers=teacher_headers
        )
        assert first.status_code == 201
        second = client.post(
            "/api/v1/tutor/assistants", json=payload, headers=teacher_headers
        )
        assert second.status_code == 400
        assert second.json()["error"]["code"] == "ASSISTANT_EXISTS"

    def test_invalid_capability_rejected(self, teacher_headers, db201_id):
        response = client.post(
            "/api/v1/tutor/assistants",
            json={
                "course_id": str(db201_id),
                "name": "Bad assistant",
                "allowed_capabilities": ["explain", "cheat"],
            },
            headers=teacher_headers,
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "INVALID_CAPABILITY"

    def test_student_cannot_create(self, student_headers, db201_id):
        response = client.post(
            "/api/v1/tutor/assistants",
            json={"course_id": str(db201_id), "name": "Nope"},
            headers=student_headers,
        )
        assert response.status_code == 403

    def test_conversation_with_assistant(self, student_headers, teacher_headers, db201_id):
        assistant = client.post(
            "/api/v1/tutor/assistants",
            json={
                "course_id": str(db201_id),
                "name": "Tuteur DB pour conv",
                "difficulty_level": "intermediate",
            },
            headers=teacher_headers,
        ).json()
        conversation = client.post(
            "/api/v1/tutor/conversations",
            json={"course_id": str(db201_id), "assistant_id": assistant["id"]},
            headers=student_headers,
        )
        assert conversation.status_code == 201
        assert conversation.json()["assistant_id"] == assistant["id"]

    def test_assistant_wrong_course_rejected(self, student_headers, teacher_headers, db201_id):
        assistant = client.post(
            "/api/v1/tutor/assistants",
            json={
                "course_id": str(db201_id),
                "name": "Tuteur DB seule",
            },
            headers=teacher_headers,
        ).json()
        web = _db()
        try:
            web_id = web.query(Course).filter(Course.code == "WEB101").first().id
        finally:
            web.close()
        response = client.post(
            "/api/v1/tutor/conversations",
            json={"course_id": str(web_id), "assistant_id": assistant["id"]},
            headers=student_headers,
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "ASSISTANT_COURSE_MISMATCH"
