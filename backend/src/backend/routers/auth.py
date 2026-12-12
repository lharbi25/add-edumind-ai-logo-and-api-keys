"""Authentication endpoints."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.audit import log_audit, get_client_ip
from backend.auth import (
    create_access_token,
    get_current_user,
    require_admin,
    verify_password,
)
from backend.db import get_db
from backend.models import User
from backend.schemas import LoginRequest, Token, UserMe

router = APIRouter(prefix="/auth", tags=["Authentication"])


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str


@router.post("/login", response_model=Token)
def login(
    request: Request,
    credentials: LoginRequest,
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.email == credentials.email).first()
    if not user or user.archived_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTH_REQUIRED", "message": "Invalid credentials"},
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not verify_password(credentials.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTH_REQUIRED", "message": "Invalid credentials"},
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(str(user.id), user.role)

    payload = {
        "email": user.email,
        "role": user.role,
        "client_ip": get_client_ip(request),
    }
    log_audit(db, user, "LOGIN", "user", user.id, payload)
    db.commit()

    return Token(access_token=token)


@router.get("/me", response_model=UserMe)
def read_users_me(current_user: User = Depends(get_current_user)):
    return current_user
