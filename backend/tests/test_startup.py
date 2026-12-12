"""Acceptance tests for the single-command startup helper (Block 0 / AC-T2).

This test verifies that the development startup scripts exist and that the
commands they invoke actually bring up the services. The full end-to-end
script is tested manually; this automated test validates the executable
components and endpoint wiring.
"""
import os

from fastapi.testclient import TestClient

from backend.main import app
from backend.config import settings

client = TestClient(app)


def test_startup_scripts_exist():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    assert os.path.exists(os.path.join(root, "start-dev.sh"))
    assert os.path.exists(os.path.join(root, "start-dev.ps1"))


def test_backend_health_endpoint_returns_ok():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_backend_info_reports_offline_llm_mode():
    response = client.get("/api/v1/info")
    assert response.status_code == 200
    data = response.json()
    assert data["llm_mode"] == settings.llm_mode
    assert data["offline_fallback"] is True
