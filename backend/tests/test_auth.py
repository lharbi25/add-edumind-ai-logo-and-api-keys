"""Acceptance tests for authentication and RBAC (Block 0)."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import SessionLocal
from backend.main import app
from backend.models import User

client = TestClient(app)


def get_db_session() -> Session:
    db = SessionLocal()
    try:
        return db
    finally:
        db.close()


@pytest.fixture
def admin_token():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@edumind.demo", "password": "demo-admin-48"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


@pytest.fixture
def student_token():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "student@edumind.demo", "password": "demo-student-48"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def test_login_returns_token_and_role():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "teacher@edumind.demo", "password": "demo-teacher-48"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_login_invalid_credentials():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@edumind.demo", "password": "wrong-password"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"


def test_token_expiry_is_8_hours(admin_token):
    from jose import jwt
    from backend.config import settings

    payload = jwt.decode(
        admin_token, settings.secret_key, algorithms=[settings.algorithm]
    )
    assert payload["exp"] - payload["iat"] == 8 * 60 * 60


def test_password_is_hashed_not_plaintext():
    db = get_db_session()
    user = db.query(User).filter(User.email == "admin@edumind.demo").first()
    assert user is not None
    assert not user.password_hash.startswith("demo-")
    assert user.password_hash.startswith("$2b$") or user.password_hash.startswith("$argon2")
    db.close()


def test_missing_token_returns_auth_required():
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"


def test_student_cannot_access_admin_users(student_token):
    response = client.get(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_admin_can_list_users(admin_token):
    response = client.get(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 12
    roles = {u["role"] for u in data}
    assert "admin" in roles
    assert "teacher" in roles
    assert "student" in roles


def test_all_demo_accounts_authenticate():
    accounts = [
        ("admin@edumind.demo", "demo-admin-48", "admin"),
        ("teacher@edumind.demo", "demo-teacher-48", "teacher"),
        ("student@edumind.demo", "demo-student-48", "student"),
    ]
    for email, password, expected_role in accounts:
        response = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        assert response.status_code == 200, f"Login failed for {email}"
        me = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {response.json()['access_token']}"},
        )
        assert me.status_code == 200
        assert me.json()["role"] == expected_role


def test_invalid_token_format_returns_auth_required():
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "not-a-valid-token"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"


def test_expired_token_is_rejected():
    from datetime import datetime, timedelta, timezone
    from jose import jwt
    from backend.config import settings

    expired = jwt.encode(
        {
            "sub": "00000000-0000-0000-0000-000000000000",
            "role": "admin",
            "exp": datetime.now(timezone.utc) - timedelta(seconds=1),
            "iat": datetime.now(timezone.utc) - timedelta(hours=1),
        },
        settings.secret_key,
        algorithm=settings.algorithm,
    )
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired}"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"


def test_teacher_cannot_list_users():
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "teacher@edumind.demo", "password": "demo-teacher-48"},
    )
    token = login.json()["access_token"]
    response = client.get(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
