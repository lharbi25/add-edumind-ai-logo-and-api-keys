"""Deterministic student allocation, seating plan, and attendance export.

Shared by the REST router and the allocation agent so that a plan executed by
the orchestrator produces exactly the same seating plan as the direct API call.
"""
import csv
import io
from typing import List, Optional, Sequence
from uuid import UUID

from sqlalchemy.orm import Session

from backend.models import Allocation, ExamRegistration, Room, User


class AllocationError(Exception):
    """Base class for allocation domain errors."""

    code = "ALLOCATION_ERROR"
    status_code = 400

    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class NoRegistrationsError(AllocationError):
    code = "NO_REGISTRATIONS"
    status_code = 400


class CapacityExceededError(AllocationError):
    code = "CAPACITY_EXCEEDED"
    status_code = 409


def compute_distribution(
    db: Session,
    exam_id: UUID,
    room_codes: Optional[Sequence[str]] = None,
) -> dict:
    """Compute the deterministic seating distribution without writing anything.

    Ordering rules:
      1. Registrations are sorted by (group_label, user_id).
      2. Rooms are sorted by code.
      3. Seat labels are `{room_code}-{n:03d}`.

    Returns a dict with the registrations, the rooms, the planned assignments
    and the total available capacity.
    """
    registrations = (
        db.query(ExamRegistration)
        .filter(ExamRegistration.exam_id == exam_id)
        .all()
    )
    if not registrations:
        raise NoRegistrationsError(
            "No students registered for this exam",
            {"exam_id": str(exam_id)},
        )

    rooms = (
        db.query(Room)
        .filter(Room.active.is_(True), Room.archived_at.is_(None))
        .order_by(Room.code)
        .all()
    )
    if room_codes is not None:
        allowed = set(room_codes)
        rooms = [r for r in rooms if r.code in allowed]

    total_capacity = sum(r.capacity for r in rooms)
    if len(registrations) > total_capacity:
        raise CapacityExceededError(
            "Total room capacity is insufficient for registered students",
            {
                "exam_id": str(exam_id),
                "registered": len(registrations),
                "total_capacity": total_capacity,
            },
        )

    sorted_registrations = sorted(
        registrations,
        key=lambda r: (r.group_label or "", str(r.user_id)),
    )

    user_ids = [r.user_id for r in sorted_registrations]
    users = db.query(User).filter(User.id.in_(user_ids)).all()
    user_map = {u.id: u for u in users}

    assignments = []
    reg_index = 0
    for room in rooms:
        if reg_index >= len(sorted_registrations):
            break
        seats_to_fill = min(room.capacity, len(sorted_registrations) - reg_index)
        for seat_number in range(1, seats_to_fill + 1):
            registration = sorted_registrations[reg_index]
            user = user_map[registration.user_id]
            assignments.append(
                {
                    "room_id": room.id,
                    "room_code": room.code,
                    "seat_label": f"{room.code}-{seat_number:03d}",
                    "user_id": registration.user_id,
                    "group_label": registration.group_label or user.group_label,
                }
            )
            reg_index += 1

    return {
        "exam_id": exam_id,
        "registrations": sorted_registrations,
        "rooms": rooms,
        "assignments": assignments,
        "total_capacity": total_capacity,
        "assigned": len(assignments),
        "unassigned": len(sorted_registrations) - len(assignments),
    }


def allocate_students(
    db: Session,
    exam_id: UUID,
    room_codes: Optional[Sequence[str]] = None,
) -> List[Allocation]:
    """Persist the deterministic allocation for an exam.

    The caller owns the transaction: this function flushes but never commits.
    """
    distribution = compute_distribution(db, exam_id, room_codes)

    # Remove any previous allocations for this exam (idempotent)
    db.query(Allocation).filter(Allocation.exam_id == exam_id).delete(synchronize_session=False)

    allocations: List[Allocation] = []
    for item in distribution["assignments"]:
        allocation = Allocation(
            exam_id=exam_id,
            user_id=item["user_id"],
            room_id=item["room_id"],
            seat_label=item["seat_label"],
            group_label=item["group_label"],
        )
        db.add(allocation)
        allocations.append(allocation)

    db.flush()
    return allocations


def build_seating_plan(db: Session, exam_id: UUID) -> dict:
    """Return the seating plan for an exam, grouped by room."""
    allocations = (
        db.query(Allocation)
        .filter(Allocation.exam_id == exam_id)
        .order_by(Allocation.seat_label)
        .all()
    )

    room_ids = {a.room_id for a in allocations}
    rooms = db.query(Room).filter(Room.id.in_(room_ids)).order_by(Room.code).all()

    user_ids = {a.user_id for a in allocations}
    users = db.query(User).filter(User.id.in_(user_ids)).all()
    user_map = {u.id: u for u in users}

    rooms_out = []
    for room in rooms:
        room_allocs = [a for a in allocations if a.room_id == room.id]
        seats = [
            {
                "seat_label": a.seat_label,
                "user_id": str(a.user_id),
                "full_name": user_map[a.user_id].full_name,
                "group_label": a.group_label,
            }
            for a in room_allocs
        ]
        rooms_out.append(
            {
                "room_id": str(room.id),
                "room_code": room.code,
                "capacity": room.capacity,
                "seats": seats,
            }
        )

    return {
        "exam_id": str(exam_id),
        "total_students": len(allocations),
        "rooms": rooms_out,
    }


def export_attendance_csv(db: Session, exam_id: UUID) -> str:
    """Return the attendance CSV content for an exam."""
    allocations = (
        db.query(Allocation)
        .filter(Allocation.exam_id == exam_id)
        .order_by(Allocation.seat_label)
        .all()
    )

    user_ids = {a.user_id for a in allocations}
    users = db.query(User).filter(User.id.in_(user_ids)).all()
    user_map = {u.id: u for u in users}

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["seat_label", "full_name", "group_label", "present"])
    for a in allocations:
        user = user_map[a.user_id]
        writer.writerow(
            [
                a.seat_label,
                user.full_name,
                a.group_label or user.group_label or "",
                "",
            ]
        )
    return output.getvalue()
