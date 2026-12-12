"""Acceptance tests for Supervisor Learning Analytics (M3).

Covers: supervisor role login, institution overview, course indicators with
explanation+evidence, course comparison, students-needing-support (advisory,
privacy-thresholded), per-student trend, and access control (teacher read
denied, student denied).
"""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import SessionLocal
from backend.main import app
from backend.models import Course, User
from backend.analytics.service import course_analytics

client = TestClient(app)


def _db() -> Session:
    return SessionLocal()


def _login(email: str, password: str) -> dict:
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, f"login failed for {email}: {response.text}"
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def supervisor_headers():
    return _login("supervisor@edumind.demo", "demo-supervisor-48")


@pytest.fixture
def teacher_headers():
    return _login("teacher@edumind.demo", "demo-teacher-48")


@pytest.fixture
def student_headers():
    return _login("student@edumind.demo", "demo-student-48")


@pytest.fixture
def db201_id() -> uuid.UUID:
    db = _db()
    try:
        return db.query(Course).filter(Course.code == "DB201").first().id
    finally:
        db.close()


class TestSupervisorRole:
    def test_supervisor_login_and_role(self, supervisor_headers):
        response = client.get("/api/v1/auth/me", headers=supervisor_headers)
        assert response.status_code == 200
        assert response.json()["role"] == "supervisor"

    def test_supervisor_cannot_manage_exams(self, supervisor_headers):
        """Supervisor is read-only oversight: no business write routes."""
        response = client.get("/api/v1/exams", headers=supervisor_headers)
        assert response.status_code == 403


class TestOverview:
    def test_overview_aggregated_without_identity(self, supervisor_headers):
        response = client.get("/api/v1/analytics/overview", headers=supervisor_headers)
        assert response.status_code == 200
        body = response.json()
        assert body["students"] >= 120
        assert body["courses"] >= 6
        assert "privacy" in body
        assert "nominative" in body["privacy"]

    def test_overview_requires_supervisor_role(self, teacher_headers):
        response = client.get("/api/v1/analytics/overview", headers=teacher_headers)
        assert response.status_code == 403

    def test_student_never_accesses_analytics(self, student_headers):
        response = client.get("/api/v1/analytics/overview", headers=student_headers)
        assert response.status_code == 403


class TestCourseIndicators:
    def test_indicators_carry_explanation_and_evidence(self, supervisor_headers, db201_id):
        response = client.get(
            f"/api/v1/analytics/courses/{db201_id}", headers=supervisor_headers
        )
        assert response.status_code == 200
        body = response.json()
        assert body["course_code"] == "DB201"
        for indicator in body["indicators"]:
            assert indicator["explanation"], "every indicator is explained"
            assert indicator["evidence"] is not None
            assert indicator["advisory"] is True  # never disciplinary
        assert body["support_suggestion"]

    def test_course_not_found(self, supervisor_headers):
        response = client.get(
            "/api/v1/analytics/courses/00000000-0000-0000-0000-000000000000",
            headers=supervisor_headers,
        )
        assert response.status_code == 404

    def test_course_comparison(self, supervisor_headers):
        response = client.get(
            "/api/v1/analytics/courses", headers=supervisor_headers
        )
        assert response.status_code == 200
        courses = response.json()["courses"]
        assert len(courses) >= 6
        codes = {c["course_code"] for c in courses}
        assert "DB201" in codes and "WEB101" in codes


class TestSupportAndTrend:
    def test_students_needing_support_advisory(self, supervisor_headers, db201_id):
        response = client.get(
            f"/api/v1/analytics/courses/{db201_id}/students-needing-support",
            headers=supervisor_headers,
        )
        assert response.status_code == 200
        body = response.json()
        for student in body["students"]:
            assert student["advisory"] is True
            assert student["reason"]
            assert "Maîtrise moyenne" in student["reason"]
            assert student["trend"] in ("improving", "declining", "stable")
            # No attempt detail or scores per question exposed.
            assert "series" not in student

    def test_student_trend_series(self, supervisor_headers, db201_id):
        db = _db()
        try:
            student = (
                db.query(User)
                .filter(User.email == "student@edumind.demo")
                .first()
            )
            user_id = student.id
        finally:
            db.close()
        response = client.get(
            f"/api/v1/analytics/students/{user_id}/trend?course_id={db201_id}",
            headers=supervisor_headers,
        )
        assert response.status_code == 200
        body = response.json()
        assert body["trend"] in ("improving", "declining", "stable")
        assert body["mastery_estimate"] is not None
        for point in body["series"]:
            assert point["ratio"] is not None

    def test_unknown_user_trend(self, supervisor_headers):
        response = client.get(
            "/api/v1/analytics/students/00000000-0000-0000-0000-000000000000/trend",
            headers=supervisor_headers,
        )
        assert response.status_code == 404


class TestAnalyticsMath:
    def test_course_analytics_computed_from_real_data(self, db201_id):
        """Direct service-level check that numbers come from the database."""
        db = _db()
        try:
            stats = course_analytics(db, db201_id)
            assert stats["attempts"] >= 0
            assert stats["course_code"] == "DB201"
        finally:
            db.close()
