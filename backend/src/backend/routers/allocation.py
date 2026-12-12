"""Deterministic student allocation, seating plan, and CSV export."""
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.auth import require_teacher
from backend.db import get_db
from backend.models import Exam, Room, User
from backend.schemas import AllocationRead, SeatingPlanRead
from backend.services.allocation import (
    AllocationError,
    allocate_students,
    build_seating_plan,
    export_attendance_csv,
)

router = APIRouter(prefix="/exams/{exam_id}/allocations", tags=["Allocations"])


def _require_exam(db: Session, exam_id: UUID) -> Exam:
    exam = db.get(Exam, exam_id)
    if exam is None or exam.archived_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "EXAM_NOT_FOUND", "message": "Exam not found"},
        )
    return exam


@router.post("", response_model=List[AllocationRead], status_code=status.HTTP_201_CREATED)
async def allocate_exam(
    request: Request,
    exam_id: UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Run deterministic allocation for an exam."""
    _require_exam(db, exam_id)

    try:
        allocations = allocate_students(db, exam_id)
    except AllocationError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc

    db.flush()
    log_audit(
        db,
        current_user,
        "ALLOCATION_CREATED",
        "exam",
        exam_id,
        {"allocated_count": len(allocations)},
    )
    db.commit()

    # Build response with room codes and names
    room_ids = {a.room_id for a in allocations}
    rooms = db.query(Room).filter(Room.id.in_(room_ids)).all()
    room_map = {r.id: r for r in rooms}
    user_ids = {a.user_id for a in allocations}
    users = db.query(User).filter(User.id.in_(user_ids)).all()
    user_map = {u.id: u for u in users}

    result = []
    for a in allocations:
        room = room_map[a.room_id]
        user = user_map[a.user_id]
        result.append(
            AllocationRead(
                id=a.id,
                exam_id=a.exam_id,
                user_id=a.user_id,
                room_id=a.room_id,
                room_code=room.code,
                seat_label=a.seat_label,
                group_label=a.group_label,
                full_name=user.full_name,
            )
        )
    return result


@router.get("/seating-plan", response_model=SeatingPlanRead)
async def seating_plan(
    exam_id: UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Return the seating plan for an exam, grouped by room."""
    exam = _require_exam(db, exam_id)
    plan = build_seating_plan(db, exam_id)
    return SeatingPlanRead(
        exam_id=exam_id,
        exam_title=exam.title,
        total_students=plan["total_students"],
        rooms=plan["rooms"],
    )


@router.get("/attendance.csv")
async def export_attendance(
    exam_id: UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Export attendance CSV with name, group, and seat label."""
    exam = _require_exam(db, exam_id)
    content = export_attendance_csv(db, exam_id)
    filename = f"attendance_{exam.title.replace(' ', '_')}_{str(exam_id)[:8]}.csv"
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
