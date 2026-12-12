"""Security regression tests for the M9 hardening pass.

Covers: dead dependencies module, configurable CORS origins, one-time
WebSocket tickets (replacing JWT-in-query-string), SECRET_KEY production
guard, and DATABASE_URL/docker-compose port consistency.
"""
import logging
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.config import (
    INSECURE_DEFAULT_SECRET,
    Settings,
    settings,
    validate_secret_key,
)
from backend.db import SessionLocal
from backend.main import app
from backend.models import AuditLog, User
from backend.routers.video import _ws_tickets, _WS_TICKET_TTL_SECONDS

client = TestClient(app)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _login(email: str, password: str) -> dict:
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def teacher_headers():
    return _login("teacher@edumind.demo", "demo-teacher-48")


@pytest.fixture
def admin_headers():
    return _login("admin@edumind.demo", "demo-admin-48")


@pytest.fixture
def student_headers():
    return _login("student@edumind.demo", "demo-student-48")


def _connect(url: str):
    """Enter a websocket context, asserting the server refuses it."""
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(url):
            pass


# --- 1. Previously dead module (NameError on import) -----------------------


def test_dependencies_module_imports_and_audits():
    """backend.dependencies must be importable and its AuditWriter usable."""
    from backend.dependencies import AuditWriter  # noqa: WPS433 - regression

    db = SessionLocal()
    try:
        teacher = db.query(User).filter_by(email="teacher@edumind.demo").one()
        writer = AuditWriter(db, actor=teacher, request=None)
        entry = writer.write(
            action="test.dependencies",
            entity="security",
            entity_id=None,
            payload={"probe": True},
        )
        db.commit()
        assert entry.actor_id == teacher.id
        row = (
            db.query(AuditLog)
            .filter(AuditLog.action == "test.dependencies")
            .one()
        )
        assert row.payload["probe"] is True
        db.query(AuditLog).filter(AuditLog.action == "test.dependencies").delete()
        db.commit()
    finally:
        db.close()


# --- 2. CORS: configurable, not single-origin -------------------------------


def test_cors_origins_parse_multiple_deduplicated():
    config = Settings(
        cors_origins="http://a.example, http://b.example ,http://a.example,"
    )
    assert config.cors_origin_list == ["http://a.example", "http://b.example"]


def test_cors_default_is_dev_server():
    assert settings.cors_origin_list  # never empty


def test_cors_preflight_allows_configured_origin():
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:4200",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert (
        response.headers["access-control-allow-origin"] == "http://localhost:4200"
    )


def test_cors_does_not_allow_unknown_origin():
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.headers.get("access-control-allow-origin") != (
        "http://evil.example"
    )


# --- 3. WebSocket one-time tickets ------------------------------------------


def test_ws_ticket_requires_authentication():
    response = client.post("/api/v1/proctoring/video/ws-ticket")
    assert response.status_code == 401


def test_ws_ticket_is_single_use(teacher_headers):
    first = client.post(
        "/api/v1/proctoring/video/ws-ticket", headers=teacher_headers
    )
    assert first.status_code == 200
    ticket = first.json()["ticket"]
    with client.websocket_connect(
        f"/api/v1/proctoring/video/ws/alerts?ticket={ticket}"
    ) as websocket:
        assert websocket.receive_json()["type"] == "connected"
    # A replayed ticket (e.g. from an access log) must not authenticate.
    _connect(f"/api/v1/proctoring/video/ws/alerts?ticket={ticket}")
    assert ticket not in _ws_tickets


def test_ws_ticket_expired_is_rejected(teacher_headers):
    response = client.post(
        "/api/v1/proctoring/video/ws-ticket", headers=teacher_headers
    )
    ticket = response.json()["ticket"]
    user_id, _ = _ws_tickets[ticket]
    # Force-expire the issued ticket.
    _ws_tickets[ticket] = (user_id, 0.0)
    _connect(f"/api/v1/proctoring/video/ws/alerts?ticket={ticket}")


def test_ws_rejects_missing_credentials():
    _connect("/api/v1/proctoring/video/ws/alerts")


def test_ws_no_longer_accepts_jwt_in_query_string(teacher_headers):
    """Regression: the 8-hour JWT must not travel in the URL anymore."""
    token = teacher_headers["Authorization"].split()[1]
    _connect(f"/api/v1/proctoring/video/ws/alerts?token={token}")


def test_ws_accepts_authorization_header(teacher_headers):
    token = teacher_headers["Authorization"].split()[1]
    with client.websocket_connect(
        "/api/v1/proctoring/video/ws/alerts",
        headers={"Authorization": f"Bearer {token}"},
    ) as websocket:
        assert websocket.receive_json()["type"] == "connected"


def test_ws_rejects_student_ticket(student_headers):
    response = client.post(
        "/api/v1/proctoring/video/ws-ticket", headers=student_headers
    )
    assert response.status_code == 403
    _connect("/api/v1/proctoring/video/ws/alerts?ticket=forged")


def test_ws_ticket_ttl_is_short():
    assert _WS_TICKET_TTL_SECONDS <= 60


# --- 4. SECRET_KEY hardening ------------------------------------------------


def test_default_secret_refused_in_production(monkeypatch):
    monkeypatch.setattr(settings, "secret_key", INSECURE_DEFAULT_SECRET)
    monkeypatch.setattr(settings, "environment", "production")
    with pytest.raises(RuntimeError):
        validate_secret_key()


def test_custom_secret_accepted_in_production(monkeypatch):
    monkeypatch.setattr(settings, "secret_key", "s" * 48)
    monkeypatch.setattr(settings, "environment", "production")
    validate_secret_key()  # no raise


def test_default_secret_only_warns_in_development(monkeypatch, caplog):
    monkeypatch.setattr(settings, "secret_key", INSECURE_DEFAULT_SECRET)
    monkeypatch.setattr(settings, "environment", "development")
    with caplog.at_level(logging.WARNING, logger="edumind.security"):
        validate_secret_key()
    assert any("SECRET_KEY" in r.message for r in caplog.records)


# --- 5. DATABASE_URL / docker-compose port consistency ----------------------


def test_env_example_database_port_matches_compose_host_port():
    env_example = (REPO_ROOT / "backend" / ".env.example").read_text()
    compose = (REPO_ROOT / "database" / "docker-compose.yml").read_text()
    match = re.search(
        r"DATABASE_URL=postgresql\+psycopg://[^@]+@[^:/]+:(\d+)/", env_example
    )
    assert match, "DATABASE_URL in .env.example must document a host port"
    assert f'"{match.group(1)}:5432"' in compose, (
        ".env.example port must match the host port published by "
        "database/docker-compose.yml"
    )


def test_sandbox_secret_key_is_not_the_default():
    assert settings.secret_key != INSECURE_DEFAULT_SECRET, (
        "The local .env must carry a generated key, not the shipped default"
    )
