"""Acceptance tests for deterministic allocation and CSV export (Block 1)."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import SessionLocal
from backend.main import app
from backend.models import Allocation, Course, Exam, ExamRegistration, Room, User

client = TestClient(app)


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
def small_exam(teacher_token, web101_course_id):
    """Create an exam with 3 registered students and yield (exam_id, user_ids)."""
    db = SessionLocal()
    try:
        exam = Exam(
            course_id=web101_course_id,
            title="Examen allocation test",
            starts_at=datetime.now(timezone.utc) + timedelta(days=90),
            duration_min=60,
            status="draft",
            created_by=None,
        )
        db.add(exam)
        db.commit()
        db.refresh(exam)

        students = (
            db.query(User)
            .filter(User.role == "student", User.archived_at.is_(None))
            .order_by(User.email)
            .limit(3)
            .all()
        )
        user_ids = [s.id for s in students]
    finally:
        db.close()

    response = client.post(
        f"/api/v1/exams/{exam.id}/registrations",
        json={"user_ids": [str(uid) for uid in user_ids]},
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert response.status_code == 201

    yield exam.id, user_ids

    # Cleanup: delete allocations and registrations for this exam
    db = SessionLocal()
    try:
        db.query(Allocation).filter(Allocation.exam_id == exam.id).delete(synchronize_session=False)
        db.query(ExamRegistration).filter(ExamRegistration.exam_id == exam.id).delete(synchronize_session=False)
        db.query(Exam).filter(Exam.id == exam.id).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def test_allocation_coverage(teacher_token, small_exam):
    exam_id, user_ids = small_exam

    response = client.post(
        f"/api/v1/exams/{exam_id}/allocations",
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert response.status_code == 201
    allocations = response.json()
    assert len(allocations) == len(user_ids)

    # No duplicate seat labels within this exam
    seat_labels = [a["seat_label"] for a in allocations]
    assert len(set(seat_labels)) == len(seat_labels)

    # All registered users are allocated
    allocated_user_ids = {a["user_id"] for a in allocations}
    assert allocated_user_ids == {str(uid) for uid in user_ids}

    # Deterministic re-run yields the same result
    response2 = client.post(
        f"/api/v1/exams/{exam_id}/allocations",
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert response2.status_code == 201
    allocations2 = response2.json()
    assert [a["seat_label"] for a in allocations2] == seat_labels


def test_seating_plan(teacher_token, small_exam):
    exam_id, _ = small_exam

    client.post(
        f"/api/v1/exams/{exam_id}/allocations",
        headers={"Authorization": f"Bearer {teacher_token}"},
    )

    response = client.get(
        f"/api/v1/exams/{exam_id}/allocations/seating-plan",
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert response.status_code == 200
    plan = response.json()
    assert plan["exam_id"] == str(exam_id)
    assert plan["total_students"] == 3
    assert len(plan["rooms"]) >= 1
    assert sum(len(r["seats"]) for r in plan["rooms"]) == 3


def test_attendance_csv(teacher_token, small_exam):
    exam_id, _ = small_exam

    client.post(
        f"/api/v1/exams/{exam_id}/allocations",
        headers={"Authorization": f"Bearer {teacher_token}"},
    )

    response = client.get(
        f"/api/v1/exams/{exam_id}/allocations/attendance.csv",
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert response.status_code == 200
    content = response.text
    assert "seat_label,full_name,group_label,present" in content
    assert content.count("\n") == 4  # header + 3 students
    assert "AMPHI-A-001" in content


def test_capacity_exceeded(teacher_token, web101_course_id):
    """Make total active room capacity lower than the number of registrations."""
    db = SessionLocal()
    temp_room_id = None
    deactivated_room_ids = []
    exam_id = None
    try:
        # Create a temporary single-seat room and remember which rooms are active
        temp_room = Room(
            code="TEMP-1SEAT",
            building="Test",
            capacity=1,
            features=[],
            camera=False,
            active=True,
        )
        db.add(temp_room)
        db.commit()
        db.refresh(temp_room)
        temp_room_id = temp_room.id

        active_rooms = db.query(Room).filter(Room.active.is_(True), Room.id != temp_room_id).all()
        deactivated_room_ids = [r.id for r in active_rooms]
        for room in active_rooms:
            room.active = False
        db.commit()

        # Create an exam and register 2 students
        exam = Exam(
            course_id=web101_course_id,
            title="Examen capacité insuffisante",
            starts_at=datetime.now(timezone.utc) + timedelta(days=90),
            duration_min=60,
            status="draft",
            created_by=None,
        )
        db.add(exam)
        db.commit()
        db.refresh(exam)
        exam_id = exam.id

        students = (
            db.query(User)
            .filter(User.role == "student")
            .order_by(User.email)
            .limit(2)
            .all()
        )
        for s in students:
            db.add(ExamRegistration(exam_id=exam_id, user_id=s.id, group_label=s.group_label))
        db.commit()
    finally:
        db.close()

    try:
        response = client.post(
            f"/api/v1/exams/{exam_id}/allocations",
            headers={"Authorization": f"Bearer {teacher_token}"},
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "CAPACITY_EXCEEDED"
    finally:
        # Cleanup in a fresh session to avoid dirty transaction state
        db = SessionLocal()
        try:
            for room_id in deactivated_room_ids:
                db.query(Room).filter(Room.id == room_id).update({"active": True})
            if temp_room_id:
                db.query(Room).filter(Room.id == temp_room_id).delete(synchronize_session=False)
            db.query(Allocation).filter(Allocation.exam_id == exam_id).delete(synchronize_session=False)
            db.query(ExamRegistration).filter(ExamRegistration.exam_id == exam_id).delete(synchronize_session=False)
            db.query(Exam).filter(Exam.id == exam_id).delete(synchronize_session=False)
            db.commit()
        finally:
            db.close()
