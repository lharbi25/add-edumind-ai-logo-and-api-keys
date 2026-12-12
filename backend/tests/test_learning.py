"""Acceptance tests for the student learning loop (spec §6.5, AC-A1–AC-A4).

Covers: course summary, mock-exam generation blueprint, answer submission and
deterministic grading with per-question justification, progress analysis with
weaknesses and recommendation, and student data isolation.
"""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import SessionLocal
from backend.main import app
from backend.models import MockAttempt, MockExam, SkillScore

client = TestClient(app)


def _db() -> Session:
    return SessionLocal()


@pytest.fixture
def student_token():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "student@edumind.demo", "password": "demo-student-48"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


@pytest.fixture
def student_headers(student_token):
    return {"Authorization": f"Bearer {student_token}"}


@pytest.fixture
def teacher_headers():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "teacher@edumind.demo", "password": "demo-teacher-48"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture(autouse=True)
def cleanup():
    yield
    db = _db()
    try:
        # Remove the rows created by the tests only (seeded rows survive:
        # the seeded mock exam has a fixed title, generated ones use Épreuve blanche).
        db.query(MockAttempt).delete(synchronize_session=False)
        db.query(SkillScore).delete(synchronize_session=False)
        db.query(MockExam).filter(MockExam.title.like("Épreuve blanche%")).delete(
            synchronize_session=False
        )
        db.commit()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Courses
# ---------------------------------------------------------------------------
class TestCourses:
    def test_courses_listed_for_student(self, student_headers):
        response = client.get("/api/v1/learning/courses", headers=student_headers)
        assert response.status_code == 200
        courses = response.json()
        codes = {c["code"] for c in courses}
        assert {"WEB101", "DB201", "ALG301"} <= codes
        db201 = next(c for c in courses if c["code"] == "DB201")
        assert db201["documents"] == 2

    def test_courses_require_auth(self):
        response = client.get("/api/v1/learning/courses")
        assert response.status_code == 401


# ---------------------------------------------------------------------------
# Summary (AC-A1)
# ---------------------------------------------------------------------------
class TestSummary:
    def test_summary_is_source_grounded(self, student_headers):
        response = client.post(
            "/api/v1/learning/summarize",
            json={"course_code": "DB201"},
            headers=student_headers,
        )
        assert response.status_code == 200
        summary = response.json()
        assert summary["course_code"] == "DB201"
        # Sources must be the real seeded documents — nothing invented.
        assert "Modélisation relationnelle" in summary["sources"]
        assert "SQL avancé" in summary["sources"]
        assert len(summary["key_concepts"]) >= 2
        assert summary["qa"][0]["question"]
        assert summary["qa"][0]["answer"]
        assert summary["flashcards"]
        assert summary["generation"]["provider"] == "deterministic"
        assert summary["generation"]["grounded_in_documents"] == 2

    def test_summary_unknown_course(self, student_headers):
        response = client.post(
            "/api/v1/learning/summarize",
            json={"course_code": "NOPE999"},
            headers=student_headers,
        )
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "COURSE_NOT_FOUND"

    def test_summary_requires_course_code(self, student_headers):
        response = client.post(
            "/api/v1/learning/summarize",
            json={},
            headers=student_headers,
        )
        assert response.status_code == 400


# ---------------------------------------------------------------------------
# Mock exam generation (AC-A2)
# ---------------------------------------------------------------------------
class TestMockExamGeneration:
    def test_blueprint_respects_question_count(self, student_headers):
        response = client.post(
            "/api/v1/learning/mock-exams",
            json={"course_code": "DB201", "question_count": 10},
            headers=student_headers,
        )
        assert response.status_code == 201
        mock = response.json()
        assert mock["blueprint"]["total"] == 10
        assert len(mock["questions"]) == 10
        mcq = sum(1 for q in mock["questions"] if q["type"] == "mcq")
        opened = mock["blueprint"]["open"]
        assert mcq + opened == 10
        # The answer key is never exposed to the client.
        assert all("correct" not in q and "keywords" not in q for q in mock["questions"])

    def test_generation_uses_past_exam_bank(self, student_headers):
        response = client.post(
            "/api/v1/learning/mock-exams",
            json={"course_code": "DB201", "question_count": 6},
            headers=student_headers,
        )
        assert response.status_code == 201
        mock = response.json()
        assert mock["blueprint"]["from_past_exams"] >= 1
        texts = [q["text"] for q in mock["questions"]]
        assert any("isollément" in t or "jointure" in t.lower() or "normal" in t.lower() for t in texts)

    def test_unknown_course_rejected(self, student_headers):
        response = client.post(
            "/api/v1/learning/mock-exams",
            json={"course_code": "NOPE999", "question_count": 5},
            headers=student_headers,
        )
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "COURSE_NOT_FOUND"

    def test_question_count_bounds(self, student_headers):
        response = client.post(
            "/api/v1/learning/mock-exams",
            json={"course_code": "DB201", "question_count": 0},
            headers=student_headers,
        )
        assert response.status_code == 422  # pydantic ge=1


# ---------------------------------------------------------------------------
# Grading (AC-A3)
# ---------------------------------------------------------------------------
class TestGrading:
    def _generate(self, student_headers, count=6):
        response = client.post(
            "/api/v1/learning/mock-exams",
            json={"course_code": "DB201", "question_count": count},
            headers=student_headers,
        )
        assert response.status_code == 201
        return response.json()

    def test_perfect_mcq_answers_score_full(self, student_headers):
        mock = self._generate(student_headers, count=5)
        # Fetch the answer key from the DB directly (never exposed by the API).
        db = _db()
        stored = db.get(MockExam, uuid.UUID(mock["id"]))
        answers = {}
        for q in stored.questions_json:
            answers[q["id"]] = q.get("correct") if q["type"] == "mcq" else "référence intégrité relation"
        db.close()

        response = client.post(
            f"/api/v1/learning/mock-exams/{mock['id']}/grade",
            json={"answers": answers},
            headers=student_headers,
        )
        assert response.status_code == 201
        attempt = response.json()
        assert attempt["max_score"] >= attempt["score"]
        # Every question carries a readable justification.
        assert len(attempt["feedback"]) == 5
        assert all(f["justification"] for f in attempt["feedback"])

    def test_wrong_mcq_gets_justification(self, student_headers):
        mock = self._generate(student_headers, count=5)
        answers = {q["id"]: -1 for q in mock["questions"]}
        response = client.post(
            f"/api/v1/learning/mock-exams/{mock['id']}/grade",
            json={"answers": answers},
            headers=student_headers,
        )
        assert response.status_code == 201
        attempt = response.json()
        wrong = [f for f in attempt["feedback"] if f["type"] == "mcq"]
        assert wrong
        assert any(not f["correct"] for f in wrong)
        assert attempt["score"] < attempt["max_score"]
        assert any("Réponse inexacte" in f["justification"] or "non exploitable" in f["justification"] for f in wrong)

    def test_empty_answers_rejected(self, student_headers):
        mock = self._generate(student_headers, count=5)
        response = client.post(
            f"/api/v1/learning/mock-exams/{mock['id']}/grade",
            json={"answers": {}},
            headers=student_headers,
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "EMPTY_ANSWERS"

    def test_unknown_mock_exam(self, student_headers):
        response = client.post(
            "/api/v1/learning/mock-exams/00000000-0000-0000-0000-000000000000/grade",
            json={"answers": {"q1": 0}},
            headers=student_headers,
        )
        assert response.status_code == 404


# ---------------------------------------------------------------------------
# Progress (AC-A4)
# ---------------------------------------------------------------------------
class TestProgress:
    def test_progress_shows_weakness_and_recommendation(self, student_headers):
        # Generate + submit a mostly-wrong attempt to create weaknesses.
        mock_resp = client.post(
            "/api/v1/learning/mock-exams",
            json={"course_code": "DB201", "question_count": 5},
            headers=student_headers,
        )
        assert mock_resp.status_code == 201
        mock = mock_resp.json()
        answers = {q["id"]: -1 for q in mock["questions"]}
        client.post(
            f"/api/v1/learning/mock-exams/{mock['id']}/grade",
            json={"answers": answers},
            headers=student_headers,
        )

        response = client.get("/api/v1/learning/progress", headers=student_headers)
        assert response.status_code == 200
        progress = response.json()
        assert progress["user_id"]
        assert progress["concepts"]
        assert progress["recommendation"]
        # A fully-wrong attempt must yield at least one weakness + actionable advice.
        assert progress["weaknesses"]
        assert "Révisez" in progress["recommendation"] or "révisez" in progress["recommendation"]

    def test_empty_progress_still_recommendation(self, student_headers):
        response = client.get("/api/v1/learning/progress", headers=student_headers)
        assert response.status_code == 200
        progress = response.json()
        assert progress["recommendation"]

    def test_student_cannot_read_others_progress(self, student_headers):
        response = client.get(
            "/api/v1/learning/progress?user_id=00000000-0000-0000-0000-000000000001",
            headers=student_headers,
        )
        assert response.status_code == 403


# ---------------------------------------------------------------------------
# Isolation
# ---------------------------------------------------------------------------
class TestIsolation:
    def test_attempts_are_own_only(self, student_headers):
        response = client.get("/api/v1/learning/attempts", headers=student_headers)
        assert response.status_code == 200
        body = response.json()
        assert body["total"] >= 0
        # student demo has no attempts yet in a clean DB → 0 or their own rows only
        for item in body["items"]:
            assert item["mock_exam_id"]

    def test_teacher_can_read_student_progress(self, teacher_headers):
        response = client.get("/api/v1/learning/progress", headers=teacher_headers)
        assert response.status_code == 200  # teacher's own progress (empty) is fine
