"""Pydantic request/response schemas."""
import uuid
from datetime import datetime, time, date
from typing import Optional, List, Literal

from pydantic import BaseModel, EmailStr, Field, ConfigDict


# -----------------------------------------------------------------------------
# Auth
# -----------------------------------------------------------------------------
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    user_id: Optional[uuid.UUID] = None
    role: Optional[str] = None


class LoginRequest(BaseModel):
    email: str
    password: str


# -----------------------------------------------------------------------------
# Users
# -----------------------------------------------------------------------------
class UserBase(BaseModel):
    email: EmailStr
    full_name: str
    role: str
    group_label: Optional[str] = None


class UserCreate(UserBase):
    password: str


class UserUpdateRole(BaseModel):
    role: str


class UserRead(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    archived_at: Optional[datetime] = None


class UserMe(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    role: str
    group_label: Optional[str] = None


# -----------------------------------------------------------------------------
# Rooms
# -----------------------------------------------------------------------------
class RoomBase(BaseModel):
    code: str
    building: str
    capacity: int = Field(gt=0)
    features: List[str] = []
    camera: bool = False
    active: bool = True


class RoomRead(RoomBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime


class RoomAvailabilityRead(RoomRead):
    available: Optional[bool] = None


# -----------------------------------------------------------------------------
# Bookings
# -----------------------------------------------------------------------------
class BookingConflictDetail(BaseModel):
    room_id: uuid.UUID
    requested_start: datetime
    requested_end: datetime
    conflicting_booking_id: Optional[uuid.UUID] = None
    conflicting_start: Optional[datetime] = None
    conflicting_end: Optional[datetime] = None



class RoomBookingCreate(BaseModel):
    room_id: uuid.UUID
    start_time: datetime
    end_time: datetime
    booking_date: Optional[date] = None


class RoomBookingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    room_id: uuid.UUID
    booked_by: Optional[uuid.UUID]
    booking_date: date
    start_time: datetime
    end_time: datetime
    status: str


# -----------------------------------------------------------------------------
# Exams
# -----------------------------------------------------------------------------
class ExamBase(BaseModel):
    title: str
    starts_at: datetime
    duration_min: int = Field(gt=0)
    status: str = "draft"


class ExamRead(ExamBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: Optional[uuid.UUID]
    created_by: Optional[uuid.UUID]
    created_at: datetime
    # Source examination when this exam was generated as a variant
    # (variant_of_exam_id in the exams table); absent on original exams.
    variant_of_exam_id: Optional[uuid.UUID] = None


class ExamCreate(ExamBase):
    course_id: Optional[uuid.UUID] = None


# -----------------------------------------------------------------------------
# Exam registrations
# -----------------------------------------------------------------------------
class ExamRegistrationCreate(BaseModel):
    user_ids: List[uuid.UUID]


class ExamRegistrationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    exam_id: uuid.UUID
    user_id: uuid.UUID
    group_label: Optional[str] = None
    registered_at: datetime


# -----------------------------------------------------------------------------
# Allocations
# -----------------------------------------------------------------------------
class SeatRead(BaseModel):
    seat_label: str
    user_id: uuid.UUID
    full_name: str
    group_label: Optional[str] = None


class RoomSeatingRead(BaseModel):
    room_id: uuid.UUID
    room_code: str
    capacity: int
    seats: List[SeatRead]


class SeatingPlanRead(BaseModel):
    exam_id: uuid.UUID
    exam_title: str
    total_students: int
    rooms: List[RoomSeatingRead]


class AllocationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    exam_id: uuid.UUID
    user_id: uuid.UUID
    room_id: uuid.UUID
    room_code: str
    seat_label: str
    group_label: Optional[str] = None
    full_name: str


# -----------------------------------------------------------------------------
# Agent plans (orchestrator)
# -----------------------------------------------------------------------------
class AgentPlanCreate(BaseModel):
    intent: Optional[str] = None
    text: str
    payload: dict = {}


class AgentPlanApproval(BaseModel):
    decision: Literal["approve", "reject"]
    comment: Optional[str] = None


# -----------------------------------------------------------------------------
# Learning: courses, summaries, mock exams, attempts, progress
# -----------------------------------------------------------------------------
class CourseRead(BaseModel):
    id: uuid.UUID
    code: str
    title: str
    description: Optional[str] = None
    documents: int = 0


class QaPair(BaseModel):
    question: str
    answer: str


class Flashcard(BaseModel):
    front: str
    back: str


class CourseSummaryRead(BaseModel):
    course_id: str
    course_code: str
    course_title: str
    key_concepts: List[str] = []
    qa: List[QaPair] = []
    flashcards: List[Flashcard] = []
    sources: List[str] = []
    generation: Optional[dict] = None


class MockExamGenerateRequest(BaseModel):
    course_code: str
    question_count: int = Field(default=10, ge=1, le=20)


class MockQuestionRead(BaseModel):
    id: str
    type: str
    text: str
    options: Optional[List[str]] = None
    weight: float = 1
    concept: Optional[str] = None
    source: Optional[str] = None


class MockExamRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    title: str
    blueprint: dict
    questions: List[MockQuestionRead] = []
    created_at: datetime


class MockAttemptSubmit(BaseModel):
    """Answers keyed by question id. MCQ: index; open: free text."""

    answers: dict


class QuestionFeedbackRead(BaseModel):
    question_id: str
    type: str
    text: str
    submitted: object = None
    correct: bool
    earned: float
    max: float
    justification: str


class MockAttemptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    mock_exam_id: uuid.UUID
    user_id: uuid.UUID
    score: Optional[float] = None
    max_score: Optional[int] = None
    feedback: List[dict] = []
    weaknesses: List[str] = []
    recommendation: Optional[str] = None
    created_at: datetime


class ProgressConceptRead(BaseModel):
    course_code: Optional[str] = None
    concept: str
    score: float
    updated_at: Optional[str] = None


class ProgressRead(BaseModel):
    user_id: str
    overall_mastery: float
    concepts: List[dict] = []
    weaknesses: List[str] = []
    recommendation: str
    attempts: List[dict] = []


# -----------------------------------------------------------------------------
# Proctoring: sessions, incidents, review, reports
# -----------------------------------------------------------------------------
class ProctoringSessionRead(BaseModel):
    id: str
    exam_id: str
    room_code: Optional[str] = None
    source: str
    retention_until: str
    started_at: Optional[str] = None
    ended_at: Optional[str] = None
    pending_incidents: int = 0
    created_at: Optional[str] = None


class ProctoringSessionCreate(BaseModel):
    exam_id: uuid.UUID
    room_id: uuid.UUID
    source: str
    retention_days: int = Field(default=7, ge=1, le=7)
    consent_recorded: bool = True


class ProctoringIncidentRead(BaseModel):
    id: str
    session_id: str
    exam_id: Optional[str] = None
    exam_title: Optional[str] = None
    room_code: Optional[str] = None
    type: str
    severity: str
    confidence: Optional[float] = None
    clip_ref: Optional[str] = None
    seat_label: Optional[str] = None
    status: str
    reviewer_id: Optional[str] = None
    reviewed_at: Optional[str] = None
    created_at: Optional[str] = None


class ProctoringIncidentDetailRead(ProctoringIncidentRead):
    decision_comment: Optional[str] = None
    allowed_decisions: List[str] = []


class IncidentReviewDecision(BaseModel):
    """The only human decision allowed on an incident."""

    decision: Literal["confirmed", "dismissed"]
    comment: str


class SessionReportRead(BaseModel):
    exam_id: str
    exam_title: str
    total_incidents: int
    sessions: int
    by_type: dict
    by_room: dict
    by_status: dict
    privacy: str


# -----------------------------------------------------------------------------
# Audit
# -----------------------------------------------------------------------------
class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_id: Optional[uuid.UUID]
    action: str
    entity: str
    entity_id: Optional[uuid.UUID]
    payload: dict
    created_at: datetime


class AuditLogList(BaseModel):
    total: int
    items: List[AuditLogRead] = []


# -----------------------------------------------------------------------------
# Errors
# -----------------------------------------------------------------------------
class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Optional[dict] = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


# -----------------------------------------------------------------------------
# Tutor (M2): conversations, messages, assistants
# -----------------------------------------------------------------------------
class TutorConversationCreate(BaseModel):
    course_id: uuid.UUID
    assistant_id: Optional[uuid.UUID] = None


class TutorMessageCreate(BaseModel):
    text: str = Field(min_length=1)


class AssistantCreate(BaseModel):
    course_id: uuid.UUID
    name: str = Field(min_length=1, max_length=120)
    description: Optional[str] = None
    difficulty_level: Literal["beginner", "intermediate", "advanced"] = "intermediate"
    teaching_instructions: Optional[str] = None
    allowed_capabilities: List[str] = ["explain", "socratic"]
    socratic_mode: bool = True


class AssistantUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = None
    difficulty_level: Optional[Literal["beginner", "intermediate", "advanced"]] = None
    teaching_instructions: Optional[str] = None
    allowed_capabilities: Optional[List[str]] = None
    socratic_mode: Optional[bool] = None
    active: Optional[bool] = None
