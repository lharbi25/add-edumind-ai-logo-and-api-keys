"""User management endpoints (admin only in the prototype)."""
import uuid
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.auth import get_password_hash, require_admin
from backend.db import get_db
from backend.models import User
from backend.schemas import UserRead, UserCreate, UserUpdateRole

router = APIRouter(prefix="/users", tags=["Users"])

ALLOWED_ROLES = {"admin", "teacher", "student", "supervisor"}


def _get_user(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "message": "User not found"},
        )
    return user


def _assert_not_self(current_user: User, user: User, action: str) -> None:
    """Forbid admins from locking themselves out (self-archive/self-demotion)."""
    if current_user.id == user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "SELF_CHANGE_FORBIDDEN",
                "message": f"An administrator cannot {action} their own account",
            },
        )


@router.get("", response_model=List[UserRead])
def list_users(
    include_archived: bool = Query(False),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(User)
    if not include_archived:
        query = query.filter(User.archived_at.is_(None))
    return query.order_by(User.role, User.email).all()


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    request: Request,
    payload: UserCreate,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Create a user with a bcrypt-hashed password (admin only)."""
    if payload.role not in ALLOWED_ROLES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "ROLE_NOT_ALLOWED",
                "message": f"Role must be one of {sorted(ALLOWED_ROLES)}",
            },
        )
    if db.query(User).filter(User.email == payload.email).first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "USER_ALREADY_EXISTS",
                "message": "A user with this email already exists",
            },
        )
    user = User(
        email=payload.email,
        full_name=payload.full_name,
        role=payload.role,
        group_label=payload.group_label,
        password_hash=get_password_hash(payload.password),
    )
    db.add(user)
    db.flush()
    log_audit(
        db,
        current_user,
        "users.create",
        "user",
        user.id,
        {"email": str(user.email), "role": user.role},
    )
    db.commit()
    db.refresh(user)
    return user


@router.patch("/{user_id}/role", response_model=UserRead)
def change_role(
    request: Request,
    user_id: uuid.UUID,
    payload: UserUpdateRole,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if payload.role not in ALLOWED_ROLES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "ROLE_NOT_ALLOWED",
                "message": f"Role must be one of {sorted(ALLOWED_ROLES)}",
            },
        )
    user = _get_user(db, user_id)
    _assert_not_self(current_user, user, "change the role of")
    previous_role = user.role
    user.role = payload.role
    log_audit(
        db,
        current_user,
        "users.change_role",
        "user",
        user.id,
        {"from": previous_role, "to": payload.role},
    )
    db.commit()
    db.refresh(user)
    return user


@router.post("/{user_id}/archive", response_model=UserRead)
def archive_user(
    request: Request,
    user_id: uuid.UUID,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Soft-archive: hides the user and immediately blocks their tokens."""
    user = _get_user(db, user_id)
    _assert_not_self(current_user, user, "archive")
    if user.archived_at is None:
        user.archived_at = datetime.now(timezone.utc)
        log_audit(
            db, current_user, "users.archive", "user", user.id, {"email": str(user.email)}
        )
        db.commit()
    db.refresh(user)
    return user


@router.post("/{user_id}/restore", response_model=UserRead)
def restore_user(
    request: Request,
    user_id: uuid.UUID,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = _get_user(db, user_id)
    if user.archived_at is not None:
        user.archived_at = None
        log_audit(
            db, current_user, "users.restore", "user", user.id, {"email": str(user.email)}
        )
        db.commit()
    db.refresh(user)
    return user
