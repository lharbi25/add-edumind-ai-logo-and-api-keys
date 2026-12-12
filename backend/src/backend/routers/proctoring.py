"""Proctoring API: sessions, incident queue, human review, session reports.

Design rules (spec §6.7 and §10):
  * `GET /proctoring/incidents` — review queue with type, severity,
    confidence, clip_ref, seat_label; no student identity anywhere.
  * `PATCH /proctoring/incidents/{id}` — the ONLY decision route: a human
    records `confirmed` or `dismissed` with a mandatory comment. No route can
    sanction, grade or disqualify a student (AC-P3).
  * `GET /proctoring/reports/{exam_id}` — aggregate report by indicator type
    and room, without PII.
  * `POST /proctoring/sessions` — open a session with consent and retention.
  * `POST /proctoring/purge` — retention enforcement (7-day fragments).

Access: review routes are admin/teacher only. Students have no proctoring
write access at all (R-10.3).
"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.auth import require_teacher
from backend.db import get_db
from backend.models import User
from backend.schemas import (
    IncidentReviewDecision,
    ProctoringSessionCreate,
)
from backend.services.proctoring import (
    ALLOWED_INDICATOR_TYPES,
    ProctoringError,
    build_session_report,
    create_session,
    get_incident,
    list_incidents,
    list_sessions,
    purge_expired_fragments,
    review_incident,
)

router = APIRouter(prefix="/proctoring", tags=["Proctoring"])


@router.get("/incidents")
async def get_incidents(
    exam_id: Optional[uuid.UUID] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    session_id: Optional[uuid.UUID] = Query(None),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """List the incident review queue (no student identity)."""
    if status_filter and status_filter not in ("pending", "confirmed", "dismissed"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "VALIDATION_ERROR",
                "message": "status must be pending, confirmed or dismissed",
            },
        )
    return list_incidents(
        db,
        exam_id=exam_id,
        status_filter=status_filter,
        session_id=session_id,
        limit=limit,
        offset=offset,
    )


@router.get("/incidents/{incident_id}")
async def get_incident_detail(
    incident_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Return one incident for the review console (no student identity)."""
    try:
        return get_incident(db, incident_id)
    except ProctoringError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc


@router.patch("/incidents/{incident_id}")
async def decide_incident(
    request: Request,
    incident_id: uuid.UUID,
    payload: IncidentReviewDecision,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Record the human decision on an incident (confirm or dismiss).

    The decision, reviewer and timestamp are persisted and traced in the
    append-only audit log. No other transition exists and no route can
    produce a sanction or an automatic verdict.
    """
    try:
        incident = review_incident(
            db, incident_id, current_user, payload.decision, payload.comment
        )
    except ProctoringError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc

    log_audit(
        db,
        current_user,
        "INCIDENT_REVIEWED",
        "proctoring_incident",
        incident.id,
        {
            "decision": payload.decision,
            "comment": payload.comment,
            "incident_type": incident.type,
            "seat_label": incident.seat_label,
            "reviewer_id": str(current_user.id),
        },
    )
    db.commit()
    db.refresh(incident)
    return get_incident(db, incident_id)


@router.get("/sessions")
async def get_sessions(
    exam_id: Optional[uuid.UUID] = Query(None),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """List proctoring sessions with retention metadata."""
    return list_sessions(db, exam_id=exam_id)


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
async def open_session(
    request: Request,
    payload: ProctoringSessionCreate,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Open a proctoring session with recorded consent and retention."""
    if not payload.consent_recorded:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "CONSENT_REQUIRED",
                "message": "Student consent must be recorded before opening a session",
            },
        )
    try:
        session = create_session(
            db,
            payload.exam_id,
            payload.room_id,
            payload.source,
            payload.retention_days,
        )
    except ProctoringError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc

    log_audit(
        db,
        current_user,
        "PROCTORING_SESSION_OPENED",
        "proctoring_session",
        session.id,
        {
            "exam_id": str(payload.exam_id),
            "room_id": str(payload.room_id),
            "source": payload.source,
            "retention_days": payload.retention_days,
            "consent_recorded": True,
        },
    )
    db.commit()
    db.refresh(session)
    return {
        "id": str(session.id),
        "exam_id": str(session.exam_id),
        "room_id": str(session.room_id),
        "source": session.source,
        "retention_until": session.retention_until.isoformat(),
        "started_at": session.started_at.isoformat() if session.started_at else None,
    }


@router.get("/reports/{exam_id}")
async def session_report(
    exam_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Aggregate incident report by type and room — no PII."""
    try:
        return build_session_report(db, exam_id)
    except ProctoringError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc


@router.post("/purge")
async def purge_fragments(
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Purge proctoring fragments past their retention window (§10.4)."""
    result = purge_expired_fragments(db)
    log_audit(
        db,
        current_user,
        "PROCTORING_FRAGMENTS_PURGED",
        "proctoring_session",
        None,
        result,
    )
    db.commit()
    return {"purged": result}


@router.get("/signals")
async def allowed_signals(
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Expose the only non-biometric indicator types the platform accepts."""
    return {"allowed_types": sorted(ALLOWED_INDICATOR_TYPES)}
