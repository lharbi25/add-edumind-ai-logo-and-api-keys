"""Student learning loop API: courses, summaries, mock exams, grading, progress.

Routes follow spec §6.5:
  POST /learning/summarize           — structured, source-grounded summary
  POST /learning/mock-exams          — blueprint-driven generation
  GET  /learning/mock-exams/{id}    — exam content without the answer key
  POST /learning/mock-exams/{id}/grade — submit answers, deterministic grading
  GET  /learning/progress            — mastery, weaknesses, recommendation
  GET  /learning/courses             — course picker for the student
  GET  /learning/attempts            — the student's own attempts only

Isolation: every route requires an authenticated user; attempts and progress
are scoped to `current_user.id`, so a student can never read another
student's data. Teachers/admins may read a user's progress via `user_id`.
"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.auth import get_current_user, require_student
from backend.db import get_db
from backend.models import MockAttempt, MockExam, User
from backend.schemas import (
    CourseSummaryRead,
    MockAttemptRead,
    MockAttemptSubmit,
    MockExamGenerateRequest,
    MockExamRead,
    ProgressRead,
)
from backend.services.learning import (
    LearningError,
    build_course_summary,
    build_progress,
    generate_mock_exam,
    grade_answers,
    list_courses_for_student,
)

router = APIRouter(prefix="/learning", tags=["Learning"])


def _to_mock_read(mock: MockExam, hide_answers: bool = True) -> dict:
    """Public representation of a mock exam; the answer key is never sent."""
    questions = []
    for q in mock.questions_json or []:
        questions.append(
            {
                "id": q.get("id"),
                "type": q.get("type"),
                "text": q.get("text"),
                "options": q.get("options") if q.get("type") == "mcq" else None,
                "weight": q.get("weight", 1),
                "concept": q.get("concept"),
                "source": q.get("source"),
            }
        )
    return {
        "id": mock.id,
        "course_id": mock.course_id,
        "title": mock.title,
        "blueprint": mock.blueprint,
        "questions": questions,
        "created_at": mock.created_at,
    }


@router.get("/courses")
async def list_courses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List courses with their document counts (course picker)."""
    return list_courses_for_student(db, current_user)


@router.post("/summarize", response_model=CourseSummaryRead)
async def summarize_course(
    request: Request,
    payload: dict,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    """Produce a structured summary of a course, grounded in its documents."""
    course_code = (payload or {}).get("course_code") or ""
    if not course_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "VALIDATION_ERROR",
                "message": "course_code is required",
            },
        )
    try:
        summary = build_course_summary(db, course_code)
    except LearningError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc

    log_audit(
        db,
        current_user,
        "COURSE_SUMMARY_GENERATED",
        "course",
        uuid.UUID(summary["course_id"]),
        {
            "course_code": course_code,
            "sources": summary["sources"],
            "concepts": len(summary["key_concepts"]),
        },
    )
    db.commit()
    return summary


@router.post("/mock-exams", response_model=MockExamRead, status_code=status.HTTP_201_CREATED)
async def create_mock_exam(
    request: Request,
    payload: MockExamGenerateRequest,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    """Generate a mock exam for a course from the past-exam bank."""
    try:
        mock = generate_mock_exam(
            db,
            payload.course_code,
            payload.question_count,
            created_by=current_user.id,
        )
    except LearningError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc

    log_audit(
        db,
        current_user,
        "MOCK_EXAM_GENERATED",
        "mock_exam",
        mock.id,
        {"course_code": payload.course_code, "blueprint": mock.blueprint},
    )
    db.commit()
    db.refresh(mock)
    return _to_mock_read(mock)


@router.get("/mock-exams/{mock_exam_id}", response_model=MockExamRead)
async def get_mock_exam(
    mock_exam_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return one mock exam (questions without the answer key)."""
    mock = db.get(MockExam, mock_exam_id)
    if mock is None or mock.archived_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "MOCK_EXAM_NOT_FOUND",
                "message": "Mock exam not found",
            },
        )
    return _to_mock_read(mock)


@router.post(
    "/mock-exams/{mock_exam_id}/grade",
    response_model=MockAttemptRead,
    status_code=status.HTTP_201_CREATED,
)
async def submit_and_grade(
    request: Request,
    mock_exam_id: uuid.UUID,
    payload: MockAttemptSubmit,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    """Submit answers for a mock exam; grading is deterministic."""
    try:
        attempt = grade_answers(db, mock_exam_id, current_user, payload.answers)
    except LearningError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc

    log_audit(
        db,
        current_user,
        "MOCK_ATTEMPT_GRADED",
        "mock_attempt",
        attempt.id,
        {
            "mock_exam_id": str(mock_exam_id),
            "score": attempt.score,
            "max_score": attempt.max_score,
            "weaknesses": list(attempt.weaknesses or []),
        },
    )
    db.commit()
    db.refresh(attempt)
    return {
        "id": attempt.id,
        "mock_exam_id": attempt.mock_exam_id,
        "user_id": attempt.user_id,
        "score": attempt.score,
        "max_score": attempt.max_score,
        "feedback": attempt.feedback_json,
        "weaknesses": list(attempt.weaknesses or []),
        "recommendation": attempt.recommendation,
        "created_at": attempt.created_at,
    }


@router.get("/attempts")
async def list_my_attempts(
    limit: int = 20,
    offset: int = 0,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    """List the current student's own attempts only (data isolation)."""
    query = db.query(MockAttempt).filter(MockAttempt.user_id == current_user.id)
    total = query.count()
    attempts = (
        query.order_by(MockAttempt.created_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )
    return {
        "total": total,
        "items": [
            {
                "id": str(a.id),
                "mock_exam_id": str(a.mock_exam_id),
                "score": a.score,
                "max_score": a.max_score,
                "weaknesses": list(a.weaknesses or []),
                "recommendation": a.recommendation,
                "created_at": a.created_at.isoformat(),
            }
            for a in attempts
        ],
    }


@router.get("/progress", response_model=ProgressRead)
async def get_progress(
    user_id: Optional[uuid.UUID] = None,
    course_code: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Progress analysis: mastery, weaknesses, recommendation.

    A student sees only their own progress; a teacher/admin may request
    another user's progress through `user_id` (teaching oversight).
    """
    target = current_user
    if user_id is not None and user_id != current_user.id:
        if current_user.role not in ("teacher", "admin"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "FORBIDDEN",
                    "message": "Students may only view their own progress",
                },
            )
        target = db.get(User, user_id)
        if target is None or target.archived_at is not None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "USER_NOT_FOUND", "message": "User not found"},
            )

    try:
        return build_progress(db, target, course_code)
    except LearningError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc
