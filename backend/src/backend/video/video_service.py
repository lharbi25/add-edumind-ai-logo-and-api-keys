"""Video Intelligence service (M4): ingestion, async jobs, evidence, incidents.

Workflow (spec §6): authorized upload → validation (type/size) → metadata
extraction → frame sampling → CV analysis → timestamped indicators →
evidence snapshots → indicator storage → display in the existing Proctoring
Console → human review with mandatory comment → immutable audit record.

Every detection creates a `pending` proctoring incident — an indicator for
human review, never a verdict. Long files are handled as queued
processing_jobs with status/progress/failure/retry semantics.
"""
import os
import uuid
from pathlib import Path
from typing import List, Optional

import cv2
from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.models import ProctoringSession, User
from backend.models_knowledge import (
    ProcessingJob,
    VideoAsset,
    VideoEvidence,
)
from backend.video.detectors import save_evidence_snapshot
from backend.video.enhanced import analyse_video_enhanced

MAX_VIDEO_BYTES = 200 * 1024 * 1024  # 200 MB
ALLOWED_VIDEO_TYPES = {"mp4", "avi", "mov", "mkv", "webm"}


class VideoError(Exception):
    code = "VIDEO_ERROR"
    status_code = 400

    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class VideoTypeNotAllowed(VideoError):
    code = "VIDEO_TYPE_NOT_ALLOWED"


class VideoTooLarge(VideoError):
    code = "VIDEO_TOO_LARGE"
    status_code = 413


class EmptyVideo(VideoError):
    code = "EMPTY_VIDEO"


class VideoNotFound(VideoError):
    code = "VIDEO_ASSET_NOT_FOUND"
    status_code = 404


class SessionNotFound(VideoError):
    code = "PROCTORING_SESSION_NOT_FOUND"
    status_code = 404


def storage_root() -> Path:
    default_root = "/tmp/edumind/storage" if os.environ.get("VERCEL") else "/home/z/my-project/edumind/storage"
    root = Path(os.environ.get("EDUMIND_STORAGE_ROOT", default_root))
    (root / "videos").mkdir(parents=True, exist_ok=True)
    (root / "evidence").mkdir(parents=True, exist_ok=True)
    return root


def create_video_asset(
    db: Session,
    uploaded_by: User,
    session_id: uuid.UUID,
    filename: str,
    content: bytes,
) -> VideoAsset:
    """Validate and persist the upload, then queue the analysis job."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_VIDEO_TYPES:
        raise VideoTypeNotAllowed(
            f"Video type '{ext}' is not allowed ({', '.join(sorted(ALLOWED_VIDEO_TYPES))})",
            {"allowed": sorted(ALLOWED_VIDEO_TYPES), "received": ext},
        )
    if len(content) > MAX_VIDEO_BYTES:
        raise VideoTooLarge(
            "Video exceeds the 200 MB limit",
            {"limit_bytes": MAX_VIDEO_BYTES, "received_bytes": len(content)},
        )
    if not content:
        raise EmptyVideo("The uploaded video is empty", {})

    session = db.get(ProctoringSession, session_id)
    if session is None or session.archived_at is not None:
        raise SessionNotFound("Proctoring session not found")

    safe_name = filename.replace("/", "_").replace("\\", "_")[:120]
    path = storage_root() / "videos" / f"{session_id}_{uuid.uuid4().hex[:8]}_{safe_name}"
    path.write_bytes(content)

    # metadata extraction (duration) at ingest
    duration = _probe_duration(str(path))

    asset = VideoAsset(
        exam_id=session.exam_id,
        room_id=session.room_id,
        session_id=session_id,
        uploaded_by=uploaded_by.id,
        file_path=str(path),
        file_size_bytes=len(content),
        duration_seconds=duration,
        status="pending",
    )
    db.add(asset)
    db.flush()

    job = ProcessingJob(
        job_type="video_analysis",
        ref_id=asset.id,
        requested_by=uploaded_by.id,
        status="queued",
    )
    db.add(job)
    db.flush()

    log_audit(
        db,
        uploaded_by,
        "EXAM_VIDEO_UPLOADED",
        "video_asset",
        asset.id,
        {
            "session_id": str(session_id),
            "filename": filename,
            "bytes": len(content),
            "duration_seconds": duration,
        },
    )
    db.commit()
    db.refresh(asset)
    return asset


def _probe_duration(path: str) -> Optional[float]:
    try:
        capture = cv2.VideoCapture(path)
        if not capture.isOpened():
            return None
        fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
        frames = capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        capture.release()
        return round(frames / fps, 2) if frames else None
    except Exception:  # noqa: BLE001 — probing is best-effort
        return None


def run_video_job(db: Session, job: ProcessingJob) -> None:
    """Execute (or retry) one video analysis job."""
    asset = db.get(VideoAsset, job.ref_id)
    if asset is None or asset.archived_at is not None:
        job.status = "failed"
        job.error_message = "Video asset not found"
        db.commit()
        return

    job.status = "running"
    job.attempts += 1
    db.commit()

    try:
        asset.status = "processing"
        db.commit()
        events = analyse_video_enhanced(asset.file_path)
        job.progress = 0.7
        db.commit()

        # replace previous evidence on retry
        db.query(VideoEvidence).filter(VideoEvidence.video_id == asset.id).delete(
            synchronize_session=False
        )
        db.flush()

        evidence_dir = storage_root() / "evidence"
        for event in events:
            image_path = None
            if event.frame is not None:
                image_path = save_evidence_snapshot(
                    event.frame,
                    str(evidence_dir),
                    f"{str(asset.id)[:8]}_{event.detector}_{event.timestamp_label.replace(':', '')}",
                )
            db.add(
                VideoEvidence(
                    video_id=asset.id,
                    timestamp_seconds=event.timestamp_seconds,
                    timestamp_label=event.timestamp_label,
                    image_path=image_path or "",
                    detector=event.detector,
                    confidence=event.confidence,
                    metadata_json=event.metadata,
                )
            )
        asset.status = "ready"
        asset.error_message = None
        job.status = "completed"
        job.progress = 1.0
        from datetime import datetime, timezone
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:  # noqa: BLE001 — job boundary
        db.rollback()
        job.status = "failed" if job.attempts >= job.max_attempts else "queued"
        job.error_message = str(exc)[:500]
        asset.status = "failed"
        asset.error_message = str(exc)[:500]
        db.commit()


def process_pending_videos(db: Session, limit: int = 5) -> List[str]:
    """Worker entry point for queued video jobs."""
    processed: List[str] = []
    jobs = (
        db.query(ProcessingJob)
        .filter(
            ProcessingJob.job_type == "video_analysis",
            ProcessingJob.status == "queued",
        )
        .order_by(ProcessingJob.created_at)
        .limit(limit)
        .all()
    )
    for job in jobs:
        run_video_job(db, job)
        processed.append(str(job.ref_id))
    return processed


def promote_evidence_to_incident(
    db: Session,
    reviewer: User,
    evidence_id: uuid.UUID,
) -> VideoEvidence:
    """Promote one evidence row into a `pending` proctoring incident.

    This is the bridge between detection and the existing human-review
    workflow: an incident is created with the evidence reference, carrying
    the seat label only — never a student identity — and stays `pending`
    until a human confirms or dismisses it with a comment.
    """
    from backend.models import ProctoringIncident
    from backend.services.proctoring import ALLOWED_INDICATOR_TYPES

    evidence = db.get(VideoEvidence, evidence_id)
    if evidence is None:
        raise VideoNotFound("Evidence not found")
    if evidence.incident_id is not None:
        raise VideoError(
            "Evidence already promoted to an incident",
            {"code": "ALREADY_PROMOTED"},
        )
    asset = db.get(VideoAsset, evidence.video_id)
    session = db.get(ProctoringSession, asset.session_id) if asset else None

    detector_to_indicator = {
        "second_presence": "second_presence",
        "silhouette_absent": "silhouette_absent",
        "prolonged_inactivity": "prolonged_inactivity",
        "place_occlusion": "place_occlusion",
        "optical_flow_shift": "place_occlusion",
    }
    indicator_type = detector_to_indicator.get(evidence.detector)
    if indicator_type not in ALLOWED_INDICATOR_TYPES:
        raise VideoError(
            "Detector output cannot be mapped to an allowed indicator type",
            {"detector": evidence.detector},
        )

    confidence = float(evidence.confidence or 0.0)
    severity = "high" if confidence >= 0.8 else "medium" if confidence >= 0.5 else "low"
    incident = ProctoringIncident(
        session_id=session.id,
        type=indicator_type,
        severity=severity,
        confidence=evidence.confidence,
        clip_ref=evidence.image_path or asset.file_path if asset else "",
        seat_label=f"VID-{evidence.timestamp_label}",
        status="pending",
    )
    db.add(incident)
    db.flush()
    evidence.incident_id = incident.id
    log_audit(
        db,
        reviewer,
        "VIDEO_EVIDENCE_PROMOTED",
        "proctoring_incident",
        incident.id,
        {
            "evidence_id": str(evidence_id),
            "detector": evidence.detector,
            "timestamp": evidence.timestamp_label,
            "confidence": evidence.confidence,
        },
    )
    db.commit()
    db.refresh(evidence)
    return evidence


def get_video_asset(db: Session, video_id: uuid.UUID) -> Optional[VideoAsset]:
    return db.get(VideoAsset, video_id)


def list_video_evidence(db: Session, video_id: uuid.UUID) -> List[dict]:
    asset = db.get(VideoAsset, video_id)
    if asset is None or asset.archived_at is not None:
        raise VideoNotFound("Video asset not found")
    rows = (
        db.query(VideoEvidence)
        .filter(VideoEvidence.video_id == video_id)
        .order_by(VideoEvidence.timestamp_seconds)
        .all()
    )
    return [
        {
            "id": str(e.id),
            "video_id": str(e.video_id),
            "incident_id": str(e.incident_id) if e.incident_id else None,
            "timestamp_seconds": e.timestamp_seconds,
            "timestamp_label": e.timestamp_label,
            "detector": e.detector,
            "confidence": e.confidence,
            "has_snapshot": bool(e.image_path),
            "metadata": e.metadata_json,
        }
        for e in rows
    ]


def list_assets(db: Session, session_id: Optional[uuid.UUID] = None) -> List[dict]:
    query = db.query(VideoAsset).filter(VideoAsset.archived_at.is_(None))
    if session_id:
        query = query.filter(VideoAsset.session_id == session_id)
    assets = query.order_by(VideoAsset.created_at.desc()).all()
    return [
        {
            "id": str(a.id),
            "session_id": str(a.session_id) if a.session_id else None,
            "exam_id": str(a.exam_id) if a.exam_id else None,
            "file_size_bytes": a.file_size_bytes,
            "duration_seconds": a.duration_seconds,
            "status": a.status,
            "error_message": a.error_message,
            "created_at": a.created_at.isoformat(),
        }
        for a in assets
    ]
