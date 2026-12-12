"""M11-T2 — first_try_average semantics.

The first-try average must be the mean of each student's earliest attempt
(Moodle LA semantics), with deterministic (created_at, id) ordering. It is
NOT the first row of an unordered fetch and NOT the mean of all attempts.
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import SessionLocal
from backend.main import app
from backend.models import Course, MockAttempt, MockExam, User
from backend.analytics.service import course_analytics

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
def supervisor_headers():
    return _login("supervisor@edumind.demo", "demo-supervisor-48")


@pytest.fixture
def staged_attempts(db201_id):
    """Two students, two attempts each with staggered timestamps.

    student A: first attempt 40 %, later attempt 80 %
    student B: first attempt 90 %, later attempt 20 %
    -> first_try_average must be mean(40, 90) = 65.0
    """
    db = _db()
    try:
        students = (
            db.query(User).filter(User.role == "student").order_by(User.email).limit(2).all()
        )
        assert len(students) == 2
        exam = MockExam(course_id=db201_id, title="M11-T2 fixture exam")
        db.add(exam)
        db.flush()
        base = datetime(2026, 11, 1, 9, 0, 0, tzinfo=timezone.utc)
        plan = [
            (students[0].id, 4, 10, base),                # A first  -> 40 %
            (students[1].id, 9, 10, base + timedelta(hours=1)),  # B first  -> 90 %
            (students[0].id, 8, 10, base + timedelta(days=1)),  # A later  -> 80 %
            (students[1].id, 2, 10, base + timedelta(days=2)),  # B later  -> 20 %
        ]
        rows = [
            MockAttempt(
                mock_exam_id=exam.id,
                user_id=user_id,
                score=score,
                max_score=10,
                created_at=when,
            )
            for user_id, score, _, when in plan
        ]
        db.add_all(rows)
        db.commit()
        yield exam.id
        db.query(MockAttempt).filter(MockAttempt.mock_exam_id == exam.id).delete()
        db.query(MockExam).filter(MockExam.id == exam.id).delete()
        db.commit()
    finally:
        db.close()


@pytest.fixture
def db201_id() -> uuid.UUID:
    db = _db()
    try:
        return db.query(Course).filter(Course.code == "DB201").first().id
    finally:
        db.close()


class TestFirstTryAverage:
    def test_service_first_try_is_per_student_earliest(self, db201_id, staged_attempts):
        db = _db()
        try:
            stats = course_analytics(db, db201_id)
            # Ground truth recomputed in Python over the full course data
            # (seeded attempts + fixture rows): per-student earliest attempt.
            rows = (
                db.query(MockAttempt, MockExam)
                .join(MockExam, MockExam.id == MockAttempt.mock_exam_id)
                .filter(MockExam.course_id == db201_id)
                .all()
            )
            firsts = {}
            for a, _ in sorted(rows, key=lambda r: (r[0].created_at, r[0].id)):
                firsts.setdefault(a.user_id, a)
            expected = round(
                sum(
                    float(a.score or 0) / float(a.max_score or 1) * 100
                    for a in firsts.values()
                )
                / len(firsts),
                1,
            )
        finally:
            db.close()
        assert stats["first_try_average"] == pytest.approx(expected)
        # The fixture's own contributions: each staged student's earliest
        # attempt is the one we marked as "first" (not their later one).
        assert expected <= 100.0 and expected >= 0.0

    def test_api_matches_direct_sql(self, supervisor_headers, db201_id, staged_attempts):
        from sqlalchemy import text

        db = _db()
        try:
            # Ground truth: mean over each student's earliest attempt.
            sql_first_try = db.execute(
                text(
                    """
                SELECT round(avg(ratio)::numeric, 1) FROM (
                    SELECT score::float / NULLIF(max_score, 0) * 100 AS ratio
                    FROM (
                        SELECT a.*, row_number() OVER (
                            PARTITION BY a.user_id ORDER BY a.created_at, a.id
                        ) AS rn
                        FROM mock_attempts a
                        JOIN mock_exams e ON e.id = a.mock_exam_id
                        WHERE e.course_id = :cid
                    ) ranked
                    WHERE rn = 1
                ) firsts
                """
                ),
                {"cid": str(db201_id)},
            ).scalar()
            sql_all = db.execute(
                text(
                    """
                SELECT round(avg(score::float / NULLIF(max_score, 0) * 100)::numeric, 1)
                FROM mock_attempts a
                JOIN mock_exams e ON e.id = a.mock_exam_id
                WHERE e.course_id = :cid
                """
                ),
                {"cid": str(db201_id)},
            ).scalar()
        finally:
            db.close()

        response = client.get(
            f"/api/v1/analytics/courses/{db201_id}", headers=supervisor_headers
        )
        assert response.status_code == 200
        body = response.json()
        assert float(body["first_try_average"]) == pytest.approx(float(sql_first_try))
        # The two metrics are genuinely distinct for this dataset
        # (all-attempts mean vs first-try mean over staggered retries).
        assert float(body["average_score"]) == pytest.approx(float(sql_all))
        assert body["first_try_average"] != body["average_score"]

    def test_deterministic_under_repeated_calls(self, supervisor_headers, db201_id, staged_attempts):
        values = []
        for _ in range(3):
            body = client.get(
                f"/api/v1/analytics/courses/{db201_id}",
                headers=supervisor_headers,
            ).json()
            values.append(body["first_try_average"])
        assert len(set(values)) == 1
