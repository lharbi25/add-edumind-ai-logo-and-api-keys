"""Enhanced recorded-video analysis: YOLO/ByteTrack + temporal event engine.

The output types stay inside the four non-biometric indicator categories
accepted by the proctoring service. Object labels such as `phone` or `book`
are carried in event metadata only; the detector field remains an allowed
indicator (`place_occlusion`) so no new automatic verdict category exists.
"""
import os
import time
from typing import Dict, List, Optional

import cv2
import numpy as np

from backend.video.detectors import (
    DEFAULT_SAMPLE_EVERY,
    OpticalFlowShiftDetector,
    SecondPresenceDetector,
    VideoEvent,
    format_clock,
)
from backend.video.yolo_tracker import BOOK_CLASS, PERSON_CLASS, PHONE_CLASS, ObjectTracker


class TemporalEventEngine:
    """Debounce event bursts and enforce a cooldown per indicator."""

    def __init__(self, cooldown_seconds: Optional[float] = None) -> None:
        self.cooldown = float(
            cooldown_seconds
            if cooldown_seconds is not None
            else os.environ.get("EDUMIND_EVENT_COOLDOWN_SECONDS", "8")
        )
        self._last: Dict[str, float] = {}

    def should_emit(self, key: str, timestamp_seconds: float) -> bool:
        previous = self._last.get(key)
        if previous is not None and timestamp_seconds - previous < self.cooldown:
            return False
        self._last[key] = timestamp_seconds
        return True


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


def _person_tracks(detections: List[dict]) -> List[dict]:
    return [d for d in detections if d.get("class_id") == PERSON_CLASS]


def analyse_video_enhanced(
    file_path: str,
    sample_every: Optional[int] = None,
    max_frames: int = 2000,
) -> List[VideoEvent]:
    """Analyse a recorded video with OpenCV always and YOLO when available."""
    sample = int(
        sample_every
        or os.environ.get("EDUMIND_SAMPLE_EVERY", str(DEFAULT_SAMPLE_EVERY))
    )
    sample = max(1, sample)
    inactivity_after = float(os.environ.get("EDUMIND_INACTIVITY_SECONDS", "20"))
    absence_after = float(os.environ.get("EDUMIND_ABSENCE_SECONDS", "10"))
    motion_threshold = float(os.environ.get("EDUMIND_MOTION_THRESHOLD", "2.0"))

    capture = cv2.VideoCapture(file_path)
    if not capture.isOpened():
        raise ValueError(f"cannot_open_video: {file_path}")

    fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
    shift_detector = OpticalFlowShiftDetector()
    presence_detector = SecondPresenceDetector()
    tracker = ObjectTracker()
    engine = TemporalEventEngine()

    events: List[VideoEvent] = []
    previous_gray: Optional[np.ndarray] = None
    last_motion_at = 0.0
    absence_since: Optional[float] = None

    max_width = int(os.environ.get("EDUMIND_ANALYSIS_MAX_WIDTH", "640"))
    time_budget = float(os.environ.get("EDUMIND_ANALYSIS_TIME_BUDGET", "40"))
    started_at = time.monotonic()

    frame_index = 0
    while frame_index < max_frames:
        if frame_index % sample != 0:
            # grab() skips colour conversion for frames that are not analysed
            if not capture.grab():
                break
            frame_index += 1
            continue
        retrieved, frame = capture.read()
        if not retrieved:
            break
        if time.monotonic() - started_at > time_budget:
            break
        if frame.shape[1] > max_width:
            scale = max_width / frame.shape[1]
            frame = cv2.resize(frame, (max_width, int(frame.shape[0] * scale)), interpolation=cv2.INTER_AREA)
        if True:
            seconds = frame_index / fps
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            if previous_gray is not None:
                motion = float(
                    np.mean(cv2.absdiff(gray, previous_gray))
                )
                if motion >= motion_threshold:
                    last_motion_at = seconds
            previous_gray = gray

            shift = shift_detector.update(frame)
            if shift is not None and engine.should_emit("optical_flow_shift", seconds):
                metadata = dict(shift)
                metadata["source"] = "opencv"
                events.append(
                    _event(
                        shift["detector"],
                        seconds,
                        shift["confidence"],
                        frame,
                        metadata,
                    )
                )

            presence = presence_detector.update(frame)
            if presence is not None and engine.should_emit("second_presence", seconds):
                metadata = dict(presence)
                metadata["source"] = "opencv"
                events.append(
                    _event(
                        presence["detector"],
                        seconds,
                        presence["confidence"],
                        frame,
                        metadata,
                    )
                )

            if tracker.available:
                detections = tracker.track(frame)
                people = _person_tracks(detections)
                person_ids = {
                    d.get("track_id") if d.get("track_id") is not None else index
                    for index, d in enumerate(people)
                }
                if len(person_ids) >= 2 and engine.should_emit("second_presence", seconds):
                    second = people[1]
                    events.append(
                        _event(
                            "second_presence",
                            seconds,
                            max(d.get("confidence", 0.0) for d in people),
                            frame,
                            {
                                "source": "yolo_bytetrack",
                                "object_count": len(person_ids),
                                "track_ids": list(person_ids),
                                "bbox": second.get("bbox"),
                                "foreground_ratio": round(
                                    _bbox_ratio(second.get("bbox"), frame), 3
                                ),
                                "model": "yolo",
                            },
                        )
                    )

                if people:
                    absence_since = None
                elif absence_since is None:
                    absence_since = seconds
                elif (
                    seconds - absence_since >= absence_after
                    and engine.should_emit("silhouette_absent", seconds)
                ):
                    events.append(
                        _event(
                            "silhouette_absent",
                            seconds,
                            min(0.9, 0.5 + (seconds - absence_since) / 60),
                            frame,
                            {
                                "source": "yolo_bytetrack",
                                "absent_seconds": round(seconds - absence_since, 2),
                                "model": "yolo",
                            },
                        )
                    )

                for detection in detections:
                    class_id = detection.get("class_id")
                    if class_id not in (PHONE_CLASS, BOOK_CLASS):
                        continue
                    label = (
                        "phone"
                        if class_id == PHONE_CLASS
                        else "book"
                        if class_id == BOOK_CLASS
                        else "object"
                    )
                    key = f"place_occlusion:{label}:{detection.get('track_id')}"
                    if not engine.should_emit(key, seconds):
                        continue
                    events.append(
                        _event(
                            "place_occlusion",
                            seconds,
                            detection.get("confidence", 0.0),
                            frame,
                            {
                                "source": "yolo_bytetrack",
                                "object_class": label,
                                "bbox": detection.get("bbox"),
                                "track_id": detection.get("track_id"),
                                "model": "yolo",
                            },
                        )
                    )

            if (
                previous_gray is not None
                and seconds - last_motion_at >= inactivity_after
                and engine.should_emit("prolonged_inactivity", seconds)
            ):
                events.append(
                    _event(
                        "prolonged_inactivity",
                        seconds,
                        min(0.9, 0.45 + (seconds - last_motion_at) / 120),
                        frame,
                        {
                            "source": "opencv_motion",
                            "inactive_seconds": round(seconds - last_motion_at, 2),
                        },
                    )
                )
        frame_index += 1

    capture.release()
    events.sort(key=lambda event: event.timestamp_seconds)
    return events


def _bbox_ratio(bbox: Optional[List[int]], frame) -> float:
    if not bbox or len(bbox) != 4:
        return 0.0
    x1, y1, x2, y2 = bbox
    area = max(0, x2 - x1) * max(0, y2 - y1)
    frame_area = frame.shape[0] * frame.shape[1]
    return area / frame_area if frame_area else 0.0
