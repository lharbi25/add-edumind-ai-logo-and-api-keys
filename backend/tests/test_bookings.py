"""Acceptance tests for room booking creation and conflict detection (Block 1)."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import SessionLocal
from backend.main import app
from backend.models import Room, RoomBooking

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
def student_token():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "student@edumind.demo", "password": "demo-student-48"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


@pytest.fixture
def free_room():
    db = SessionLocal()
    try:
        room = db.query(Room).filter(Room.code == "S101").first()
        assert room is not None
        return room.id
    finally:
        db.close()


@pytest.fixture(autouse=True)
def clean_free_room_bookings(free_room):
    """Remove all prior bookings for the test room so every test starts fresh."""
    db = SessionLocal()
    try:
        db.query(RoomBooking).filter(RoomBooking.room_id == free_room).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()
    yield


def _next_free_window():
    """Return a deterministic future 2-hour window.

    The date is far enough in the future that it cannot collide with seeded
    exam bookings. The per-test cleanup fixture guarantees isolation between
    test cases.
    """
    start = datetime(2030, 1, 1, 9, 0, 0, tzinfo=timezone.utc)
    return start, start + timedelta(hours=2)


def test_create_booking(teacher_token, free_room):
    start, end = _next_free_window()
    payload = {
        "room_id": str(free_room),
        "start_time": start.isoformat(),
        "end_time": end.isoformat(),
    }

    response = client.post(
        "/api/v1/room-bookings",
        json=payload,
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["room_id"] == str(free_room)
    assert data["status"] == "confirmed"
    assert datetime.fromisoformat(data["start_time"].replace("Z", "+00:00")) == start

    db = SessionLocal()
    try:
        booking = db.query(RoomBooking).filter(RoomBooking.id == data["id"]).first()
        assert booking is not None
        assert booking.status == "confirmed"
    finally:
        db.close()


def test_booking_conflict(teacher_token, free_room):
    start, end = _next_free_window()
    # Offset the second test window so it does not collide with test_create_booking
    start = start + timedelta(days=1)
    end = end + timedelta(days=1)

    first = client.post(
        "/api/v1/room-bookings",
        json={
            "room_id": str(free_room),
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
        },
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert first.status_code == 201

    # Exactly overlapping request must fail
    overlap = client.post(
        "/api/v1/room-bookings",
        json={
            "room_id": str(free_room),
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
        },
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert overlap.status_code == 409
    error = overlap.json()["error"]
    assert error["code"] == "ROOM_BOOKING_CONFLICT"
    assert "details" in error
    assert error["details"]["conflicting_booking_id"] == first.json()["id"]

    # Partial overlap must also fail
    partial = client.post(
        "/api/v1/room-bookings",
        json={
            "room_id": str(free_room),
            "start_time": (start + timedelta(minutes=30)).isoformat(),
            "end_time": (end + timedelta(minutes=30)).isoformat(),
        },
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert partial.status_code == 409
    assert partial.json()["error"]["code"] == "ROOM_BOOKING_CONFLICT"


def test_student_cannot_create_booking(student_token, free_room):
    start, end = _next_free_window()
    response = client.post(
        "/api/v1/room-bookings",
        json={
            "room_id": str(free_room),
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
        },
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_booking_invalid_time_window(teacher_token, free_room):
    now = datetime.now(timezone.utc) + timedelta(days=90)
    response = client.post(
        "/api/v1/room-bookings",
        json={
            "room_id": str(free_room),
            "start_time": (now + timedelta(hours=2)).isoformat(),
            "end_time": now.isoformat(),
        },
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_TIME_WINDOW"


def test_booking_unknown_room(teacher_token):
    start, end = _next_free_window()
    response = client.post(
        "/api/v1/room-bookings",
        json={
            "room_id": str(uuid4()),
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
        },
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ROOM_NOT_FOUND"


def test_concurrent_bookings_one_wins(teacher_token, free_room):
    """Two overlapping POSTs for the same room must result in exactly one 201."""
    start, end = _next_free_window()
    start = start + timedelta(days=2)
    end = end + timedelta(days=2)

    payload = {
        "room_id": str(free_room),
        "start_time": start.isoformat(),
        "end_time": end.isoformat(),
    }
    headers = {"Authorization": f"Bearer {teacher_token}"}

    def post_once():
        local_client = TestClient(app)
        return local_client.post("/api/v1/room-bookings", json=payload, headers=headers)

    with ThreadPoolExecutor(max_workers=2) as executor:
        future_a = executor.submit(post_once)
        future_b = executor.submit(post_once)
        responses = [future_a.result(), future_b.result()]

    statuses = [r.status_code for r in responses]
    assert statuses.count(201) == 1
    assert statuses.count(409) == 1

    winner = [r for r in responses if r.status_code == 201][0]
    loser = [r for r in responses if r.status_code == 409][0]
    assert loser.json()["error"]["code"] == "ROOM_BOOKING_CONFLICT"
    assert loser.json()["error"]["details"]["conflicting_booking_id"] == winner.json()["id"]
