"""Audit log read API — append-only journal, no update or delete routes.

Admin-only, paginated, with optional filters by action, entity and actor.
The audit log is written by every business route; this is the read side the
demo's final segment needs (AC-T3).
"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.auth import require_admin
from backend.db import get_db
from backend.models import AuditLog, User
from backend.schemas import AuditLogList

router = APIRouter(prefix="/audit", tags=["Audit"])


@router.get("", response_model=AuditLogList)
async def list_audit(
    action: Optional[str] = Query(None),
    entity: Optional[str] = Query(None),
    actor_id: Optional[uuid.UUID] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """List audit entries, most recent first.

    Read-only by design: no POST/PATCH/DELETE route exists for `audit_log`,
    so the journal is append-only from the API surface (R-10.5).
    """
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action == action)
    if entity:
        query = query.filter(AuditLog.entity == entity)
    if actor_id:
        query = query.filter(AuditLog.actor_id == actor_id)

    total = query.count()
    entries = (
        query.order_by(AuditLog.created_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )
    return {"total": total, "items": entries}


@router.get("/actions")
async def list_actions(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Distinct action names for the audit viewer filter dropdown."""
    rows = db.query(AuditLog.action).distinct().order_by(AuditLog.action).all()
    return {"actions": [r[0] for r in rows]}
