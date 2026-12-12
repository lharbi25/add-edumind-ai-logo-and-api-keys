"""Supervisor Learning Analytics API (M3).

Access: `require_supervisor` (admin + supervisor). Teachers keep their own
progress views; students never access analytics. Indicators are advisory
only — every one carries an explanation and evidence; no disciplinary data.
"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.auth import require_admin, require_role
from backend.db import get_db
from backend.models import Course, User
from backend.analytics import service as analytics

require_supervisor = require_role("admin", "supervisor")

router = APIRouter(prefix="/analytics", tags=["Analytics"])


def _get_course(db: Session, course_id: uuid.UUID) -> Course:
    course = db.get(Course, course_id)
    if course is None or course.archived_at is not None:
        raise HTTPException(
            status_code=404,
            detail={"code": "COURSE_NOT_FOUND", "message": "Course not found"},
        )
    return course


@router.get("/overview")
async def overview(
    current_user: User = Depends(require_supervisor),
    db: Session = Depends(get_db),
):
    """Institution-level overview (aggregated, no student identity)."""
    return analytics.institution_overview(db)


@router.get("/courses/{course_id}")
async def course_view(
    course_id: uuid.UUID,
    current_user: User = Depends(require_supervisor),
    db: Session = Depends(get_db),
):
    """Course-level analytics with explainable advisory indicators."""
    _get_course(db, course_id)
    return analytics.course_analytics(db, course_id)


@router.get("/courses")
async def course_comparison(
    current_user: User = Depends(require_supervisor),
    db: Session = Depends(get_db),
):
    """Historical comparison across courses."""
    return {"courses": analytics.course_comparison(db)}


@router.get("/courses/{course_id}/students-needing-support")
async def needing_support(
    course_id: uuid.UUID,
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_supervisor),
    db: Session = Depends(get_db),
):
    """Students who may need academic support — advisory, evidence-backed."""
    _get_course(db, course_id)
    students = analytics.students_needing_support(db, course_id, limit)
    return {"course_id": str(course_id), "students": students}


@router.get("/students/{user_id}/trend")
async def student_trend(
    user_id: uuid.UUID,
    course_id: Optional[uuid.UUID] = Query(None),
    current_user: User = Depends(require_supervisor),
    db: Session = Depends(get_db),
):
    """Progress trend for one student (per-attempt series + mastery estimate)."""
    user = db.get(User, user_id)
    if user is None or user.archived_at is not None:
        raise HTTPException(
            status_code=404,
            detail={"code": "USER_NOT_FOUND", "message": "User not found"},
        )
    return analytics.student_progress_trend(db, user_id, course_id)
