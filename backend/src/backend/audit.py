"""Append-only audit logging."""
from typing import Optional
import uuid

from fastapi import Request
from sqlalchemy.orm import Session

from backend.models import AuditLog, User


def log_audit(
    db: Session,
    actor: Optional[User],
    action: str,
    entity: str,
    entity_id: Optional[uuid.UUID],
    payload: dict,
) -> AuditLog:
    """Write a single immutable audit row."""
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        action=action,
        entity=entity,
        entity_id=entity_id,
        payload=payload,
    )
    db.add(entry)
    db.flush()
    return entry


def get_client_ip(request: Optional[Request]) -> Optional[str]:
    if request is None:
        return None
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None
