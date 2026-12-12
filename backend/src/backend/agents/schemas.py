"""Structured schemas for the agentic layer.

Every agent output is validated against one of these models before it is
presented or applied. A payload that does not validate is rejected: the step
is marked as failed and no side effect is produced (AC-I3).
"""
from typing import Any, Dict, List, Optional
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Status vocabularies
# ---------------------------------------------------------------------------
class StepStatus:
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    AWAITING_APPROVAL = "awaiting_approval"
    SKIPPED = "skipped"
    REJECTED = "rejected"
    CANCELLED = "cancelled"

    ALL = (
        PENDING,
        RUNNING,
        SUCCEEDED,
        FAILED,
        AWAITING_APPROVAL,
        SKIPPED,
        REJECTED,
        CANCELLED,
    )


class PlanStatus:
    DRAFT = "draft"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTING = "executing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

    ALL = (
        DRAFT,
        AWAITING_APPROVAL,
        APPROVED,
        REJECTED,
        EXECUTING,
        COMPLETED,
        FAILED,
        CANCELLED,
    )


class Intent:
    """Supported orchestration intents."""

    PLAN_EXAM = "planifier_examen"
    BOOK_ROOM = "reserver_salle"
    PROCTORING = "surveillance"
    LEARNING = "apprentissage"
    UNKNOWN = "inconnu"

    ALL = (PLAN_EXAM, BOOK_ROOM, PROCTORING, LEARNING, UNKNOWN)


class AgentName:
    """Canonical agent identifiers used in the plan trace."""

    ORCHESTRATOR = "orchestrator"
    ROOM = "room_agent"
    ALLOCATION = "allocation_agent"
    PROCTORING = "proctoring_agent"
    LEARNING = "learning_agent"

    ALL = (ORCHESTRATOR, ROOM, ALLOCATION, PROCTORING, LEARNING)


# ---------------------------------------------------------------------------
# Agent output models
# ---------------------------------------------------------------------------
class IntentClassification(BaseModel):
    intent: str
    confidence: float = Field(ge=0.0, le=1.0)
    matched_keywords: List[str] = []
    rationale: str = ""
    source: str = "deterministic_router"


class RoomCandidate(BaseModel):
    id: str
    code: str
    building: str
    capacity: int
    camera: bool
    features: List[str] = []


class RoomRejection(BaseModel):
    code: str
    reason: str


class RoomSelectionOutput(BaseModel):
    selected: List[RoomCandidate] = []
    rejected: List[RoomRejection] = []
    capacity_total: int = 0
    camera_rooms: int = 0
    strategy: str = "capacite_d’abord"
    rationale: str = ""


class RoomAllocationSummary(BaseModel):
    room_code: str
    capacity: int
    assigned: int


class AllocationProposalOutput(BaseModel):
    strategy: str
    assigned: int = 0
    unassigned: int = 0
    rooms_used: List[str] = []
    per_room: List[RoomAllocationSummary] = []
    rationale: str = ""
    unmet_constraints: List[str] = []


class CoverageVerificationOutput(BaseModel):
    cameras_available: int = 0
    cameras_required: int = 0
    fallback: Optional[str] = None
    non_biometric_signals: List[str] = []
    notes: str = ""
    disciplinary_conclusion_refused: bool = True


class CourseSummaryOutput(BaseModel):
    key_concepts: List[str] = []
    qa: List[Dict[str, str]] = []
    flashcards: List[Dict[str, str]] = []
    sources: List[str] = []


class PlanConsolidationOutput(BaseModel):
    total_steps: int = 0
    agents_used: List[str] = []
    attention_points: List[str] = []
    requires_human_approval: bool = True
    final_result: str = ""


class PlanSelectionOutput(BaseModel):
    intent: str
    agents: List[str] = []
    actions: List[str] = []
    requires_human_approval: bool = True
    rationale: str = ""


class ExamCreatedOutput(BaseModel):
    exam_id: str
    title: str = ""
    registered: int = 0
    rationale: str = ""


# ---------------------------------------------------------------------------
# Plan structures
# ---------------------------------------------------------------------------
class PlanStepError(BaseModel):
    code: str
    message: str
    details: Optional[Dict[str, Any]] = None


class PlanStep(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agent: str
    action: str
    description: str
    status: str = StepStatus.PENDING
    requires_approval: bool = False
    depends_on: List[int] = []
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    duration_ms: Optional[float] = None
    output: Optional[Dict[str, Any]] = None
    error: Optional[PlanStepError] = None


class TraceEvent(BaseModel):
    at: str
    event: str
    step_id: Optional[int] = None
    agent: Optional[str] = None
    action: Optional[str] = None
    status: Optional[str] = None
    detail: Optional[Dict[str, Any]] = None


class PlanRead(BaseModel):
    """Public representation of a plan, matching the spec §6.6 payload."""

    model_config = ConfigDict(from_attributes=True)

    plan_id: str
    intent: str
    request_text: str
    status: str
    steps: List[PlanStep] = []
    attention_points: List[str] = []
    requires_human_approval: bool = True
    payload: Dict[str, Any] = {}
    trace: List[TraceEvent] = []
    created_by: Optional[str] = None
    approved_by: Optional[str] = None
    approval_comment: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    llm_mode: str = "offline"
