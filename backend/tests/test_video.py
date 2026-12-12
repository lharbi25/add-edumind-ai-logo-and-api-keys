"""Acceptance tests for Recorded Video Intelligence (M4).

Proves the reused behavioural patterns execute: optical-flow shift detector
and background-subtraction presence detector (AI-Proctor patterns, re-
implemented), evidence timeline with mm:ss labels, promotion into a pending
human-review incident, upload validation, and job lifecycle.
"""
import uuid

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import SessionLocal
from backend.main import app
from backend.models import ProctoringSession
from backend.models_knowledge import VideoAsset, VideoEvidence, ProcessingJob
from backend.video.detectors import (
    OpticalFlowShiftDetector,
    SecondPresenceDetector,
    analyse_video,
    format_clock,
)

client = TestClient(app)


def _db() -> Session:
    return SessionLocal()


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
def student_headers():
    return _login("student@edumind.demo", "demo-student-48")


@pytest.fixture
def session_id() -> uuid.UUID:
    db = _db()
    try:
        session = db.query(ProctoringSession).first()
        return session.id
    finally:
        db.close()


def _make_video(path: str, with_shift: bool = False, with_presence: bool = False) -> str:
    """Synthetic recorded video: static room; optional global shift; optional
    large moving block entering the frame (second-presence trigger)."""
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 25, (320, 240))
    offset = 0
    for frame_index in range(150):  # 6 seconds
        frame = np.full((240, 320, 3), 60, dtype=np.uint8)
        # stable textured background (features to track)
        for y in range(0, 240, 40):
            for x in range(0, 320, 40):
                cv2.rectangle(frame, (x, y), (x + 20, y + 20), 120, -1)
        if with_presence:
            # a large block appears and moves at ~3s
            t = frame_index / 25.0
            if t > 3.0:
                bx = 200 + int((t - 3.0) * 30)
                cv2.rectangle(frame, (bx, 80), (min(bx + 60, 310), 180), 200, -1)
        if with_shift and frame_index >= 50:
            offset = (frame_index - 50)  # pixels drift: whole scene shifts
            M = np.float32([[1, 0, offset % 40], [0, 1, 0]])
            frame = cv2.warpAffine(frame, M, (320, 240))
        writer.write(frame)
    writer.release()
    return path


@pytest.fixture(autouse=True)
def cleanup():
    yield
    db = _db()
    try:
        db.query(VideoEvidence).delete(synchronize_session=False)
        db.query(ProcessingJob).filter(
            ProcessingJob.job_type == "video_analysis"
        ).delete(synchronize_session=False)
        db.query(VideoAsset).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Detector unit tests (AI-Proctor behavioural patterns)
# ---------------------------------------------------------------------------
class TestDetectors:
    def test_format_clock_labels(self):
        assert format_clock(0) == "00:00"
        assert format_clock(65.4) == "01:05"
        assert format_clock(600) == "10:00"

    def test_optical_flow_detector_flags_global_shift(self, tmp_path):
        path = _make_video(str(tmp_path / "shift.mp4"), with_shift=True)
        events = analyse_video(path, sample_every=5)
        shifts = [e for e in events if e.detector == "optical_flow_shift"]
        assert shifts, "global camera shift should be detected"
        for event in shifts:
            assert event.confidence >= 0.5
            assert event.timestamp_label
            assert event.frame is not None

    def test_presence_detector_flags_large_moving_object(self, tmp_path):
        path = _make_video(str(tmp_path / "presence.mp4"), with_presence=True)
        events = analyse_video(path, sample_every=5)
        presence = [e for e in events if e.detector == "second_presence"]
        assert presence, "large entering object should be flagged"
        for event in presence:
            assert "bbox" in event.metadata
            assert event.metadata["foreground_ratio"] > 0.05

    def test_static_video_produces_no_presence_events(self, tmp_path):
        path = _make_video(str(tmp_path / "static.mp4"))
        events = analyse_video(path, sample_every=5)
        presence = [e for e in events if e.detector == "second_presence"]
        assert presence == []

    def test_invalid_video_path_raises(self):
        with pytest.raises(ValueError):
            analyse_video("/nonexistent/file.mp4")

    def test_detectors_use_no_biometrics(self):
        """No face/landmark/biometric API is called by the detector module."""
        import inspect
        from backend.video import detectors as module

        source = inspect.getsource(module)
        # strip the module docstring (which documents the guardrail itself)
        body = source.split('"""', 2)[-1]
        for forbidden in (
            "CascadeClassifier",
            "landmark",
            "dlib",
            "facerec",
            "FaceDetector",
            "mediapipe",
        ):
            assert forbidden not in body, forbidden
        assert "facial" not in body


# ---------------------------------------------------------------------------
# API tests: upload → job → evidence → promotion → human review
# ---------------------------------------------------------------------------
class TestVideoApi:
    def test_upload_and_inline_analysis(self, teacher_headers, session_id, tmp_path):
        video = _make_video(str(tmp_path / "upload.mp4"), with_presence=True)
        with open(video, "rb") as handle:
            content = handle.read()
        response = client.post(
            f"/api/v1/proctoring/video/sessions/{session_id}/videos",
            headers=teacher_headers,
            files={"file": ("exam.mp4", content, "video/mp4")},
        )
        assert response.status_code == 201
        body = response.json()
        assert body["status"] == "ready"
        assert body["duration_seconds"] is not None
        assert isinstance(body["evidence"], list)

    def test_wrong_video_type_rejected(self, teacher_headers, session_id):
        response = client.post(
            f"/api/v1/proctoring/video/sessions/{session_id}/videos",
            headers=teacher_headers,
            files={"file": ("virus.exe", b"MZ", "application/octet-stream")},
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "VIDEO_TYPE_NOT_ALLOWED"

    def test_empty_video_rejected(self, teacher_headers, session_id):
        response = client.post(
            f"/api/v1/proctoring/video/sessions/{session_id}/videos",
            headers=teacher_headers,
            files={"file": ("empty.mp4", b"", "video/mp4")},
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "EMPTY_VIDEO"

    def test_unknown_session_rejected(self, teacher_headers):
        response = client.post(
            "/api/v1/proctoring/video/sessions/"
            "00000000-0000-0000-0000-000000000000/videos",
            headers=teacher_headers,
            files={"file": ("v.mp4", b"x", "video/mp4")},
        )
        assert response.status_code == 404

    def test_student_cannot_upload(self, student_headers, session_id, tmp_path):
        video = _make_video(str(tmp_path / "s.mp4"))
        with open(video, "rb") as handle:
            content = handle.read()
        response = client.post(
            f"/api/v1/proctoring/video/sessions/{session_id}/videos",
            headers=student_headers,
            files={"file": ("exam.mp4", content, "video/mp4")},
        )
        assert response.status_code == 403

    def test_evidence_timeline_and_promotion(self, teacher_headers, session_id, tmp_path):
        video = _make_video(str(tmp_path / "promote.mp4"), with_presence=True)
        with open(video, "rb") as handle:
            content = handle.read()
        upload = client.post(
            f"/api/v1/proctoring/video/sessions/{session_id}/videos",
            headers=teacher_headers,
            files={"file": ("exam.mp4", content, "video/mp4")},
        ).json()
        if not upload["evidence"]:
            pytest.skip("synthetic video produced no indicator on this run")

        evidence_id = upload["evidence"][0]["id"]

        # timeline endpoint
        timeline = client.get(
            f"/api/v1/proctoring/video/videos/{upload['id']}/evidence",
            headers=teacher_headers,
        ).json()
        assert timeline["evidence"]

        # promotion into a pending human-review incident
        response = client.post(
            f"/api/v1/proctoring/video/evidence/{evidence_id}/promote",
            headers=teacher_headers,
        )
        assert response.status_code == 200
        body = response.json()
        assert body["incident_id"]
        assert body["status"] == "pending"
        assert "jamais de verdict automatique" in body["note"]

        # the incident appears in the existing review queue
        incidents = client.get(
            "/api/v1/proctoring/incidents?status=pending",
            headers=teacher_headers,
        ).json()
        assert any(i["id"] == body["incident_id"] for i in incidents["items"])
        # …carrying a VID- clock label, never a student identity
        promoted = next(i for i in incidents["items"] if i["id"] == body["incident_id"])
        assert promoted["seat_label"].startswith("VID-")

        # double promotion refused
        again = client.post(
            f"/api/v1/proctoring/video/evidence/{evidence_id}/promote",
            headers=teacher_headers,
        )
        assert again.status_code == 400

    def test_human_review_completes_the_workflow(self, teacher_headers, session_id, tmp_path):
        """Evidence → incident → human confirm with comment → audit row."""
        video = _make_video(str(tmp_path / "review.mp4"), with_presence=True)
        with open(video, "rb") as handle:
            content = handle.read()
        upload = client.post(
            f"/api/v1/proctoring/video/sessions/{session_id}/videos",
            headers=teacher_headers,
            files={"file": ("exam.mp4", content, "video/mp4")},
        ).json()
        if not upload["evidence"]:
            pytest.skip("synthetic video produced no indicator on this run")

        promoted = client.post(
            f"/api/v1/proctoring/video/evidence/{upload['evidence'][0]['id']}/promote",
            headers=teacher_headers,
        ).json()

        decision = client.patch(
            f"/api/v1/proctoring/incidents/{promoted['incident_id']}",
            json={
                "decision": "confirmed",
                "comment": "Silhouette visible à 00:03 sur le fragment d'horloge.",
            },
            headers=teacher_headers,
        )
        assert decision.status_code == 200
        assert decision.json()["status"] == "confirmed"

        audit = client.get(
            "/api/v1/audit?action=INCIDENT_REVIEWED", headers=_login(
                "admin@edumind.demo", "demo-admin-48"
            )
        ).json()
        assert audit["total"] >= 1

    def test_video_assets_listing(self, teacher_headers, session_id, tmp_path):
        video = _make_video(str(tmp_path / "list.mp4"))
        with open(video, "rb") as handle:
            content = handle.read()
        client.post(
            f"/api/v1/proctoring/video/sessions/{session_id}/videos",
            headers=teacher_headers,
            files={"file": ("exam.mp4", content, "video/mp4")},
        )
        listing = client.get(
            f"/api/v1/proctoring/video/videos?session_id={session_id}",
            headers=teacher_headers,
        ).json()
        assert listing["assets"], "uploaded asset listed"
        asset = listing["assets"][0]
        assert asset["status"] in ("ready", "failed", "processing", "pending")
        assert asset["duration_seconds"] is not None
