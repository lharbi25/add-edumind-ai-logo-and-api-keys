"""Live camera snapshot analysis for the monitoring dashboard.

Frames are sent by the browser at a low interval; the backend keeps a small
per-session temporal state so indicators are debounced exactly like recorded
analysis. No frame is sent to an LLM and no biometric model is used.
"""
import threading
import time
import uuid
from typing import Dict, List, Optional

import cv2
import numpy as np
from sqlalchemy.orm import Session

from backend.models import ProctoringSession, User
from backend.models_knowledge import VideoAsset, VideoEvidence
from backend.video.detectors import (
    OpticalFlowShiftDetector,
    SecondPresenceDetector,
    VideoEvent,
    format_clock,
    save_evidence_snapshot,
)
from backend.video.enhanced import TemporalEventEngine
from backend.video.video_service import VideoError, storage_root
from backend.video.yolo_tracker import BOOK_CLASS, PERSON_CLASS, PHONE_CLASS, ObjectTracker


class LiveStreamAnalyzer:
    """Stateful temporal analyser used across low-rate live snapshots."""

    def __init__(self) -> None:
        self.started_at = time.monotonic()
        self.shift_detector = OpticalFlowShiftDetector()
        self.presence_detector = SecondPresenceDetector()
        self.tracker = ObjectTracker()
        self.engine = TemporalEventEngine()
        self.previous_gray: Optional[np.ndarray] = None
        self.last_motion_at = 0.0
        self.absence_since: Optional[float] = None

    def update(self, frame) -> List[VideoEvent]:
        seconds = time.monotonic() - self.started_at
        events: List[VideoEvent] = []
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        motion = 0.0
        if self.previous_gray is not None:
            motion = float(np.mean(cv2.absdiff(gray, self.previous_gray)))
            if motion >= 2.0:
                self.last_motion_at = seconds
        self.previous_gray = gray

        shift = self.shift_detector.update(frame)
        if shift is not None and self.engine.should_emit("optical_flow_shift", seconds):
            metadata = dict(shift)
            metadata["source"] = "opencv_live"
            events.append(_event(shift["detector"], seconds, shift["confidence"], frame, metadata))

        presence = self.presence_detector.update(frame)
        if presence is not None and self.engine.should_emit("second_presence", seconds):
            metadata = dict(presence)
            metadata["source"] = "opencv_live"
            events.append(_event(presence["detector"], seconds, presence["confidence"], frame, metadata))

        if self.tracker.available:
            detections = self.tracker.track(frame)
            people = [d for d in detections if d.get("class_id") == PERSON_CLASS]
            person_ids = {
                d.get("track_id") if d.get("track_id") is not None else index
                for index, d in enumerate(people)
            }
            if len(person_ids) >= 2 and self.engine.should_emit("second_presence", seconds):
                second = people[1]
                events.append(
                    _event(
                        "second_presence",
                        seconds,
                        max(d.get("confidence", 0.0) for d in people),
                        frame,
                        {
                            "source": "yolo_bytetrack_live",
                            "object_count": len(person_ids),
                            "bbox": second.get("bbox"),
                            "track_ids": list(person_ids),
                        },
                    )
                )
            if people:
                self.absence_since = None
            elif self.absence_since is None:
                self.absence_since = seconds
            elif seconds - self.absence_since >= 10 and self.engine.should_emit(
                "silhouette_absent", seconds
            ):
                events.append(
                    _event(
                        "silhouette_absent",
                        seconds,
                        min(0.9, 0.5 + (seconds - self.absence_since) / 60),
                        frame,
                        {
                            "source": "yolo_bytetrack_live",
                            "absent_seconds": round(seconds - self.absence_since, 2),
                        },
                    )
                )
            for detection in detections:
                class_id = detection.get("class_id")
                if class_id not in (PHONE_CLASS, BOOK_CLASS):
                    continue
                label = "phone" if class_id == PHONE_CLASS else "book"
                key = f"place_occlusion:{label}:{detection.get('track_id')}"
                if not self.engine.should_emit(key, seconds):
                    continue
                events.append(
                    _event(
                        "place_occlusion",
                        seconds,
                        detection.get("confidence", 0.0),
                        frame,
                        {
                            "source": "yolo_bytetrack_live",
                            "object_class": label,
                            "bbox": detection.get("bbox"),
                            "track_id": detection.get("track_id"),
                        },
                    )
                )

        if (
            self.previous_gray is not None
            and seconds - self.last_motion_at >= 20
            and self.engine.should_emit("prolonged_inactivity", seconds)
        ):
            events.append(
                _event(
                    "prolonged_inactivity",
                    seconds,
                    min(0.9, 0.45 + (seconds - self.last_motion_at) / 120),
                    frame,
                    {
                        "source": "opencv_live_motion",
                        "inactive_seconds": round(seconds - self.last_motion_at, 2),
                    },
                )
            )
        return events


def _event(
    detector: str,
    seconds: float,
    confidence: float,
    frame,
    metadata: dict,
) -> VideoEvent:
    return VideoEvent(
        detector=detector,
        timestamp_seconds=round(seconds, 2),
        timestamp_label=format_clock(seconds),
        confidence=round(max(0.0, min(float(confidence), 0.99)), 2),
        frame=frame.copy(),
        metadata=metadata,
    )


_analyzers: Dict[str, LiveStreamAnalyzer] = {}
_lock = threading.Lock()


def reset_analyzers() -> None:
    with _lock:
        _analyzers.clear()


def _get_analyzer(session_id: uuid.UUID) -> LiveStreamAnalyzer:
    key = str(session_id)
    with _lock:
        analyzer = _analyzers.get(key)
        if analyzer is None:
            analyzer = LiveStreamAnalyzer()
            _analyzers[key] = analyzer
        return analyzer


def analyze_live_frame(
    db: Session,
    user: User,
    session_id: uuid.UUID,
    content: bytes,
) -> dict:
    """Decode one browser snapshot, persist evidence, return indicators."""
    session = db.get(ProctoringSession, session_id)
    if session is None or session.archived_at is not None:
        raise VideoError("Proctoring session not found", {"code": "PROCTORING_SESSION_NOT_FOUND"})
    if not content:
        raise VideoError("Empty camera frame", {"code": "EMPTY_FRAME"})

    frame = cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise VideoError("The camera frame could not be decoded", {"code": "INVALID_FRAME"})

    events = _get_analyzer(session_id).update(frame)
    asset = (
        db.query(VideoAsset)
        .filter(
            VideoAsset.session_id == session_id,
            VideoAsset.file_path == f"live://{session_id}",
            VideoAsset.archived_at.is_(None),
        )
        .first()
    )
    if asset is None:
        asset = VideoAsset(
            exam_id=session.exam_id,
            room_id=session.room_id,
            session_id=session_id,
            uploaded_by=user.id,
            file_path=f"live://{session_id}",
            file_size_bytes=0,
            duration_seconds=None,
            status="ready",
        )
        db.add(asset)
        db.flush()

    evidence_dir = storage_root() / "evidence"
    stored = []
    for event in events:
        image_path = ""
        if event.frame is not None:
            image_path = save_evidence_snapshot(
                event.frame,
                str(evidence_dir),
                f"live_{str(asset.id)[:8]}_{event.detector}_{uuid.uuid4().hex[:6]}",
            )
        row = VideoEvidence(
            video_id=asset.id,
            timestamp_seconds=event.timestamp_seconds,
            timestamp_label=event.timestamp_label,
            image_path=image_path,
            detector=event.detector,
            confidence=event.confidence,
            metadata_json=event.metadata,
        )
        db.add(row)
        db.flush()
        stored.append(
            {
                "id": str(row.id),
                "video_id": str(asset.id),
                "incident_id": None,
                "timestamp_seconds": row.timestamp_seconds,
                "timestamp_label": row.timestamp_label,
                "detector": row.detector,
                "confidence": row.confidence,
                "has_snapshot": bool(row.image_path),
                "metadata": row.metadata_json,
            }
        )

    db.commit()
    return {
        "video_id": str(asset.id),
        "session_id": str(session_id),
        "events": stored,
        "cv_backend": "yolo_bytetrack" if _get_analyzer(session_id).tracker.available else "opencv",
    }
