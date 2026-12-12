"""Room management router: list, filter, and availability windows."""
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.auth import require_student
from backend.db import get_db
from backend.models import Room, RoomBooking
from backend.schemas import RoomAvailabilityRead

router = APIRouter(prefix="/rooms", tags=["Rooms"])


def _parse_features(features: Optional[str]) -> Optional[List[str]]:
    """Parse a comma-separated features query param into a list."""
    if not features:
        return None
    return [f.strip().lower() for f in features.split(",") if f.strip()]


@router.get("", response_model=List[RoomAvailabilityRead])
async def list_rooms(
    building: Optional[str] = Query(None, description="Filter by building name (case-insensitive substring)"),
    camera: Optional[bool] = Query(None, description="Filter by camera availability"),
    min_capacity: Optional[int] = Query(None, ge=1, description="Minimum room capacity"),
    features: Optional[str] = Query(None, description="Comma-separated required room features"),
    available_from: Optional[datetime] = Query(None, description="Availability window start (ISO 8601)"),
    available_until: Optional[datetime] = Query(None, description="Availability window end (ISO 8601)"),
    db: Session = Depends(get_db),
    current_user=Depends(require_student),
):
    """List active rooms with optional filters and an optional availability flag."""
    query = db.query(Room).filter(Room.active.is_(True), Room.archived_at.is_(None))

    if building:
        query = query.filter(func.lower(Room.building).ilike(f"%{building.lower()}%"))
    if camera is not None:
        query = query.filter(Room.camera.is_(camera))
    if min_capacity is not None:
        query = query.filter(Room.capacity >= min_capacity)

    required_features = _parse_features(features)
    if required_features:
        query = query.filter(Room.features.contains(required_features))

    rooms = query.order_by(Room.building, Room.code).all()

    availability_requested = available_from is not None and available_until is not None
    if availability_requested:
        for room in rooms:
            room.available = not _has_overlap(db, room.id, available_from, available_until)
    else:
        for room in rooms:
            room.available = None

    return rooms


def _has_overlap(
    db: Session,
    room_id: UUID,
    start: datetime,
    end: datetime,
) -> bool:
    """Return True if a confirmed booking overlaps the requested window for this room."""
    overlap = (
        db.query(RoomBooking)
        .filter(
            RoomBooking.room_id == room_id,
            RoomBooking.status == "confirmed",
            RoomBooking.start_time < end,
            RoomBooking.end_time > start,
        )
        .first()
    )
    return overlap is not None
