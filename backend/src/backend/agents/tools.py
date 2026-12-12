"""Deterministic tools available to the agents.

Tools are the only way an agent can touch the database or the outside world.
They are registered in an explicit allowlist: an agent declares the tools it
may call, and the orchestrator refuses any other name. A tool never executes
code or SQL coming from a language model.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Set
from uuid import UUID

from sqlalchemy.orm import Session

from backend.models import (
    Course,
    Document,
    Exam,
    ExamRegistration,
    ProctoringSession,
    Room,
    User,
)
from backend.services.allocation import compute_distribution
from backend.services.booking import create_booking, find_conflicting_booking


class ToolError(Exception):
    """A tool could not complete its work."""

    code = "TOOL_ERROR"

    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ToolNotAllowedError(ToolError):
    code = "TOOL_NOT_ALLOWED"


@dataclass
class ToolContext:
    """Everything a tool is allowed to see."""

    db: Session
    actor: Optional[User] = None
    payload: Dict[str, Any] = field(default_factory=dict)

    def get(self, key: str, default: Any = None) -> Any:
        return self.payload.get(key, default)

    def require(self, key: str) -> Any:
        if key not in self.payload or self.payload[key] in (None, ""):
            raise ToolError(f"Missing required parameter '{key}'")
        return self.payload[key]


@dataclass
class Tool:
    name: str
    fn: Callable[[ToolContext], dict]
    agents: Set[str]
    description: str
    writes: bool = False


TOOL_REGISTRY: Dict[str, Tool] = {}


def register_tool(
    name: str,
    agents: List[str],
    description: str,
    writes: bool = False,
):
    """Register a deterministic tool in the allowlist."""

    def decorator(fn: Callable[[ToolContext], dict]) -> Callable[[ToolContext], dict]:
        TOOL_REGISTRY[name] = Tool(
            name=name,
            fn=fn,
            agents=set(agents),
            description=description,
            writes=writes,
        )
        return fn

    return decorator


def get_tool(name: str) -> Tool:
    tool = TOOL_REGISTRY.get(name)
    if tool is None:
        raise ToolNotAllowedError(
            f"Tool '{name}' is not in the allowlist",
            {"tool": name, "allowed": sorted(TOOL_REGISTRY.keys())},
        )
    return tool


def call_tool(name: str, ctx: ToolContext, agent: Optional[str] = None) -> dict:
    """Execute an allowlisted tool on behalf of an agent."""
    tool = get_tool(name)
    if agent is not None and agent not in tool.agents:
        raise ToolNotAllowedError(
            f"Agent '{agent}' may not call tool '{name}'",
            {"tool": name, "agent": agent, "allowed_agents": sorted(tool.agents)},
        )
    return tool.fn(ctx)


def allowed_tools_for(agent: str) -> List[str]:
    return sorted(name for name, tool in TOOL_REGISTRY.items() if agent in tool.agents)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def parse_dt(value: Any) -> Optional[datetime]:
    """Parse an ISO 8601 datetime, tolerating a trailing 'Z'."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).replace("Z", "+00:00")
    return datetime.fromisoformat(text)


# ---------------------------------------------------------------------------
# Read-only tools
# ---------------------------------------------------------------------------
@register_tool(
    "select_rooms",
    ["room_agent"],
    "Select active rooms matching capacity, equipment and slot availability.",
)
def tool_select_rooms(ctx: ToolContext) -> dict:
    db = ctx.db
    min_capacity = int(ctx.get("min_capacity") or 0)
    camera_required = bool(ctx.get("camera_required"))
    student_count = ctx.get("student_count")
    start = parse_dt(ctx.get("start_time"))
    end = parse_dt(ctx.get("end_time"))

    rooms = (
        db.query(Room)
        .filter(Room.active.is_(True), Room.archived_at.is_(None))
        .order_by(Room.capacity.desc(), Room.code)
        .all()
    )

    selected: List[dict] = []
    rejected: List[dict] = []
    capacity_total = 0
    camera_rooms = 0

    for room in rooms:
        reason = None
        if min_capacity and room.capacity < min_capacity:
            reason = f"capacité {room.capacity} < minimum {min_capacity}"
        elif camera_required and not room.camera:
            reason = "pas de caméra"
        elif start and end:
            conflict = find_conflicting_booking(db, room.id, start, end)
            if conflict:
                reason = "créneau déjà réservé"

        if reason:
            rejected.append({"code": room.code, "reason": reason})
            continue

        if student_count and capacity_total >= int(student_count):
            rejected.append(
                {
                    "code": room.code,
                    "reason": "capacité déjà suffisante pour l'effectif demandé",
                }
            )
            continue

        selected.append(
            {
                "id": str(room.id),
                "code": room.code,
                "building": room.building,
                "capacity": room.capacity,
                "camera": room.camera,
                "features": list(room.features or []),
            }
        )
        capacity_total += room.capacity
        if room.camera:
            camera_rooms += 1

    return {
        "rooms": selected,
        "rejected": rejected,
        "capacity_total": capacity_total,
        "camera_rooms": camera_rooms,
    }


@register_tool(
    "check_room_availability",
    ["room_agent"],
    "Check whether a room is free during a time window.",
)
def tool_check_room_availability(ctx: ToolContext) -> dict:
    room_code = ctx.get("room_code")
    room = ctx.db.query(Room).filter(Room.code == room_code).first()
    if room is None:
        raise ToolError(f"Room '{room_code}' not found", {"room_code": room_code})

    start = parse_dt(ctx.get("start_time"))
    end = parse_dt(ctx.get("end_time"))
    if not start or not end:
        return {"room_code": room_code, "available": None, "conflict": None}

    conflict = find_conflicting_booking(ctx.db, room.id, start, end)
    return {
        "room_code": room_code,
        "available": conflict is None,
        "conflict": (
            {
                "booking_id": str(conflict.id),
                "start_time": conflict.start_time.isoformat(),
                "end_time": conflict.end_time.isoformat(),
            }
            if conflict
            else None
        ),
    }


@register_tool(
    "compute_allocation",
    ["allocation_agent"],
    "Compute the deterministic seating distribution for an exam without writing.",
)
def tool_compute_allocation(ctx: ToolContext) -> dict:
    exam_id = UUID(str(ctx.require("exam_id")))
    room_codes = ctx.get("room_codes")
    distribution = compute_distribution(ctx.db, exam_id, room_codes)

    per_room = []
    for room in distribution["rooms"]:
        assigned = sum(
            1 for a in distribution["assignments"] if a["room_code"] == room.code
        )
        per_room.append(
            {"room_code": room.code, "capacity": room.capacity, "assigned": assigned}
        )

    groups = sorted({r.group_label for r in distribution["registrations"] if r.group_label})
    return {
        "registered": len(distribution["registrations"]),
        "assigned": distribution["assigned"],
        "unassigned": distribution["unassigned"],
        "total_capacity": distribution["total_capacity"],
        "per_room": per_room,
        "groups": groups,
        "room_codes": [r.code for r in distribution["rooms"]],
    }


@register_tool(
    "estimate_allocation",
    ["allocation_agent"],
    "Project the seating distribution from an expected headcount and a room list.",
)
def tool_estimate_allocation(ctx: ToolContext) -> dict:
    """Estimate a distribution without an existing exam (planning phase)."""
    student_count = int(ctx.get("student_count") or 0)
    room_codes = ctx.get("room_codes") or []

    rooms = (
        ctx.db.query(Room)
        .filter(Room.code.in_(room_codes), Room.active.is_(True))
        .order_by(Room.code)
        .all()
        if room_codes
        else []
    )
    total_capacity = sum(r.capacity for r in rooms)
    assigned = min(student_count, total_capacity)

    per_room = []
    remaining = assigned
    for room in rooms:
        assigned_here = min(room.capacity, remaining)
        per_room.append(
            {"room_code": room.code, "capacity": room.capacity, "assigned": assigned_here}
        )
        remaining -= assigned_here

    return {
        "registered": student_count,
        "assigned": assigned,
        "unassigned": max(0, student_count - assigned),
        "total_capacity": total_capacity,
        "per_room": per_room,
        "groups": _projected_groups(ctx, student_count),
        "room_codes": [r.code for r in rooms],
    }


def _projected_groups(ctx: ToolContext, student_count: int) -> List[str]:
    """Distinct group labels of the students that would be registered."""
    if not student_count:
        return []
    students = (
        ctx.db.query(User)
        .filter(User.role == "student", User.archived_at.is_(None))
        .order_by(User.email)
        .limit(student_count)
        .all()
    )
    return sorted({s.group_label for s in students if s.group_label})


@register_tool(
    "verify_camera_coverage",
    ["proctoring_agent"],
    "Verify camera coverage for a set of rooms and report non-biometric signals.",
)
def tool_verify_camera_coverage(ctx: ToolContext) -> dict:
    room_codes = ctx.get("room_codes") or []
    rooms = ctx.db.query(Room).filter(Room.code.in_(room_codes)).all() if room_codes else []
    with_camera = [r for r in rooms if r.camera]
    without_camera = [r for r in rooms if not r.camera]
    return {
        "cameras_available": len(with_camera),
        "cameras_required": len(rooms),
        "rooms_without_camera": [r.code for r in without_camera],
        "room_codes": [r.code for r in rooms],
    }


@register_tool(
    "get_exam_context",
    ["orchestrator", "allocation_agent", "proctoring_agent"],
    "Read the exam, its registrations and the room catalogue.",
)
def tool_get_exam_context(ctx: ToolContext) -> dict:
    exam_id = UUID(str(ctx.require("exam_id")))
    exam = ctx.db.get(Exam, exam_id)
    if exam is None:
        raise ToolError(f"Exam '{exam_id}' not found", {"exam_id": str(exam_id)})

    registrations = (
        ctx.db.query(ExamRegistration)
        .filter(ExamRegistration.exam_id == exam_id)
        .all()
    )
    course = ctx.db.get(Course, exam.course_id) if exam.course_id else None
    rooms = (
        ctx.db.query(Room)
        .filter(Room.active.is_(True), Room.archived_at.is_(None))
        .order_by(Room.code)
        .all()
    )
    return {
        "exam_id": str(exam.id),
        "title": exam.title,
        "status": exam.status,
        "starts_at": exam.starts_at.isoformat(),
        "duration_min": exam.duration_min,
        "course_code": course.code if course else None,
        "registered": len(registrations),
        "total_capacity": sum(r.capacity for r in rooms),
        "rooms": [
            {
                "id": str(r.id),
                "code": r.code,
                "building": r.building,
                "capacity": r.capacity,
                "camera": r.camera,
                "features": list(r.features or []),
            }
            for r in rooms
        ],
    }


@register_tool(
    "get_course_context",
    ["learning_agent"],
    "Read a course, its documents and the available chunks.",
)
def tool_get_course_context(ctx: ToolContext) -> dict:
    course_id = ctx.get("course_id")
    course = ctx.db.query(Course).filter(Course.code == course_id).first()
    if course is None:
        raise ToolError(f"Course '{course_id}' not found", {"course_id": course_id})

    documents = (
        ctx.db.query(Document)
        .filter(Document.course_id == course.id, Document.status == "active")
        .all()
    )
    return {
        "course_id": str(course.id),
        "code": course.code,
        "title": course.title,
        "description": course.description or "",
        "documents": [d.title for d in documents],
    }


# ---------------------------------------------------------------------------
# Write tools (only reachable after human approval)
# ---------------------------------------------------------------------------
@register_tool(
    "create_room_booking",
    ["room_agent"],
    "Book a room for a time window. Writes to the database.",
    writes=True,
)
def tool_create_room_booking(ctx: ToolContext) -> dict:
    room_code = ctx.require("room_code")
    start = parse_dt(ctx.require("start_time"))
    end = parse_dt(ctx.require("end_time"))

    room = ctx.db.query(Room).filter(Room.code == room_code).first()
    if room is None:
        raise ToolError(f"Room '{room_code}' not found", {"room_code": room_code})

    booking = create_booking(ctx.db, ctx.actor, room.id, start, end)
    return {
        "booking_id": str(booking.id),
        "room_code": room.code,
        "room_id": str(room.id),
        "start_time": booking.start_time.isoformat(),
        "end_time": booking.end_time.isoformat(),
        "status": booking.status,
    }


@register_tool(
    "create_exam_with_registrations",
    ["orchestrator"],
    "Create an exam and register its students. Writes to the database.",
    writes=True,
)
def tool_create_exam_with_registrations(ctx: ToolContext) -> dict:
    title = ctx.require("title")
    starts_at = parse_dt(ctx.require("starts_at"))
    duration_min = int(ctx.get("duration_min") or 90)
    course_id = ctx.get("course_id")
    student_count = int(ctx.get("student_count") or 0)
    student_ids = ctx.get("student_ids")

    course = None
    if course_id:
        course = ctx.db.query(Course).filter(Course.code == course_id).first()
        if course is None:
            raise ToolError(f"Course '{course_id}' not found", {"course_id": course_id})

    if student_ids:
        students = (
            ctx.db.query(User)
            .filter(User.id.in_([UUID(str(sid)) for sid in student_ids]))
            .order_by(User.email)
            .all()
        )
    else:
        students = (
            ctx.db.query(User)
            .filter(User.role == "student", User.archived_at.is_(None))
            .order_by(User.email)
            .limit(student_count)
            .all()
        )

    exam = Exam(
        course_id=course.id if course else None,
        title=title,
        starts_at=starts_at,
        duration_min=duration_min,
        status=ctx.get("status") or "draft",
        created_by=ctx.actor.id if ctx.actor else None,
    )
    ctx.db.add(exam)
    ctx.db.flush()

    for student in students:
        ctx.db.add(
            ExamRegistration(
                exam_id=exam.id,
                user_id=student.id,
                group_label=student.group_label,
            )
        )
    ctx.db.flush()

    return {
        "exam_id": str(exam.id),
        "title": exam.title,
        "registered": len(students),
        "course_code": course.code if course else None,
    }


@register_tool(
    "apply_allocation",
    ["allocation_agent"],
    "Persist the deterministic seating plan for an exam. Writes to the database.",
    writes=True,
)
def tool_apply_allocation(ctx: ToolContext) -> dict:
    from backend.services.allocation import allocate_students

    exam_id = UUID(str(ctx.require("exam_id")))
    room_codes = ctx.get("room_codes")
    allocations = allocate_students(ctx.db, exam_id, room_codes)
    return {
        "exam_id": str(exam_id),
        "allocated": len(allocations),
        "room_codes": room_codes or [],
    }


@register_tool(
    "open_proctoring_sessions",
    ["proctoring_agent"],
    "Open proctoring sessions for the allocated rooms of an exam.",
    writes=True,
)
def tool_open_proctoring_sessions(ctx: ToolContext) -> dict:
    exam_id = UUID(str(ctx.require("exam_id")))
    room_codes = ctx.get("room_codes") or []
    retention_days = int(ctx.get("retention_days") or 7)

    exam = ctx.db.get(Exam, exam_id)
    if exam is None:
        raise ToolError(f"Exam '{exam_id}' not found", {"exam_id": str(exam_id)})

    opened = []
    for code in room_codes:
        room = ctx.db.query(Room).filter(Room.code == code).first()
        if room is None:
            continue
        session = ProctoringSession(
            exam_id=exam_id,
            room_id=room.id,
            source=f"session-{room.code.lower()}-{exam_id}",
            retention_until=datetime.now().astimezone() + timedelta(days=retention_days),
            started_at=None,
        )
        ctx.db.add(session)
        ctx.db.flush()
        opened.append({"session_id": str(session.id), "room_code": room.code})

    return {"exam_id": str(exam_id), "sessions": opened}
