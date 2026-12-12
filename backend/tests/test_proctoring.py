"""Acceptance tests for proctoring review and privacy rules (spec §6.7, §10, AC-P1–P4).

Covers: incident queue content, human review with mandatory comment,
aggregate report without PII, student access denied, retention purge.
"""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import SessionLocal
from backend.main import app
from backend.models import (
    Exam,
    ProctoringIncident,
    ProctoringSession,
    Room,
)

client = TestClient(app)


def _db() -> Session:
    return SessionLocal()


@pytest.fixture
def admin_headers():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@edumind.demo", "password": "demo-admin-48"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def teacher_headers():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "teacher@edumind.demo", "password": "demo-teacher-48"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def student_headers():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "student@edumind.demo", "password": "demo-student-48"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _pending_incident(admin_headers) -> dict:
    """Return a pending incident, creating a fresh one when the queue is drained."""
    response = client.get(
        "/api/v1/proctoring/incidents?status=pending",
        headers=admin_headers,
    )
    assert response.status_code == 200
    items = response.json()["items"]
    if items:
        return items[0]

    # All seeded incidents reviewed during this run: create a fresh pending one.
    db = _db()
    try:
        exam = db.query(Exam).filter(Exam.title == "Examen Programmation Web").first()
        session = (
            db.query(ProctoringSession)
            .filter(ProctoringSession.exam_id == exam.id)
            .first()
        )
        from datetime import datetime, timezone
        incident = ProctoringIncident(
            session_id=session.id,
            type="second_presence",
            severity="medium",
            confidence=0.6,
            clip_ref="clip-test.mp4",
            seat_label="AMPHI-A-99",
            status="pending",
        )
        db.add(incident)
        db.commit()
        db.refresh(incident)
        return {
            "id": str(incident.id),
            "status": "pending",
        }
    finally:
        db.close()


@pytest.fixture
def exam_id() -> uuid.UUID:
    db = _db()
    try:
        exam = (
            db.query(Exam)
            .filter(Exam.title == "Examen Programmation Web")
            .first()
        )
        return exam.id
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Incident queue (AC-P1)
# ---------------------------------------------------------------------------
class TestIncidentQueue:
    def test_pending_incidents_listed_without_identity(self, admin_headers):
        response = client.get("/api/v1/proctoring/incidents", headers=admin_headers)
        assert response.status_code == 200
        body = response.json()
        assert body["total"] >= 12  # 12 seeded incidents
        for item in body["items"]:
            # Required reviewer fields present…
            assert item["type"]
            assert item["severity"]
            assert item["status"] in ("pending", "confirmed", "dismissed")
            assert item["seat_label"]
            # …and no student identity fields ever leak.
            for forbidden in ("user_id", "full_name", "email", "student_id"):
                assert forbidden not in item

    def test_filter_by_status_and_exam(self, admin_headers, exam_id):
        # Guarantee at least one pending incident exists for this exam.
        _pending_incident(admin_headers)
        response = client.get(
            f"/api/v1/proctoring/incidents?status=pending&exam_id={exam_id}",
            headers=admin_headers,
        )
        assert response.status_code == 200
        body = response.json()
        assert body["total"] >= 1
        assert all(i["status"] == "pending" for i in body["items"])
        assert all(i["exam_id"] == str(exam_id) for i in body["items"])

    def test_invalid_status_filter(self, admin_headers):
        response = client.get(
            "/api/v1/proctoring/incidents?status=zzz", headers=admin_headers
        )
        assert response.status_code == 400

    def test_students_have_no_proctoring_read_access(self, student_headers):
        response = client.get(
            "/api/v1/proctoring/incidents", headers=student_headers
        )
        assert response.status_code == 403


# ---------------------------------------------------------------------------
# Human review (AC-P2)
# ---------------------------------------------------------------------------
class TestHumanReview:

    def test_confirm_with_comment(self, admin_headers):
        incident = _pending_incident(admin_headers)
        response = client.patch(
            f"/api/v1/proctoring/incidents/{incident['id']}",
            json={
                "decision": "confirmed",
                "comment": "Deux silhouettes visibles sur le clip de référence.",
            },
            headers=admin_headers,
        )
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "confirmed"
        assert body["decision_comment"]
        assert body["reviewed_at"]

    def test_review_requires_comment(self, admin_headers):
        incident = _pending_incident(admin_headers)
        response = client.patch(
            f"/api/v1/proctoring/incidents/{incident['id']}",
            json={"decision": "dismissed", "comment": ""},
            headers=admin_headers,
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "COMMENT_REQUIRED"

    def test_already_reviewed_incident_rejects_second_decision(self, admin_headers):
        incident = _pending_incident(admin_headers)
        first = client.patch(
            f"/api/v1/proctoring/incidents/{incident['id']}",
            json={"decision": "dismissed", "comment": "Faux positif confirmé."},
            headers=admin_headers,
        )
        assert first.status_code == 200
        second = client.patch(
            f"/api/v1/proctoring/incidents/{incident['id']}",
            json={"decision": "confirmed", "comment": "changement d'avis"},
            headers=admin_headers,
        )
        assert second.status_code == 400

    def test_invalid_decision_rejected(self, admin_headers):
        incident = _pending_incident(admin_headers)
        response = client.patch(
            f"/api/v1/proctoring/incidents/{incident['id']}",
            json={"decision": "sanction", "comment": "interdit"},
            headers=admin_headers,
        )
        assert response.status_code == 422  # Literal["confirmed", "dismissed"]

    def test_teacher_can_review_too(self, teacher_headers):
        response = client.get(
            "/api/v1/proctoring/incidents?status=pending",
            headers=teacher_headers,
        )
        assert response.status_code == 200
        items = response.json()["items"]
        if items:
            incident = items[0]
            decision = client.patch(
                f"/api/v1/proctoring/incidents/{incident['id']}",
                json={"decision": "dismissed", "comment": "Rien à signaler."},
                headers=teacher_headers,
            )
            assert decision.status_code == 200

    def test_student_cannot_review(self, student_headers):
        response = client.patch(
            "/api/v1/proctoring/incidents/00000000-0000-0000-0000-000000000000",
            json={"decision": "confirmed", "comment": "hack"},
            headers=student_headers,
        )
        assert response.status_code == 403

    def test_review_is_traced_in_audit_log(self, admin_headers):
        incident = _pending_incident(admin_headers)
        client.patch(
            f"/api/v1/proctoring/incidents/{incident['id']}",
            json={"decision": "confirmed", "comment": "Tracé pour l'audit."},
            headers=admin_headers,
        )
        response = client.get(
            "/api/v1/audit?action=INCIDENT_REVIEWED", headers=admin_headers
        )
        assert response.status_code == 200
        assert response.json()["total"] >= 1


# ---------------------------------------------------------------------------
# Session report (AC-P4)
# ---------------------------------------------------------------------------
class TestSessionReport:
    def test_report_aggregates_without_pii(self, admin_headers, exam_id):
        response = client.get(
            f"/api/v1/proctoring/reports/{exam_id}", headers=admin_headers
        )
        assert response.status_code == 200
        report = response.json()
        assert report["total_incidents"] >= 1
        assert report["sessions"] >= 1
        assert report["by_type"]  # e.g. {"second_presence": 2, ...}
        assert report["by_room"]  # e.g. {"AMPHI-A": 2, "S101": 2, ...}
        # No identity anywhere in the aggregated payload.
        text = str(report)
        for forbidden in ("full_name", "user_id", "@edumind", "seat"):
            assert forbidden not in text.lower() or forbidden in ("seat_label",)
        assert "nominative" in report["privacy"] or "agrégé" in report["privacy"]

    def test_report_unknown_exam(self, admin_headers):
        response = client.get(
            "/api/v1/proctoring/reports/00000000-0000-0000-0000-000000000000",
            headers=admin_headers,
        )
        assert response.status_code == 404

    def test_report_requires_teacher_role(self, student_headers, exam_id):
        response = client.get(
            f"/api/v1/proctoring/reports/{exam_id}", headers=student_headers
        )
        assert response.status_code == 403


# ---------------------------------------------------------------------------
# Sessions and retention
# ---------------------------------------------------------------------------
class TestSessions:
    def test_sessions_listed_with_retention(self, admin_headers):
        response = client.get("/api/v1/proctoring/sessions", headers=admin_headers)
        assert response.status_code == 200
        sessions = response.json()
        assert len(sessions) >= 6  # 6 seeded sessions
        for s in sessions:
            assert s["retention_until"]
            assert s["source"]

    def test_signals_catalogue_is_non_biometric(self, admin_headers):
        response = client.get("/api/v1/proctoring/signals", headers=admin_headers)
        assert response.status_code == 200
        types = response.json()["allowed_types"]
        assert set(types) == {
            "second_presence",
            "silhouette_absent",
            "prolonged_inactivity",
            "place_occlusion",
        }
        # Explicitly forbidden signal types are absent.
        for forbidden in ("face", "facial", "biometric", "identity"):
            assert not any(forbidden in t for t in types)

    def test_open_session_requires_consent(self, admin_headers, exam_id):
        db = _db()
        try:
            room = db.query(Room).filter(Room.code == "AMPHI-A").first()
            room_id = room.id
        finally:
            db.close()
        response = client.post(
            "/api/v1/proctoring/sessions",
            json={
                "exam_id": str(exam_id),
                "room_id": str(room_id),
                "source": "clip-test.mp4",
                "consent_recorded": False,
            },
            headers=admin_headers,
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "CONSENT_REQUIRED"


# ---------------------------------------------------------------------------
# No sanction route exists (AC-P3)
# ---------------------------------------------------------------------------
class TestNoSanctionRoute:
    def test_no_sanction_route_in_api(self):
        """No route can sanction, grade or disqualify a student."""
        routes = []
        for inc in client.app.routes:
            if hasattr(inc, "original_router"):
                for r in inc.original_router.routes:
                    routes.append((r.path, sorted(r.methods)))
        for path, methods in routes:
            for forbidden in ("sanction", "penalt", "disqualif", "verdict"):
                assert forbidden not in path.lower(), path
