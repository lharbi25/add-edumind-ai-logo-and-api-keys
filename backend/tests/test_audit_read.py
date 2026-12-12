"""Acceptance tests for the audit log read API and append-only property."""
import pytest
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


@pytest.fixture
def admin_headers():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@edumind.demo", "password": "demo-admin-48"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def teacher_headers():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "teacher@edumind.demo", "password": "demo-teacher-48"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


class TestAuditRead:
    def test_audit_listed_most_recent_first(self, admin_headers):
        response = client.get("/api/v1/audit?limit=10", headers=admin_headers)
        assert response.status_code == 200
        body = response.json()
        assert body["total"] >= 1
        assert len(body["items"]) <= 10
        dates = [i["created_at"] for i in body["items"]]
        assert dates == sorted(dates, reverse=True)
        for item in body["items"]:
            assert item["action"]
            assert item["entity"]
            assert item["payload"] is not None

    def test_filter_by_action(self, admin_headers):
        response = client.get("/api/v1/audit?action=SEED_LOAD", headers=admin_headers)
        assert response.status_code == 200
        body = response.json()
        assert body["total"] == 1
        assert body["items"][0]["action"] == "SEED_LOAD"
        payload = body["items"][0]["payload"]
        assert payload["users"] == 132

    def test_actions_catalogue(self, admin_headers, teacher_headers):
        # Arrange the precondition: creating a plan writes a PLAN_CREATED audit
        # entry. Without this, the assertion depended on the alphabetical test
        # execution order (test_orchestrator had to run before test_audit_read).
        response = client.post(
            "/api/v1/agents/plans",
            headers=teacher_headers,
            json={
                "text": "Planifier un examen",
                "payload": {
                    "date": "2027-04-20",
                    "start_time": "08:00",
                    "duration_min": 60,
                    "student_count": 30,
                    "min_capacity": 30,
                    "camera_required": False,
                    "course_id": "DB201",
                },
            },
        )
        assert response.status_code == 201, response.text

        response = client.get("/api/v1/audit/actions", headers=admin_headers)
        assert response.status_code == 200
        actions = response.json()["actions"]
        assert "SEED_LOAD" in actions
        assert "LLM_CALL" in actions or "PLAN_CREATED" in actions

    def test_audit_is_admin_only(self, teacher_headers):
        response = client.get("/api/v1/audit", headers=teacher_headers)
        assert response.status_code == 403

    def test_audit_requires_auth(self):
        response = client.get("/api/v1/audit")
        assert response.status_code == 401


class TestAppendOnly:
    def test_no_write_route_on_audit_log(self):
        """The API surface exposes GET only for the audit journal (R-10.5)."""
        for inc in client.app.routes:
            if hasattr(inc, "original_router"):
                for r in inc.original_router.routes:
                    if "/audit" in r.path:
                        assert set(r.methods) <= {"GET", "HEAD"}, (r.path, r.methods)

    def test_no_delete_or_update_route_anywhere(self):
        """No route may DELETE or PUT any resource (append-only design)."""
        for inc in client.app.routes:
            if hasattr(inc, "original_router"):
                for r in inc.original_router.routes:
                    assert "DELETE" not in r.methods, r.path
                    assert "PUT" not in r.methods, r.path
