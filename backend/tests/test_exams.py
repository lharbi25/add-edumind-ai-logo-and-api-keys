"""Acceptance tests for exam creation and student registration (Block 1)."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import SessionLocal
from backend.main import app
from backend.models import Course, Exam, ExamRegistration, User

client = TestClient(app)


@pytest.fixture
def admin_token():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@edumind.demo", "password": "demo-admin-48"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


@pytest.fixture
def teacher_token():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "teacher@edumind.demo", "password": "demo-teacher-48"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


@pytest.fixture
def web101_course_id():
    db = SessionLocal()
    try:
        course = db.query(Course).filter(Course.code == "WEB101").first()
        assert course is not None
        return course.id
    finally:
        db.close()


@pytest.fixture
def fresh_exam(teacher_token, web101_course_id):
    """Create an exam via the API and clean it up after the test."""
    starts_at = datetime.now(timezone.utc) + timedelta(days=90)
    payload = {
        "title": f"Examen de test {starts_at.isoformat()}",
        "course_id": str(web101_course_id),
        "starts_at": starts_at.isoformat(),
        "duration_min": 60,
        "status": "draft",
    }
    response = client.post(
        "/api/v1/exams",
        json=payload,
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert response.status_code == 201
    exam_id = response.json()["id"]
    yield exam_id

    # Cleanup in a fresh session in case the test left the previous one dirty
    db = SessionLocal()
    try:
        db.query(ExamRegistration).filter(ExamRegistration.exam_id == exam_id).delete(synchronize_session=False)
        db.query(Exam).filter(Exam.id == exam_id).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def _future_exam_start():
    return datetime.now(timezone.utc) + timedelta(days=90)


def test_create_and_list_exam(teacher_token, web101_course_id, fresh_exam):
    # The fresh_exam fixture already created an exam via the API
    response = client.get(
        "/api/v1/exams",
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert response.status_code == 200
    exams = response.json()
    assert any(e["id"] == fresh_exam for e in exams)


def test_create_exam_unknown_course(teacher_token):
    payload = {
        "title": "Examen avec cours inexistant",
        "course_id": str(uuid4()),
        "starts_at": _future_exam_start().isoformat(),
        "duration_min": 60,
        "status": "draft",
    }
    response = client.post(
        "/api/v1/exams",
        json=payload,
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "COURSE_NOT_FOUND"


def test_register_students(teacher_token, fresh_exam):
    db = SessionLocal()
    try:
        students = (
            db.query(User)
            .filter(User.role == "student", User.archived_at.is_(None))
            .order_by(User.email)
            .limit(5)
            .all()
        )
        assert len(students) == 5
        user_ids = [str(s.id) for s in students]
    finally:
        db.close()

    response = client.post(
        f"/api/v1/exams/{fresh_exam}/registrations",
        json={"user_ids": user_ids},
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert response.status_code == 201
    registrations = response.json()
    assert len(registrations) == 5
    returned_ids = {r["user_id"] for r in registrations}
    assert returned_ids == set(user_ids)

    # List registrations
    response = client.get(
        f"/api/v1/exams/{fresh_exam}/registrations",
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert response.status_code == 200
    listed = response.json()
    assert len(listed) == 5


def test_register_already_registered(teacher_token, fresh_exam):
    db = SessionLocal()
    try:
        student = db.query(User).filter(User.role == "student").first()
        assert student is not None
        user_id = str(student.id)
    finally:
        db.close()

    first = client.post(
        f"/api/v1/exams/{fresh_exam}/registrations",
        json={"user_ids": [user_id]},
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert first.status_code == 201

    second = client.post(
        f"/api/v1/exams/{fresh_exam}/registrations",
        json={"user_ids": [user_id]},
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "ALREADY_REGISTERED"
