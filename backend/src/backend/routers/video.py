"""Video Intelligence API (M4): upload, jobs, evidence timeline, promotion.

Access: teacher/admin only. Every detection is an indicator for human
review — no automatic verdict, no identity, no biometrics.
"""
import secrets
import time
import uuid
from typing import Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from sqlalchemy.orm import Session

from backend.auth import decode_token, require_teacher
from backend.db import SessionLocal, get_db
from backend.models import User
from backend.video import video_service
from backend.video.ai_summary import build_event_summary
from backend.video.alerts import alert_hub
from backend.video.live import analyze_live_frame

router = APIRouter(prefix="/proctoring/video", tags=["Video Intelligence"])


def _video_error(exc) -> HTTPException:
    code = exc.code
    if isinstance(exc.details, dict) and exc.details.get("code"):
        nested = exc.details.get("code")
        if nested not in (None,):
            code = nested
    return HTTPException(
        status_code=exc.status_code,
        detail={"code": code, "message": exc.message, "details": exc.details},
    )


@router.post("/sessions/{session_id}/videos", status_code=status.HTTP_201_CREATED)
async def upload_video(
    session_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Upload a recorded exam video for an existing proctoring session."""
    content = await file.read()
    try:
        asset = video_service.create_video_asset(
            db, current_user, session_id, file.filename or "video.mp4", content
        )
    except video_service.VideoError as exc:
        raise _video_error(exc) from exc

    # inline analysis for small files keeps the demo self-contained; the
    # queued-job path exists for long videos (worker below).
    video_service.process_pending_videos(db, limit=1)
    db.refresh(asset)
    evidence = video_service.list_video_evidence(db, asset.id)
    await alert_hub.broadcast(
        str(asset.session_id),
        {
            "type": "video.evidence",
            "session_id": str(asset.session_id),
            "video_id": str(asset.id),
            "status": asset.status,
            "items": evidence,
        },
    )
    return {
        "id": str(asset.id),
        "session_id": str(asset.session_id),
        "status": asset.status,
        "duration_seconds": asset.duration_seconds,
        "file_size_bytes": asset.file_size_bytes,
        "evidence": evidence,
    }


@router.get("/videos")
async def list_videos(
    session_id: Optional[uuid.UUID] = Query(None),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """List uploaded video assets with their processing status."""
    return {
        "assets": video_service.list_assets(db, session_id),
    }


@router.get("/videos/{video_id}/evidence")
async def video_evidence(
    video_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Timeline of detected indicators for one video (with snapshots)."""
    try:
        return {"evidence": video_service.list_video_evidence(db, video_id)}
    except video_service.VideoError as exc:
        raise _video_error(exc) from exc


@router.post("/evidence/{evidence_id}/promote")
async def promote_evidence(
    request: Request,
    evidence_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Promote a detection into a pending incident for human review."""
    try:
        evidence = video_service.promote_evidence_to_incident(
            db, current_user, evidence_id
        )
    except video_service.VideoError as exc:
        raise _video_error(exc) from exc
    asset = video_service.get_video_asset(db, evidence.video_id)
    if asset is not None and asset.session_id is not None:
        await alert_hub.broadcast(
            str(asset.session_id),
            {
                "type": "incident.created",
                "session_id": str(asset.session_id),
                "incident_id": str(evidence.incident_id),
                "evidence_id": str(evidence.id),
                "indicator": evidence.detector,
                "timestamp": evidence.timestamp_label,
                "status": "pending",
            },
        )
    return {
        "evidence_id": str(evidence.id),
        "incident_id": str(evidence.incident_id),
        "status": "pending",
        "note": (
            "Indicateur créé en attente de décision humaine — jamais de verdict automatique."
        ),
    }


@router.post("/worker/run")
async def run_video_worker(
    request: Request,
    limit: int = Query(5, ge=1, le=20),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Run queued video analysis jobs (async processing entry point)."""
    processed = video_service.process_pending_videos(db, limit=limit)
    return {"processed": processed}


@router.get("/videos/{video_id}/summary")
async def video_summary(
    video_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """AI-assisted summary of one recorded video's structured indicators."""
    try:
        return build_event_summary(db, video_id=video_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "VIDEO_ASSET_NOT_FOUND",
                "message": "Video asset not found",
                "details": {"video_id": str(video_id), "reason": str(exc)},
            },
        ) from exc


@router.get("/sessions/{session_id}/summary")
async def session_video_summary(
    session_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """AI-assisted summary of all indicators attached to a session."""
    return build_event_summary(db, session_id=session_id)


@router.post("/sessions/{session_id}/frames/analyze")
async def analyze_camera_frame(
    request: Request,
    session_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Analyse one live camera snapshot and broadcast any new indicators."""
    content = await file.read()
    try:
        result = analyze_live_frame(db, current_user, session_id, content)
    except video_service.VideoError as exc:
        raise _video_error(exc) from exc

    if result["events"]:
        await alert_hub.broadcast(
            str(session_id),
            {
                "type": "live.evidence",
                "session_id": str(session_id),
                "video_id": result["video_id"],
                "cv_backend": result["cv_backend"],
                "items": result["events"],
            },
        )
    return result


# --- WebSocket credentials -------------------------------------------------
# Browsers cannot set headers on a WebSocket handshake, and the previous
# `?token=<jwt>` query parameter leaked the 8-hour JWT into access logs and
# URLs. Clients now either send `Authorization: Bearer <jwt>` directly
# (non-browser clients) or fetch a one-time, 30-second ticket from
# POST /proctoring/video/ws-ticket and connect with `?ticket=<ticket>`.
_WS_TICKET_TTL_SECONDS = 30
_ws_tickets: dict[str, tuple[str, float]] = {}


def _gc_ws_tickets() -> None:
    now = time.monotonic()
    for stale in [k for k, (_, exp) in _ws_tickets.items() if exp < now]:
        _ws_tickets.pop(stale, None)


def _issue_ws_ticket(user: User) -> tuple[str, int]:
    ticket = secrets.token_urlsafe(32)
    _ws_tickets[ticket] = (str(user.id), time.monotonic() + _WS_TICKET_TTL_SECONDS)
    _gc_ws_tickets()
    return ticket, _WS_TICKET_TTL_SECONDS


def _consume_ws_ticket(ticket: str) -> Optional[str]:
    """Pop and validate a one-time ticket; returns the user id or None."""
    entry = _ws_tickets.pop(ticket, None)
    if entry is None:
        return None
    user_id, expires = entry
    if time.monotonic() > expires:
        return None
    return user_id


@router.post("/ws-ticket")
async def create_ws_ticket(current_user: User = Depends(require_teacher)):
    """Issue a one-time ticket for the alerts WebSocket (admin/teacher)."""
    ticket, ttl = _issue_ws_ticket(current_user)
    return {"ticket": ticket, "expires_in": ttl}


async def alerts_websocket(
    websocket: WebSocket,
    ticket: Optional[str] = Query(None),
    session_id: Optional[str] = Query(None),
):
    """Real-time alert stream for teachers/admins.

    Credentials never travel in the URL: clients pass
    `Authorization: Bearer <jwt>` (non-browser clients) or a one-time
    `?ticket=` obtained from POST /proctoring/video/ws-ticket (browser
    WebSocket clients, which cannot set headers).
    """
    user_id: Optional[str] = None
    auth_header = websocket.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        try:
            payload = decode_token(auth_header[7:].strip())
            user_id = payload.get("sub")
        except Exception:  # noqa: BLE001 - invalid/expired token
            user_id = None
    if user_id is None and ticket:
        user_id = _consume_ws_ticket(ticket)

    user = None
    if user_id:
        db = SessionLocal()
        try:
            user = db.get(User, user_id)
        finally:
            db.close()
    if user is None or user.archived_at is not None or user.role not in (
        "admin",
        "teacher",
    ):
        await websocket.close(code=1008)
        return

    channel = session_id or "*"
    await alert_hub.connect(websocket, channel)
    try:
        await websocket.send_json(
            {"type": "connected", "session_id": session_id, "channel": channel}
        )
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await alert_hub.disconnect(websocket, channel)
