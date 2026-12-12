"""Teacher-managed course assistants (LAMB scenario pattern, re-implemented).

Pattern source (studied, not copied — GPL-3.0 project):
  Lamb-Project/lamb @ 84abe48a0e0032a7bbe8547c9a712a5b1eb078e1
  backend/lamb/aac/learning_scenarios.py (ScenarioStore: per-owner scenario
  storage with revision, validation, default selection, archived flag)

Semantics kept: teachers own their assistants, validation guards the fields,
only non-archived active assistants are offered to students. Storage is
PostgreSQL (`teacher_assistants`) instead of LAMB's JSON files — no GPL code
is copied (see docs/DECISIONS.md).
"""
import uuid
from typing import List, Optional

from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.models import Course, User
from backend.models_knowledge import TeacherAssistant


class AssistantError(Exception):
    code = "ASSISTANT_ERROR"
    status_code = 400

    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class AssistantNotFound(AssistantError):
    code = "ASSISTANT_NOT_FOUND"
    status_code = 404


ALLOWED_CAPABILITIES = {"explain", "quiz", "socratic", "exercise"}
ALLOWED_LEVELS = {"beginner", "intermediate", "advanced"}
MAX_INSTRUCTIONS = 2000


def validate_assistant(
    name: str,
    difficulty_level: str,
    allowed_capabilities: List[str],
    teaching_instructions: Optional[str],
) -> None:
    """LAMB-style field validation (title/links limits → our equivalents)."""
    if not name or not name.strip():
        raise AssistantError("Assistant name is required", {"code": "NAME_REQUIRED"})
    if difficulty_level not in ALLOWED_LEVELS:
        raise AssistantError(
            f"difficulty_level must be one of {sorted(ALLOWED_LEVELS)}",
            {"code": "INVALID_LEVEL"},
        )
    invalid = set(allowed_capabilities) - ALLOWED_CAPABILITIES
    if invalid:
        raise AssistantError(
            f"Unknown capabilities: {sorted(invalid)}",
            {"code": "INVALID_CAPABILITY", "allowed": sorted(ALLOWED_CAPABILITIES)},
        )
    if teaching_instructions and len(teaching_instructions) > MAX_INSTRUCTIONS:
        raise AssistantError(
            f"Teaching instructions exceed {MAX_INSTRUCTIONS} characters",
            {"code": "INSTRUCTIONS_TOO_LONG"},
        )


def create_assistant(
    db: Session,
    teacher: User,
    course_id: uuid.UUID,
    name: str,
    description: Optional[str],
    difficulty_level: str,
    teaching_instructions: Optional[str],
    allowed_capabilities: List[str],
    socratic_mode: bool = True,
) -> TeacherAssistant:
    course = db.get(Course, course_id)
    if course is None or course.archived_at is not None:
        raise AssistantError("Course not found", {"code": "COURSE_NOT_FOUND"})
    validate_assistant(name, difficulty_level, allowed_capabilities, teaching_instructions)

    existing = (
        db.query(TeacherAssistant)
        .filter(TeacherAssistant.course_id == course_id, TeacherAssistant.name == name.strip())
        .first()
    )
    if existing is not None:
        raise AssistantError(
            "An assistant with this name already exists for the course",
            {"code": "ASSISTANT_EXISTS"},
        )

    assistant = TeacherAssistant(
        course_id=course_id,
        created_by=teacher.id,
        name=name.strip(),
        description=description,
        difficulty_level=difficulty_level,
        teaching_instructions=teaching_instructions,
        allowed_capabilities=allowed_capabilities or ["explain", "socratic"],
        socratic_mode=socratic_mode,
    )
    db.add(assistant)
    db.flush()
    log_audit(
        db,
        teacher,
        "TEACHING_ASSISTANT_CREATED",
        "teacher_assistant",
        assistant.id,
        {
            "course_id": str(course_id),
            "name": assistant.name,
            "difficulty_level": difficulty_level,
            "capabilities": assistant.allowed_capabilities,
        },
    )
    db.commit()
    db.refresh(assistant)
    return assistant


def update_assistant(
    db: Session,
    teacher: User,
    assistant_id: uuid.UUID,
    **fields,
) -> TeacherAssistant:
    assistant = db.get(TeacherAssistant, assistant_id)
    if assistant is None or assistant.archived_at is not None:
        raise AssistantNotFound("Assistant not found")

    name = fields.get("name", assistant.name)
    difficulty_level = fields.get("difficulty_level", assistant.difficulty_level)
    capabilities = fields.get("allowed_capabilities", assistant.allowed_capabilities)
    instructions = fields.get("teaching_instructions", assistant.teaching_instructions)
    validate_assistant(name, difficulty_level, capabilities, instructions)

    assistant.name = name.strip()
    assistant.description = fields.get("description", assistant.description)
    assistant.difficulty_level = difficulty_level
    assistant.teaching_instructions = instructions
    assistant.allowed_capabilities = capabilities
    assistant.socratic_mode = fields.get("socratic_mode", assistant.socratic_mode)
    assistant.active = fields.get("active", assistant.active)
    log_audit(
        db,
        teacher,
        "TEACHING_ASSISTANT_UPDATED",
        "teacher_assistant",
        assistant.id,
        {"fields": sorted(fields.keys())},
    )
    db.commit()
    db.refresh(assistant)
    return assistant


def list_assistants(db: Session, course_id: Optional[uuid.UUID] = None) -> List[dict]:
    query = db.query(TeacherAssistant).filter(TeacherAssistant.archived_at.is_(None))
    if course_id:
        query = query.filter(TeacherAssistant.course_id == course_id)
    assistants = query.order_by(TeacherAssistant.created_at.desc()).all()
    return [_assistant_read(db, a) for a in assistants]


def get_assistant(db: Session, assistant_id: uuid.UUID) -> dict:
    assistant = db.get(TeacherAssistant, assistant_id)
    if assistant is None or assistant.archived_at is not None:
        raise AssistantNotFound("Assistant not found")
    return _assistant_read(db, assistant)


def _assistant_read(db: Session, assistant: TeacherAssistant) -> dict:
    course = db.get(Course, assistant.course_id)
    return {
        "id": str(assistant.id),
        "course_id": str(assistant.course_id),
        "course_code": course.code if course else None,
        "created_by": str(assistant.created_by),
        "name": assistant.name,
        "description": assistant.description,
        "difficulty_level": assistant.difficulty_level,
        "teaching_instructions": assistant.teaching_instructions,
        "allowed_capabilities": list(assistant.allowed_capabilities or []),
        "socratic_mode": assistant.socratic_mode,
        "active": assistant.active,
        "created_at": assistant.created_at.isoformat(),
    }
