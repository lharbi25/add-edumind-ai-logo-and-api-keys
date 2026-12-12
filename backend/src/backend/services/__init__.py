"""Deterministic domain services shared by the API routers and the agents."""

from backend.services.allocation import (
    AllocationError,
    CapacityExceededError,
    NoRegistrationsError,
    allocate_students,
    build_seating_plan,
    export_attendance_csv,
)
from backend.services.booking import (
    BookingConflictError,
    BookingError,
    InvalidTimeWindowError,
    RoomNotFoundError,
    create_booking,
    find_conflicting_booking,
)

__all__ = [
    "AllocationError",
    "CapacityExceededError",
    "NoRegistrationsError",
    "allocate_students",
    "build_seating_plan",
    "export_attendance_csv",
    "BookingConflictError",
    "BookingError",
    "InvalidTimeWindowError",
    "RoomNotFoundError",
    "create_booking",
    "find_conflicting_booking",
]
