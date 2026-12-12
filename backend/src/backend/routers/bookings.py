"""Room booking router with PostgreSQL EXCLUDE conflict detection."""
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.auth import require_teacher
from backend.db import get_db
from backend.models import Room, RoomBooking, User
from backend.schemas import RoomBookingCreate, RoomBookingRead
from backend.services.booking import BookingError, create_booking

router = APIRouter(prefix="/room-bookings", tags=["Room bookings"])


@router.get("", response_model=List[RoomBookingRead])
async def list_bookings(
    room_id: Optional[UUID] = Query(None),
    from_time: Optional[datetime] = Query(None, alias="from"),
    to_time: Optional[datetime] = Query(None, alias="to"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """List bookings, most recent first, filterable by room and window."""
    query = db.query(RoomBooking).filter(RoomBooking.status == "confirmed")
    if room_id is not None:
        query = query.filter(RoomBooking.room_id == room_id)
    if from_time is not None:
        query = query.filter(RoomBooking.end_time > from_time)
    if to_time is not None:
        query = query.filter(RoomBooking.start_time < to_time)
    bookings = (
        query.order_by(RoomBooking.start_time.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )
    return bookings


@router.post(
    "",
    response_model=RoomBookingRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_room_booking(
    request: Request,
    payload: RoomBookingCreate,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Create a confirmed room booking if the requested slot is free.

    Conflicts are prevented at the database level by the `no_overlapping_booking`
    EXCLUDE constraint and at the application level by a pre-insert check under a
    row-level lock on the room.
    """
    try:
        booking = create_booking(
            db,
            current_user,
            payload.room_id,
            payload.start_time,
            payload.end_time,
            payload.booking_date,
        )
    except BookingError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc

    log_audit(
        db,
        current_user,
        "BOOKING_CREATED",
        "room_booking",
        booking.id,
        {
            "room_id": str(payload.room_id),
            "booking_date": str(booking.booking_date),
            "start_time": payload.start_time.isoformat(),
            "end_time": payload.end_time.isoformat(),
        },
    )
    db.commit()
    db.refresh(booking)
    return booking


@router.get("/{booking_id}", response_model=RoomBookingRead)
async def get_booking(
    booking_id: UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Retrieve a single booking by ID."""
    booking = db.get(RoomBooking, booking_id)
    if booking is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "BOOKING_NOT_FOUND",
                "message": "Booking not found",
            },
        )
    return booking
