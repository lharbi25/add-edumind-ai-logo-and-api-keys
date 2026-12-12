"""Personal AI Tutor API (M2): conversations, grounded turns, exercises, review plan,
teacher-managed assistants (LAMB pattern).
"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.auth import get_current_user, require_student, require_teacher
from backend.db import get_db
from backend.models import User
from backend.models_knowledge import TutorConversation
from backend.schemas import (
    AssistantCreate,
    AssistantUpdate,
    TutorConversationCreate,
    TutorMessageCreate,
)
from backend.tutoring import assistants as assistant_service
from backend.tutoring import tutor_service

router = APIRouter(prefix="/tutor", tags=["Tutor"])


def _tutor_error(exc) -> HTTPException:
    # nested codes (e.g. INVALID_CAPABILITY inside details) surface as the API code
    code = exc.details.get("code") if isinstance(exc.details, dict) else None
    if code in (None, "COURSE_NOT_FOUND"):
        code = exc.code
    if exc.code in ("ASSISTANT_NOT_FOUND", "CONVERSATION_NOT_FOUND"):
        code = exc.code
    return HTTPException(
        status_code=exc.status_code,
        detail={"code": code, "message": exc.message, "details": exc.details},
    )


# ---------------------------------------------------------------------------
# Student: conversations
# ---------------------------------------------------------------------------
@router.post("/conversations", status_code=status.HTTP_201_CREATED)
async def start_conversation(
    request: Request,
    payload: TutorConversationCreate,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    """Start a tutoring conversation for a course (optionally with a teacher
    assistant configuration); the opening turn is grounded and Socratic."""
    try:
        conversation = await tutor_service.start_conversation(
            db, current_user, payload.course_id, payload.assistant_id
        )
    except tutor_service.TutorError as exc:
        raise _tutor_error(exc) from exc
    except assistant_service.AssistantError as exc:
        raise _tutor_error(exc) from exc

    return {
        "id": str(conversation.id),
        "course_id": str(conversation.course_id),
        "assistant_id": str(conversation.assistant_id) if conversation.assistant_id else None,
        "title": conversation.title,
        "socratic_state": conversation.socratic_state,
        "messages": tutor_service.get_messages(db, current_user, conversation.id),
    }


@router.get("/conversations")
async def list_conversations(
    course_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    """List the student's own conversations only (data isolation)."""
    return tutor_service.list_conversations(db, current_user, course_id)


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return one conversation with all messages and citations."""
    try:
        tutor_service._own_conversation(db, current_user, conversation_id)
        messages = tutor_service.get_messages(db, current_user, conversation_id)
    except tutor_service.TutorError as exc:
        raise _tutor_error(exc) from exc
    conversation = db.get(TutorConversation, conversation_id)
    return {
        "id": str(conversation.id),
        "course_id": str(conversation.course_id),
        "assistant_id": str(conversation.assistant_id) if conversation.assistant_id else None,
        "title": conversation.title,
        "socratic_state": conversation.socratic_state,
        "messages": messages,
    }


@router.post("/conversations/{conversation_id}/messages")
async def send_message(
    request: Request,
    conversation_id: uuid.UUID,
    payload: TutorMessageCreate,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    """Send a student message; the tutor reply is grounded with citations and
    the Socratic state machine advances deterministically."""
    try:
        turn = await tutor_service.send_student_message(
            db, current_user, conversation_id, payload.text
        )
    except tutor_service.TutorError as exc:
        raise _tutor_error(exc) from exc
    return turn


# ---------------------------------------------------------------------------
# Student: exercises + spaced review
# ---------------------------------------------------------------------------
@router.post("/courses/{course_id}/exercise")
async def generate_exercise(
    request: Request,
    course_id: uuid.UUID,
    payload: dict,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    """Generate a personalized exercise targeting a weak concept."""
    try:
        return await tutor_service.generate_exercise(
            db, current_user, course_id, (payload or {}).get("focus_concept")
        )
    except tutor_service.TutorError as exc:
        raise _tutor_error(exc) from exc


@router.get("/courses/{course_id}/review-plan")
async def review_plan(
    course_id: uuid.UUID,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    """FSRS spaced-repetition plan over the course's concepts."""
    try:
        return tutor_service.review_plan(db, current_user, course_id)
    except tutor_service.TutorError as exc:
        raise _tutor_error(exc) from exc


# ---------------------------------------------------------------------------
# Teacher: managed assistants (LAMB pattern)
# ---------------------------------------------------------------------------
@router.get("/assistants")
async def list_assistants(
    course_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List teaching assistants (students see only active ones per course)."""
    items = assistant_service.list_assistants(db, course_id)
    if current_user.role == "student":
        items = [a for a in items if a["active"]]
    return {"total": len(items), "items": items}


@router.post("/assistants", status_code=status.HTTP_201_CREATED)
async def create_assistant(
    request: Request,
    payload: AssistantCreate,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Create a course assistant configuration (teacher-managed, LAMB pattern)."""
    try:
        assistant = assistant_service.create_assistant(
            db,
            current_user,
            payload.course_id,
            payload.name,
            payload.description,
            payload.difficulty_level,
            payload.teaching_instructions,
            payload.allowed_capabilities,
            payload.socratic_mode,
        )
    except assistant_service.AssistantError as exc:
        raise _tutor_error(exc) from exc
    return assistant_service._assistant_read(db, assistant)


@router.patch("/assistants/{assistant_id}")
async def update_assistant(
    request: Request,
    assistant_id: uuid.UUID,
    payload: AssistantUpdate,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Update an assistant configuration (revision semantics)."""
    fields = payload.model_dump(exclude_unset=True)
    try:
        assistant = assistant_service.update_assistant(
            db, current_user, assistant_id, **fields
        )
    except assistant_service.AssistantError as exc:
        raise _tutor_error(exc) from exc
    return assistant_service._assistant_read(db, assistant)


@router.get("/assistants/{assistant_id}")
async def get_assistant(
    assistant_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return assistant_service.get_assistant(db, assistant_id)
    except assistant_service.AssistantError as exc:
        raise _tutor_error(exc) from exc
