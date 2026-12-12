"""Acceptance tests for room listing and availability (Block 1)."""
from datetime import datetime, timedelta, timezone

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


def _get_db() -> Session:
    db = SessionLocal()
    try:
        return db
    finally:
        db.close()


def test_list_rooms_filtered(admin_token):
    response = client.get(
        "/api/v1/rooms",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    all_rooms = response.json()
    assert len(all_rooms) == 12

    # Filter by building
    response = client.get(
        "/api/v1/rooms?building=Lettres",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    lettres = response.json()
    assert len(lettres) == 5
    assert all("Lettres" in r["building"] for r in lettres)

    # Filter by camera
    response = client.get(
        "/api/v1/rooms?camera=true",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    with_camera = response.json()
    assert all(r["camera"] for r in with_camera)

    # Filter by features
    response = client.get(
        "/api/v1/rooms?features=pc",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    pc_rooms = response.json()
    assert len(pc_rooms) == 2
    assert all("pc" in r["features"] for r in pc_rooms)

    # Combined filter
    response = client.get(
        "/api/v1/rooms?building=Sciences&camera=true&min_capacity=25",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    filtered = response.json()
    assert len(filtered) >= 2
    assert all("Sciences" in r["building"] and r["camera"] and r["capacity"] >= 25 for r in filtered)


def test_room_availability(admin_token):
    db = _get_db()
    try:
        room = db.query(Room).filter(Room.code == "S101").first()
        assert room is not None

        # Pick a future window that does not overlap with seeded data
        start = datetime.now(timezone.utc) + timedelta(days=30)
        end = start + timedelta(hours=2)

        # Without availability params, flag should be null
        response = client.get(
            f"/api/v1/rooms?building=Sciences&code=S101",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data[0]["available"] is None

        # With availability params on a free window
        response = client.get(
            "/api/v1/rooms",
            params={
                "available_from": start.isoformat(),
                "available_until": end.isoformat(),
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 200
        rooms = response.json()
        s101 = next((r for r in rooms if r["code"] == "S101"), None)
        assert s101 is not None
        assert s101["available"] is True

        # Create a confirmed booking and verify availability flips to false
        booking = RoomBooking(
            room_id=room.id,
            booked_by=None,
            booking_date=start.date(),
            start_time=start,
            end_time=end,
            status="confirmed",
        )
        db.add(booking)
        db.commit()

        response = client.get(
            "/api/v1/rooms",
            params={
                "available_from": start.isoformat(),
                "available_until": end.isoformat(),
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 200
        rooms = response.json()
        s101 = next((r for r in rooms if r["code"] == "S101"), None)
        assert s101["available"] is False
    finally:
        db.query(RoomBooking).filter(
            RoomBooking.room_id == room.id,
            RoomBooking.start_time == start,
            RoomBooking.end_time == end,
        ).delete(synchronize_session=False)
        db.commit()
        db.close()


def test_student_can_list_rooms(student_token):
    response = client.get(
        "/api/v1/rooms",
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert response.status_code == 200
    assert len(response.json()) == 12
