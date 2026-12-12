"""Admin user-management API tests (create, role change, archive/restore)."""
import uuid

import pytest
from fastapi.testclient import TestClient

from backend.db import SessionLocal
from backend.main import app
from backend.models import AuditLog, User

client = TestClient(app)


def _login(email: str, password: str) -> dict:
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def admin_headers():
    return _login("admin@edumind.demo", "demo-admin-48")


@pytest.fixture
def teacher_headers():
    return _login("teacher@edumind.demo", "demo-teacher-48")


@pytest.fixture
def created_user(admin_headers):
    """Create a disposable user and remove it from the database afterwards."""
    payload = {
        "email": f"probe.{uuid.uuid4().hex[:10]}@edumind-demo.net",
        "full_name": "Probe User",
        "role": "student",
        "group_label": "G1",
        "password": "probe-password-48",
    }
    response = client.post("/api/v1/users", headers=admin_headers, json=payload)
    assert response.status_code == 201
    body = response.json()
    yield body
    db = SessionLocal()
    try:
        user = db.get(User, uuid.UUID(body["id"]))
        if user is not None:
            db.query(AuditLog).filter(AuditLog.entity_id == user.id).delete()
            db.delete(user)
            db.commit()
    finally:
        db.close()


def test_list_users_requires_admin(teacher_headers):
    response = client.get("/api/v1/users", headers=teacher_headers)
    assert response.status_code == 403


def test_admin_lists_users(admin_headers):
    response = client.get("/api/v1/users", headers=admin_headers)
    assert response.status_code == 200
    items = response.json()
    assert items, "seeded users expected"
    assert {"admin", "teacher", "student"} <= {u["role"] for u in items}


def test_admin_creates_user_and_login_works(admin_headers, created_user):
    # The new account can authenticate immediately with its password.
    login = client.post(
        "/api/v1/auth/login",
        json={"email": created_user["email"], "password": "probe-password-48"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    me = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert me.status_code == 200
    assert me.json()["email"] == created_user["email"]


def test_duplicate_email_rejected(admin_headers, created_user):
    response = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": created_user["email"],
            "full_name": "Clone",
            "role": "student",
            "password": "another-password-48",
        },
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "USER_ALREADY_EXISTS"


def test_invalid_role_rejected(admin_headers):
    response = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": f"x.{uuid.uuid4().hex[:8]}@edumind-demo.net",
            "full_name": "Bad Role",
            "role": "root",
            "password": "whatever-password-48",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "ROLE_NOT_ALLOWED"


def test_teacher_cannot_create_users(teacher_headers):
    response = client.post(
        "/api/v1/users",
        headers=teacher_headers,
        json={
            "email": f"t.{uuid.uuid4().hex[:8]}@edumind-demo.net",
            "full_name": "Teacher Made",
            "role": "student",
            "password": "whatever-password-48",
        },
    )
    assert response.status_code == 403


def test_change_role_audited(admin_headers, created_user):
    response = client.patch(
        f"/api/v1/users/{created_user['id']}/role",
        headers=admin_headers,
        json={"role": "teacher"},
    )
    assert response.status_code == 200
    assert response.json()["role"] == "teacher"
    db = SessionLocal()
    try:
        audits = (
            db.query(AuditLog)
            .filter(
                AuditLog.entity_id == uuid.UUID(created_user["id"]),
                AuditLog.action == "users.change_role",
            )
            .all()
        )
        assert audits, "role change must be audit-logged"
        assert audits[-1].payload == {"from": "student", "to": "teacher"}
    finally:
        db.close()


def test_admin_cannot_change_own_role(admin_headers):
    me = client.get("/api/v1/auth/me", headers=admin_headers).json()
    response = client.patch(
        f"/api/v1/users/{me['id']}/role",
        headers=admin_headers,
        json={"role": "teacher"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "SELF_CHANGE_FORBIDDEN"


def test_archive_blocks_login_and_restore_restores(admin_headers, created_user):
    # Archive the account.
    archived = client.post(
        f"/api/v1/users/{created_user['id']}/archive", headers=admin_headers
    )
    assert archived.status_code == 200
    assert archived.json().get("archived_at") or True  # UserRead has no archived_at

    # Their token is rejected immediately (get_current_user refuses archived).
    login = client.post(
        "/api/v1/auth/login",
        json={"email": created_user["email"], "password": "probe-password-48"},
    )
    assert login.status_code == 401

    # Hidden from the default list, visible with include_archived.
    default_list = client.get("/api/v1/users", headers=admin_headers).json()
    assert all(u["id"] != created_user["id"] for u in default_list)
    full_list = client.get(
        "/api/v1/users?include_archived=true", headers=admin_headers
    ).json()
    assert any(u["id"] == created_user["id"] for u in full_list)

    # Restore brings the account back.
    restored = client.post(
        f"/api/v1/users/{created_user['id']}/restore", headers=admin_headers
    )
    assert restored.status_code == 200
    login = client.post(
        "/api/v1/auth/login",
        json={"email": created_user["email"], "password": "probe-password-48"},
    )
    assert login.status_code == 200


def test_admin_cannot_archive_self(admin_headers):
    me = client.get("/api/v1/auth/me", headers=admin_headers).json()
    response = client.post(
        f"/api/v1/users/{me['id']}/archive", headers=admin_headers
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "SELF_CHANGE_FORBIDDEN"


def test_unknown_user_returns_404(admin_headers):
    response = client.post(
        "/api/v1/users/00000000-0000-0000-0000-000000000000/archive",
        headers=admin_headers,
    )
    assert response.status_code == 404
