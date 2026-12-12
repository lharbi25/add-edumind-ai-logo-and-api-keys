"""Shared FastAPI dependencies."""
from typing import Optional

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from backend.audit import log_audit, get_client_ip
from backend.auth import get_current_user
from backend.db import get_db
from backend.models import User


def get_db_session(db: Session = Depends(get_db)) -> Session:
    return db


def get_current_user_session(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> tuple[User, Session]:
    return current_user, db


class AuditWriter:
    """Helper dependency to append audit rows from endpoint code."""

    def __init__(self, db: Session, actor: Optional[User] = None, request: Optional[Request] = None):
        self.db = db
        self.actor = actor
        self.request = request

    def write(
        self,
        action: str,
        entity: str,
        entity_id,
        payload: dict,
    ):
        enriched = dict(payload)
        if self.request:
            ip = get_client_ip(self.request)
            if ip:
                enriched["client_ip"] = ip
        return log_audit(
            self.db,
            self.actor,
            action,
            entity,
            entity_id,
            enriched,
        )


def get_audit_writer(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuditWriter:
    return AuditWriter(db, actor=current_user, request=request)
