"""M11-T4 — variant_of_exam_id exposed through ExamRead.

The exams table has always persisted variant_of_exam_id; the API schema must
expose it so the UI can badge generated variants and show the source exam.
Backward compatibility: existing ExamRead keys are unchanged, and original
exams carry variant_of_exam_id = null.
"""
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.db import SessionLocal
from backend.models import Course

client = TestClient(app)


def _login(email: str, password: str) -> dict:
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def db201_id():
    db = SessionLocal()
    try:
        return db.query(Course).filter(Course.code == "DB201").first().id
    finally:
        db.close()


class TestVariantMetadata:
    def test_exam_read_exposes_variant_of_exam_id(self, db201_id):
        """Original exams expose null; generated variants expose the source id."""
        headers = _login("teacher@edumind.demo", "demo-teacher-48")

        created = client.post(
            "/api/v1/exams",
            json={
                "course_id": str(db201_id),
                "title": "M11-T4 source exam",
                "starts_at": "2027-06-01T08:00:00Z",
                "duration_min": 60,
            },
            headers=headers,
        )
        assert created.status_code == 201, created.text
        source = created.json()

        variant_resp = client.post(
            f"/api/v1/exams/{source['id']}/similar",
            json={"variants_per_question": 1},
            headers=headers,
        )
        assert variant_resp.status_code == 201, variant_resp.text
        variant_id = variant_resp.json()["variant_exam_id"]

        # The list endpoint exposes the relationship for every consumer.
        listed = client.get("/api/v1/exams", headers=headers).json()
        by_id = {e["id"]: e for e in listed}
        assert "variant_of_exam_id" in by_id[source["id"]]
        assert by_id[source["id"]]["variant_of_exam_id"] is None
        assert by_id[variant_id]["variant_of_exam_id"] == source["id"]

        # The single-exam read path exposes it too.
        one = client.get(f"/api/v1/exams/{variant_id}", headers=headers).json()
        assert one["variant_of_exam_id"] == source["id"]

        # Backward compatibility: pre-existing ExamRead keys still present.
        expected_keys = {
            "id", "title", "starts_at", "duration_min", "status",
            "course_id", "created_by", "created_at",
        }
        assert expected_keys <= set(one.keys())

    def test_original_exams_have_no_variant_badge_data(self):
        headers = _login("teacher@edumind.demo", "demo-teacher-48")
        listed = client.get("/api/v1/exams", headers=headers).json()
        originals = [e for e in listed if e["variant_of_exam_id"] is None]
        assert originals, "seeded originals must exist"
        for exam in originals:
            assert exam["variant_of_exam_id"] is None
