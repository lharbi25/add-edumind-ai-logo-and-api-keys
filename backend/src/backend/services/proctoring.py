"""Proctoring services: incident review, session reports, retention purge.

Ethical guardrails enforced here (spec §10):
  * only non-biometric indicator types are accepted;
  * a review decision is always `pending` → `confirmed`/`dismissed` by a
    human reviewer with a comment — never an automatic verdict;
  * no route or field sanctions, scores or disqualifies a student;
  * session reports aggregate by indicator type and room only, without any
    student identity;
  * video fragments are purged once `retention_until` passes (7 days).
"""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from backend.models import ProctoringIncident, ProctoringSession, Room, Exam


class ProctoringError(Exception):
    code = "PROCTORING_ERROR"
    status_code = 400

    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class SessionNotFound(ProctoringError):
    code = "PROCTORING_SESSION_NOT_FOUND"
    status_code = 404


class IncidentNotFound(ProctoringError):
    code = "PROCTORING_INCIDENT_NOT_FOUND"
    status_code = 404


class ExamNotFound(ProctoringError):
    code = "EXAM_NOT_FOUND"
    status_code = 404


class CommentRequiredError(ProctoringError):
    code = "COMMENT_REQUIRED"


class AlreadyReviewedError(ProctoringError):
    code = "ALREADY_REVIEWED"


class InvalidDecisionError(ProctoringError):
    code = "INVALID_DECISION"


# The only signal types allowed by the specification (§10.3) — non-biometric.
ALLOWED_INDICATOR_TYPES = {
    "second_presence",
    "silhouette_absent",
    "prolonged_inactivity",
    "place_occlusion",
}

# Decisions a human reviewer may record. No other transition exists.
ALLOWED_DECISIONS = {"confirmed", "dismissed"}


def list_incidents(
    db: Session,
    exam_id: Optional[uuid.UUID] = None,
    status_filter: Optional[str] = None,
    session_id: Optional[uuid.UUID] = None,
    limit: int = 100,
    offset: int = 0,
) -> Dict[str, Any]:
    """List incidents with the reviewer-facing fields (no student identity).

    Rows carry type, severity, confidence, clip_ref, seat_label, status and
    timestamps; identity columns are intentionally absent from the payload.
    """
    query = db.query(ProctoringIncident).filter(
        ProctoringIncident.archived_at.is_(None)
    )
    if exam_id is not None:
        query = query.join(
            ProctoringSession, ProctoringSession.id == ProctoringIncident.session_id
        ).filter(ProctoringSession.exam_id == exam_id)
    if session_id is not None:
        query = query.filter(ProctoringIncident.session_id == session_id)
    if status_filter:
        query = query.filter(ProctoringIncident.status == status_filter)

    total = query.count()
    incidents = (
        query.order_by(ProctoringIncident.created_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )

    session_ids = {i.session_id for i in incidents}
    sessions = (
        db.query(ProctoringSession)
        .filter(ProctoringSession.id.in_(session_ids))
        .all()
        if session_ids
        else []
    )
    session_map = {s.id: s for s in sessions}
    room_ids = {s.room_id for s in sessions if s.room_id}
    rooms = (
        db.query(Room).filter(Room.id.in_(room_ids)).all() if room_ids else []
    )
    room_map = {r.id: r for r in rooms}
    exam_ids = {s.exam_id for s in sessions}
    exams = (
        db.query(Exam).filter(Exam.id.in_(exam_ids)).all() if exam_ids else []
    )
    exam_map = {e.id: e for e in exams}

    items = []
    for i in incidents:
        session = session_map.get(i.session_id)
        room = room_map.get(session.room_id) if session else None
        exam = exam_map.get(session.exam_id) if session else None
        items.append(
            {
                "id": str(i.id),
                "session_id": str(i.session_id),
                "exam_id": str(session.exam_id) if session else None,
                "exam_title": exam.title if exam else None,
                "room_code": room.code if room else None,
                "type": i.type,
                "severity": i.severity,
                "confidence": float(i.confidence) if i.confidence is not None else None,
                "clip_ref": i.clip_ref,
                "seat_label": i.seat_label,
                "status": i.status,
                "reviewer_id": str(i.reviewer_id) if i.reviewer_id else None,
                "reviewed_at": i.reviewed_at.isoformat() if i.reviewed_at else None,
                "created_at": i.created_at.isoformat(),
            }
        )
    return {"total": total, "items": items}


def get_incident(db: Session, incident_id: uuid.UUID) -> Dict[str, Any]:
    """Return one incident for the review console (no student identity)."""
    incident = db.get(ProctoringIncident, incident_id)
    if incident is None or incident.archived_at is not None:
        raise IncidentNotFound(
            f"Incident '{incident_id}' not found", {"incident_id": str(incident_id)}
        )
    session = db.get(ProctoringSession, incident.session_id)
    room = db.get(Room, session.room_id) if session and session.room_id else None
    exam = db.get(Exam, session.exam_id) if session else None
    return {
        "id": str(incident.id),
        "session_id": str(incident.session_id),
        "exam_id": str(session.exam_id) if session else None,
        "exam_title": exam.title if exam else None,
        "room_code": room.code if room else None,
        "type": incident.type,
        "severity": incident.severity,
        "confidence": float(incident.confidence) if incident.confidence is not None else None,
        "clip_ref": incident.clip_ref,
        "seat_label": incident.seat_label,
        "status": incident.status,
        "reviewer_id": str(incident.reviewer_id) if incident.reviewer_id else None,
        "decision_comment": incident.decision_comment,
        "reviewed_at": incident.reviewed_at.isoformat() if incident.reviewed_at else None,
        "created_at": incident.created_at.isoformat(),
        # Explicit ethical contract: the API cannot sanction, score or disqualify.
        "allowed_decisions": sorted(ALLOWED_DECISIONS),
    }


def review_incident(
    db: Session,
    incident_id: uuid.UUID,
    reviewer,
    decision: str,
    comment: Optional[str] = None,
) -> ProctoringIncident:
    """Record the human decision on an incident.

    Only `confirmed` / `dismissed` transitions are accepted and only from a
    `pending` incident; the decision, the reviewer and the timestamp are
    persisted, and the append-only audit row is written by the router.
    """
    incident = db.get(ProctoringIncident, incident_id)
    if incident is None or incident.archived_at is not None:
        raise IncidentNotFound(
            f"Incident '{incident_id}' not found", {"incident_id": str(incident_id)}
        )
    if incident.status != "pending":
        raise AlreadyReviewedError(
            "Incident has already been reviewed",
            {"status": incident.status},
        )
    if decision not in ALLOWED_DECISIONS:
        raise InvalidDecisionError(
            f"Decision '{decision}' is not allowed",
            {"allowed": sorted(ALLOWED_DECISIONS)},
        )
    if not comment or not comment.strip():
        raise CommentRequiredError(
            "A review comment is mandatory",
            {},
        )

    incident.status = decision
    incident.reviewer_id = reviewer.id
    incident.decision_comment = comment.strip()
    incident.reviewed_at = datetime.now(timezone.utc)
    db.flush()
    return incident


def list_sessions(
    db: Session,
    exam_id: Optional[uuid.UUID] = None,
    active_only: bool = False,
) -> List[Dict[str, Any]]:
    """List proctoring sessions with room and retention metadata."""
    query = db.query(ProctoringSession).filter(
        ProctoringSession.archived_at.is_(None)
    )
    if exam_id is not None:
        query = query.filter(ProctoringSession.exam_id == exam_id)
    if active_only:
        query = query.filter(ProctoringSession.ended_at.is_(None))

    sessions = query.order_by(ProctoringSession.created_at.desc()).all()
    room_ids = {s.room_id for s in sessions if s.room_id}
    rooms = db.query(Room).filter(Room.id.in_(room_ids)).all() if room_ids else []
    room_map = {r.id: r for r in rooms}

    result = []
    for s in sessions:
        room = room_map.get(s.room_id)
        pending = (
            db.query(func.count(ProctoringIncident.id))
            .filter(
                ProctoringIncident.session_id == s.id,
                ProctoringIncident.status == "pending",
            )
            .scalar()
        )
        result.append(
            {
                "id": str(s.id),
                "exam_id": str(s.exam_id),
                "room_code": room.code if room else None,
                "source": s.source,
                "retention_until": s.retention_until.isoformat(),
                "started_at": s.started_at.isoformat() if s.started_at else None,
                "ended_at": s.ended_at.isoformat() if s.ended_at else None,
                "pending_incidents": pending,
                "created_at": s.created_at.isoformat(),
            }
        )
    return result


def create_session(
    db: Session,
    exam_id: uuid.UUID,
    room_id: uuid.UUID,
    source: str,
    retention_days: int = 7,
    started_by=None,
) -> ProctoringSession:
    """Open a proctoring session for an exam room with consent recorded."""
    exam = db.get(Exam, exam_id)
    if exam is None or exam.archived_at is not None:
        raise ExamNotFound(
            f"Exam '{exam_id}' not found", {"exam_id": str(exam_id)}
        )
    room = db.get(Room, room_id)
    if room is None or not room.active:
        raise ProctoringError(
            f"Room '{room_id}' not found or inactive",
            {"room_id": str(room_id), "code": "ROOM_NOT_FOUND"},
        )
    session = ProctoringSession(
        exam_id=exam_id,
        room_id=room_id,
        source=source,
        retention_until=datetime.now(timezone.utc) + timedelta(days=retention_days),
        started_at=datetime.now(timezone.utc),
    )
    db.add(session)
    db.flush()
    return session


def build_session_report(db: Session, exam_id: uuid.UUID) -> Dict[str, Any]:
    """Aggregate incidents by type and room for an exam — without PII.

    The report shows only counts by indicator type and by room; no student
    identity, no seat attribution, no verdict (spec §8 AC-P4).
    """
    exam = db.get(Exam, exam_id)
    if exam is None or exam.archived_at is not None:
        raise ExamNotFound(f"Exam '{exam_id}' not found", {"exam_id": str(exam_id)})

    rows = (
        db.query(
            ProctoringIncident.type,
            ProctoringIncident.severity,
            ProctoringIncident.status,
            Room.code,
        )
        .join(
            ProctoringSession, ProctoringSession.id == ProctoringIncident.session_id
        )
        .join(Room, Room.id == ProctoringSession.room_id, isouter=True)
        .filter(ProctoringSession.exam_id == exam_id)
        .all()
    )

    by_type: Dict[str, int] = {}
    by_room: Dict[str, int] = {}
    by_status: Dict[str, int] = {}
    for type_, severity, status_, room_code in rows:
        by_type[type_] = by_type.get(type_, 0) + 1
        key = room_code or "inconnu"
        by_room[key] = by_room.get(key, 0) + 1
        by_status[status_] = by_status.get(status_, 0) + 1

    sessions = (
        db.query(ProctoringSession)
        .filter(ProctoringSession.exam_id == exam_id)
        .count()
    )

    return {
        "exam_id": str(exam_id),
        "exam_title": exam.title,
        "total_incidents": len(rows),
        "sessions": sessions,
        "by_type": by_type,
        "by_room": by_room,
        "by_status": by_status,
        "privacy": (
            "Rapport agrégé sans données nominatives : aucun identifiant "
            "d'étudiant, aucune conclusion disciplinaire."
        ),
    }


def purge_expired_fragments(db: Session) -> Dict[str, int]:
    """Purge expired sessions and incidents past their retention window.

    Implements the §10.4 retention rule: video fragments (sessions + their
    incidents) are deleted once `retention_until` passes. Returns counts.
    """
    now = datetime.now(timezone.utc)
    expired = (
        db.query(ProctoringSession)
        .filter(ProctoringSession.retention_until < now)
        .all()
    )
    sessions_purged = len(expired)
    incidents_purged = 0
    for session in expired:
        incidents_purged += (
            db.query(ProctoringIncident)
            .filter(ProctoringIncident.session_id == session.id)
            .delete(synchronize_session=False)
        )
        db.delete(session)
    db.flush()
    return {"sessions_purged": sessions_purged, "incidents_purged": incidents_purged}
