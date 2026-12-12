"""Recorded-video indicator detection (M4).

Behavioural patterns re-implemented from the published behaviour of:
  Nirant07/AI-Proctor @ e4520bc1353976a71f54758d3b635c2ec4cc7428
  main.py — `CameraMovementDetector.update` (optical-flow global-shift
  detection via goodFeaturesToTrack + calcOpticalFlowPyrLK) and
  `EventTracker.start` (evidence snapshot at event start, timestamped log)

The original declares no license ("This repository does not currently
declare a project-level open-source license"), so NO source lines are
copied; the algorithms are re-implemented with our own code and the
project is credited in docs/OPEN_SOURCE_ATTRIBUTIONS.md. Only recorded
files are analysed (never live camera streams), only non-biometric
indicators are produced, and every detection is an indicator requiring
human review — never a verdict.

Ethical guardrails enforced here:
  * no face recognition, no facial landmarks, no biometrics of any kind;
  * detectors see pixel motion and object presence only;
  * confidence is a detector score, not evidence of cheating.
"""
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional

import cv2
import numpy as np

# Sampling: analyse every Nth frame (CPU-friendly, configurable).
DEFAULT_SAMPLE_EVERY = 25
# Optical-flow parameters (AI-Proctor behavioural constants).
FEATURES_MAX = 200
FEATURES_QUALITY = 0.01
FEATURES_MIN_DISTANCE = 8
# A shift is "global" when this fraction of tracked points moves together.
GLOBAL_SHIFT_RATIO = 0.6
MOTION_THRESHOLD_PX = 4.0


def format_clock(seconds: float) -> str:
    """mm:ss evidence clock label (AI-Proctor EventTracker pattern)."""
    minutes = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{minutes:02d}:{secs:02d}"


def safe_filename(text: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in text)[:60]


@dataclass
class VideoEvent:
    """One timestamped candidate indicator (never a verdict)."""

    detector: str
    timestamp_seconds: float
    timestamp_label: str
    confidence: float
    frame: Optional[np.ndarray] = None  # evidence snapshot
    metadata: dict = field(default_factory=dict)


class OpticalFlowShiftDetector:
    """Global camera-shift detector (AI-Proctor CameraMovementDetector behaviour).

    Tracks corner features between consecutive sampled frames with the
    Lucas-Kanade pyramidal optical flow; when most tracked points move in a
    roughly common direction beyond the motion threshold, the scene itself
    is shifting (camera movement) rather than a subject moving in place.
    """

    name = "optical_flow_shift"

    def __init__(self):
        self.previous_gray: Optional[np.ndarray] = None
        self.previous_points: Optional[np.ndarray] = None

    def reset(self) -> None:
        self.previous_gray = None
        self.previous_points = None

    def update(self, frame: np.ndarray) -> Optional[dict]:
        """Process one sampled frame; return a shift reading or None."""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (5, 5), 0)

        if self.previous_gray is None:
            self.previous_gray = gray
            self.previous_points = cv2.goodFeaturesToTrack(
                gray,
                maxCorners=FEATURES_MAX,
                qualityLevel=FEATURES_QUALITY,
                minDistance=FEATURES_MIN_DISTANCE,
                blockSize=7,
            )
            return None

        if (
            self.previous_points is None
            or len(self.previous_points) < 10
        ):
            self.previous_gray = gray
            self.previous_points = cv2.goodFeaturesToTrack(
                gray,
                maxCorners=FEATURES_MAX,
                qualityLevel=FEATURES_QUALITY,
                minDistance=FEATURES_MIN_DISTANCE,
                blockSize=7,
            )
            return None

        next_points, status, _ = cv2.calcOpticalFlowPyrLK(
            self.previous_gray, gray, self.previous_points, None
        )
        if next_points is None or status is None:
            self._refresh(gray)
            return None

        good_old = self.previous_points[status.flatten() == 1]
        good_new = next_points[status.flatten() == 1]
        if len(good_old) < 10:
            self._refresh(gray)
            return None

        # ensure (N, 2) point shapes for the vector math below
        good_old = good_old.reshape(-1, 2).astype(np.float32)
        good_new = good_new.reshape(-1, 2).astype(np.float32)
        if len(good_old) != len(good_new) or len(good_old) < 10:
            self._refresh(gray)
            return None

        displacements = good_new - good_old
        magnitudes = np.linalg.norm(displacements, axis=1)
        moving = magnitudes > MOTION_THRESHOLD_PX
        if not np.any(moving):
            self._refresh(gray)
            return None

        # common-direction test: dominant mean displacement among movers
        mean_shift = displacements[moving].mean(axis=0)
        common = float(
            np.mean(
                np.linalg.norm(displacements[moving] - mean_shift, axis=1)
                < MOTION_THRESHOLD_PX
            )
        )
        ratio_moving = float(moving.mean())
        self._refresh(gray)

        if ratio_moving >= GLOBAL_SHIFT_RATIO and common >= 0.7:
            return {
                "detector": self.name,
                "confidence": round(min(0.95, 0.5 + ratio_moving / 2), 2),
                "global_shift_px": round(float(np.linalg.norm(mean_shift)), 2),
                "tracked_points": int(len(good_old)),
            }
        return None

    def _refresh(self, gray: np.ndarray) -> None:
        self.previous_gray = gray
        self.previous_points = cv2.goodFeaturesToTrack(
            gray,
            maxCorners=FEATURES_MAX,
            qualityLevel=FEATURES_QUALITY,
            minDistance=FEATURES_MIN_DISTANCE,
            blockSize=7,
        )


class SecondPresenceDetector:
    """Non-biometric 'second presence' indicator.

    Detects a *person-like moving silhouette* entering the frame using
    background subtraction (MOG2) + contour area. This is deliberately NOT
    face detection, NOT person identification — just foreground motion
    whose bounding box is too large to be the seated subject's normal
    micro-movements. The bounded box could be a person, a pet, or a moved
    object; a human reviewer decides.
    """

    name = "second_presence"

    def __init__(self):
        self.backsub = cv2.createBackgroundSubtractorMOG2(
            history=60, varThreshold=40, detectShadows=False
        )
        self.frames_seen = 0  # MOG2 needs ≥2 frames before the model exists

    def update(self, frame: np.ndarray) -> Optional[dict]:
        self.frames_seen += 1
        mask = self.backsub.apply(frame)
        if self.frames_seen <= 1:
            return None  # first frame is all-foreground by construction
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        contours, _ = cv2.findContours(
            mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        height, width = frame.shape[:2]
        frame_area = width * height
        candidates = []
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < frame_area * 0.02:  # ignore specks
                continue
            x, y, w, h = cv2.boundingRect(contour)
            aspect = w / max(h, 1)
            if 0.25 <= aspect <= 4.0 and area >= frame_area * 0.05:
                candidates.append((x, y, w, h, area))
        if candidates:
            x, y, w, h, area = max(candidates, key=lambda c: c[4])
            return {
                "detector": self.name,
                "confidence": round(min(0.9, area / frame_area + 0.2), 2),
                "bbox": [int(x), int(y), int(w), int(h)],
                "foreground_ratio": round(area / frame_area, 3),
            }
        return None


def analyse_video(
    file_path: str,
    sample_every: int = DEFAULT_SAMPLE_EVERY,
    max_frames: int = 2000,
) -> List[VideoEvent]:
    """Run the detector suite over a RECORDED video file.

    Mirrors the AI-Proctor workflow shape adapted for recorded analysis:
    open file → sample frames → run detectors → keep events with the
    triggering frame as evidence snapshot + mm:ss clock label.
    """
    events: List[VideoEvent] = []
    capture = cv2.VideoCapture(file_path)
    if not capture.isOpened():
        raise ValueError(f"cannot_open_video: {file_path}")

    fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
    shift_detector = OpticalFlowShiftDetector()
    presence_detector = SecondPresenceDetector()

    frame_index = 0
    while frame_index < max_frames:
        retrieved, frame = capture.read()
        if not retrieved:
            break
        if frame_index % sample_every == 0:
            seconds = frame_index / fps
            shift = shift_detector.update(frame)
            if shift is not None:
                events.append(
                    VideoEvent(
                        detector=shift["detector"],
                        timestamp_seconds=round(seconds, 2),
                        timestamp_label=format_clock(seconds),
                        confidence=shift["confidence"],
                        frame=frame.copy(),
                        metadata=shift,
                    )
                )
            presence = presence_detector.update(frame)
            if presence is not None:
                events.append(
                    VideoEvent(
                        detector=presence["detector"],
                        timestamp_seconds=round(seconds, 2),
                        timestamp_label=format_clock(seconds),
                        confidence=presence["confidence"],
                        frame=frame.copy(),
                        metadata=presence,
                    )
                )
        frame_index += 1

    capture.release()
    return events


def save_evidence_snapshot(frame: np.ndarray, directory: str, label: str) -> str:
    """Persist the evidence frame as JPEG (AI-Proctor EventTracker pattern)."""
    os.makedirs(directory, exist_ok=True)
    filename = f"{safe_filename(label)}.jpg"
    path = os.path.join(directory, filename)
    cv2.imwrite(path, frame)
    return path
