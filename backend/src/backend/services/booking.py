"""Deterministic room booking logic.

The rules live here so that the REST router and the orchestrator agent share a
single implementation: conflict detection is enforced by the PostgreSQL
`no_overlapping_booking` EXCLUDE constraint and by a pre-insert check under a
row-level lock on the room.
"""
from datetime import date, datetime
from typing import Optional
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models import Room, RoomBooking, User


class BookingError(Exception):
    """Base class for booking domain errors."""

    code = "BOOKING_ERROR"
    status_code = 400

    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class InvalidTimeWindowError(BookingError):
    code = "INVALID_TIME_WINDOW"
    status_code = 400


class RoomNotFoundError(BookingError):
    code = "ROOM_NOT_FOUND"
    status_code = 404


class BookingConflictError(BookingError):
    code = "ROOM_BOOKING_CONFLICT"
    status_code = 409


def find_conflicting_booking(
    db: Session,
    room_id: UUID,
    start: datetime,
    end: datetime,
) -> Optional[RoomBooking]:
    """Return the first confirmed booking overlapping the requested window."""
    return (
        db.query(RoomBooking)
        .filter(
            RoomBooking.room_id == room_id,
            RoomBooking.status == "confirmed",
            RoomBooking.start_time < end,
            RoomBooking.end_time > start,
        )
        .order_by(RoomBooking.start_time)
        .first()
    )


def create_booking(
    db: Session,
    actor: Optional[User],
    room_id: UUID,
    start: datetime,
    end: datetime,
    booking_date: Optional[date] = None,
) -> RoomBooking:
    """Create a confirmed booking, or raise a `BookingError` subclass.

    The caller owns the transaction: this function flushes but never commits,
    so the caller can attach audit rows and commit atomically.
    """
    if start >= end:
        raise InvalidTimeWindowError(
            "start_time must be earlier than end_time",
            {"start_time": start.isoformat(), "end_time": end.isoformat()},
        )

    room = (
        db.query(Room)
        .filter(
            Room.id == room_id,
            Room.active.is_(True),
            Room.archived_at.is_(None),
        )
        .with_for_update()
        .first()
    )
    if room is None:
        raise RoomNotFoundError(
            "Room not found or inactive",
            {"room_id": str(room_id)},
        )

    existing = find_conflicting_booking(db, room_id, start, end)
    if existing:
        raise BookingConflictError(
            "Requested slot overlaps an existing confirmed booking",
            {
                "room_id": str(room_id),
                "requested_start": start.isoformat(),
                "requested_end": end.isoformat(),
                "conflicting_booking_id": str(existing.id),
                "conflicting_start": existing.start_time.isoformat(),
                "conflicting_end": existing.end_time.isoformat(),
            },
        )

    booking = RoomBooking(
        room_id=room_id,
        booked_by=actor.id if actor else None,
        booking_date=booking_date or start.date(),
        start_time=start,
        end_time=end,
        status="confirmed",
    )
    db.add(booking)

    try:
        db.flush()
    except IntegrityError as exc:
        # The EXCLUDE constraint rejected a concurrent overlapping booking.
        db.rollback()
        raise BookingConflictError(
            "Requested slot overlaps an existing confirmed booking",
            {
                "room_id": str(room_id),
                "requested_start": start.isoformat(),
                "requested_end": end.isoformat(),
            },
        ) from exc

    return booking
