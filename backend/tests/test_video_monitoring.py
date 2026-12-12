"""Acceptance tests for AI-assisted monitoring summaries and live snapshots."""
import uuid

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import SessionLocal
from backend.main import app
from backend.models import ProctoringSession
from backend.models_knowledge import ProcessingJob, VideoAsset, VideoEvidence
from backend.video.live import reset_analyzers

client = TestClient(app)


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
def session_id() -> uuid.UUID:
    db = SessionLocal()
    try:
        return db.query(ProctoringSession).first().id
    finally:
        db.close()


@pytest.fixture(autouse=True)
def cleanup():
    reset_analyzers()
    yield
    db = SessionLocal()
    try:
        db.query(VideoEvidence).filter(
            VideoEvidence.video_id.in_(
                db.query(VideoAsset.id).filter(
                    VideoAsset.file_path.like("live://%")
                )
            )
        ).delete(synchronize_session=False)
        db.query(VideoAsset).filter(
            VideoAsset.file_path.like("live://%")
        ).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def _frame(offset: int = 0) -> np.ndarray:
    frame = np.full((240, 320, 3), 60, dtype=np.uint8)
    cv2.rectangle(frame, (40 + offset, 70), (150 + offset, 190), 210, -1)
    return frame


def test_live_frame_analysis_persists_evidence(teacher_headers, session_id):
    headers = teacher_headers
    first = cv2.imencode(".jpg", _frame(0))[1].tobytes()
    second = cv2.imencode(".jpg", _frame(30))[1].tobytes()
    for content in (first, second):
        response = client.post(
            f"/api/v1/proctoring/video/sessions/{session_id}/frames/analyze",
            headers=headers,
            files={"file": ("frame.jpg", content, "image/jpeg")},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["video_id"]
        assert body["session_id"] == str(session_id)
        assert isinstance(body["events"], list)
        assert body["cv_backend"] in ("opencv", "yolo_bytetrack")


def test_video_summary_is_aggregated_and_private(teacher_headers, session_id):
    content = cv2.imencode(".jpg", _frame(0))[1].tobytes()
    client.post(
        f"/api/v1/proctoring/video/sessions/{session_id}/frames/analyze",
        headers=teacher_headers,
        files={"file": ("frame.jpg", content, "image/jpeg")},
    )
    summary = client.get(
        f"/api/v1/proctoring/video/sessions/{session_id}/summary",
        headers=teacher_headers,
    )
    assert summary.status_code == 200
    body = summary.json()
    assert body["risk_level"] in ("low", "medium", "high")
    assert "aucune preuve" in body["summary"].lower()
    assert "identité" in body["privacy"].lower()
    assert body["provider"] == "offline"
    assert isinstance(body["recommendations"], list)
    assert "@edumind.demo" not in str(body)


def test_alert_websocket_accepts_teacher(teacher_headers):
    # Browsers cannot set headers on a WS handshake: the client fetches a
    # one-time ticket over REST (Bearer JWT) and connects with ?ticket=.
    response = client.post(
        "/api/v1/proctoring/video/ws-ticket", headers=teacher_headers
    )
    assert response.status_code == 200
    ticket = response.json()["ticket"]
    assert response.json()["expires_in"] > 0
    with client.websocket_connect(
        f"/api/v1/proctoring/video/ws/alerts?ticket={ticket}"
    ) as websocket:
        payload = websocket.receive_json()
        assert payload["type"] == "connected"


def test_summary_unknown_video_returns_404(teacher_headers):
    response = client.get(
        "/api/v1/proctoring/video/videos/"
        "00000000-0000-0000-0000-000000000000/summary",
        headers=teacher_headers,
    )
    assert response.status_code == 404
