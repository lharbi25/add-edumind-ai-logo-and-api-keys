"""Acceptance tests for the agentic orchestrator (Block 2)."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.agents.orchestrator import classify_intent
from backend.agents.schemas import Intent
from backend.agents.tools import (
    TOOL_REGISTRY,
    ToolContext,
    ToolNotAllowedError,
    call_tool,
)
from backend.db import SessionLocal
from backend.main import app
from backend.models import (
    AgentPlan,
    Allocation,
    AuditLog,
    Exam,
    Room,
    RoomBooking,
)

client = TestClient(app)

TEST_DATE = "2031-04-15"
TEST_TEXT = "Organise l'examen de test automatisé pour 30 étudiants."


def _provider_stub(mode: str):
    """A minimal stand-in for `llm_config` with a hosted provider enabled."""
    return SimpleNamespace(
        mode=mode,
        provider_name=mode,
        model_for=lambda provider: f"test-model-{provider}",
    )


def _db() -> Session:
    return SessionLocal()


@pytest.fixture
def admin_token():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@edumind.demo", "password": "demo-admin-48"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


@pytest.fixture
def teacher_token():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "teacher@edumind.demo", "password": "demo-teacher-48"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


@pytest.fixture
def student_token():
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "student@edumind.demo", "password": "demo-student-48"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


@pytest.fixture
def headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture(autouse=True)
def cleanup():
    """Remove everything the orchestrator tests create.

    Only the rows created by the tests are removed: the seeded proctoring
    sessions and incidents must survive (they are cascaded from the seeded
    exams, which the tests never touch).
    """
    yield
    db = _db()
    try:
        db.query(AgentPlan).delete(synchronize_session=False)
        # The exams created by the orchestrator cascade to their allocations,
        # registrations and proctoring sessions.
        db.query(Exam).filter(Exam.title.like("Examen — %")).delete(
            synchronize_session=False
        )
        db.query(RoomBooking).filter(
            RoomBooking.booking_date == datetime.fromisoformat(TEST_DATE).date()
        ).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def _payload(**overrides):
    payload = {
        "date": TEST_DATE,
        "start_time": "08:00",
        "duration_min": 60,
        "student_count": 30,
        "min_capacity": 30,
        "camera_required": False,
        "course_id": "DB201",
    }
    payload.update(overrides)
    return payload


def _create_plan(headers, **overrides):
    response = client.post(
        "/api/v1/agents/plans",
        headers=headers,
        json={"text": TEST_TEXT, "payload": _payload(**overrides)},
    )
    assert response.status_code == 201, response.text
    return response.json()


# ---------------------------------------------------------------------------
# AC-I1 — a natural-language intent produces a traceable plan of >= 3 steps
# ---------------------------------------------------------------------------
def test_intent_produces_plan(headers):
    plan = _create_plan(headers)

    assert plan["plan_id"]
    assert plan["status"] == "awaiting_approval"
    assert plan["intent"] == Intent.PLAN_EXAM
    assert len(plan["steps"]) >= 3

    actions = [s["action"] for s in plan["steps"]]
    assert "classer_intention" in actions
    assert "select_rooms" in actions
    assert "propose_allocation" in actions
    assert "verify_coverage" in actions


def test_plan_trace_fields(headers):
    plan = _create_plan(headers)

    for step in plan["steps"]:
        assert step["id"]
        assert step["agent"]
        assert step["action"]
        assert step["status"] == "succeeded"
        assert step["duration_ms"] is not None
        assert step["output"] is not None

    assert plan["trace"]
    assert all("at" in event and "event" in event for event in plan["trace"])


def test_agent_selection_for_each_intent(headers):
    plan = _create_plan(headers)
    agents = {s["agent"] for s in plan["steps"]}
    assert "room_agent" in agents
    assert "allocation_agent" in agents
    assert "proctoring_agent" in agents


def test_intent_router_is_deterministic():
    assert classify_intent(TEST_TEXT)["intent"] == Intent.PLAN_EXAM
    assert classify_intent("Réserve la salle S101 demain matin")["intent"] == Intent.BOOK_ROOM
    assert classify_intent("Vérifie la surveillance des salles")["intent"] == Intent.PROCTORING
    assert classify_intent("Résume le cours DB201")["intent"] == Intent.LEARNING
    assert classify_intent("Bonjour")["intent"] == Intent.UNKNOWN


def test_trace_endpoint(headers):
    plan = _create_plan(headers)
    response = client.get(
        f"/api/v1/agents/plans/{plan['plan_id']}/trace",
        headers=headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["plan_id"] == plan["plan_id"]
    assert data["llm_mode"] == "offline"
    assert len(data["trace"]) >= len(plan["steps"])
    assert len(data["steps"]) == len(plan["steps"])


def test_plans_are_listed(headers):
    plan = _create_plan(headers)
    response = client.get("/api/v1/agents/plans", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 1
    assert any(item["plan_id"] == plan["plan_id"] for item in data["items"])


# ---------------------------------------------------------------------------
# AC-I2 — the plan requires a human validation before any write
# ---------------------------------------------------------------------------
def _business_counts():
    db = _db()
    try:
        return (
            db.query(RoomBooking).count(),
            db.query(Allocation).count(),
            db.query(Exam).count(),
        )
    finally:
        db.close()


def test_execution_without_approval_is_rejected(headers):
    plan = _create_plan(headers)
    before = _business_counts()

    response = client.post(
        f"/api/v1/agents/plans/{plan['plan_id']}/execute",
        headers=headers,
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PLAN_APPROVAL_REQUIRED"

    assert _business_counts() == before


def test_approved_plan_executes_and_writes(headers):
    plan = _create_plan(headers)

    approval = client.post(
        f"/api/v1/agents/plans/{plan['plan_id']}/approval",
        headers=headers,
        json={"decision": "approve", "comment": "Plan validé"},
    )
    assert approval.status_code == 200
    assert approval.json()["status"] == "approved"

    # The approval adds the write steps, all flagged as requiring approval.
    write_steps = [s for s in approval.json()["steps"] if s["requires_approval"]]
    assert len(write_steps) >= 2
    assert all(s["status"] == "pending" for s in write_steps)

    execution = client.post(
        f"/api/v1/agents/plans/{plan['plan_id']}/execute",
        headers=headers,
    )
    assert execution.status_code == 200
    data = execution.json()
    assert data["status"] == "completed"

    bookings, allocations, exams = _business_counts()
    assert exams > 0
    assert bookings > 0
    assert allocations > 0

    # The booking respects the requested slot.
    db = _db()
    try:
        booking = (
            db.query(RoomBooking)
            .filter(RoomBooking.booking_date == datetime.fromisoformat(TEST_DATE).date())
            .first()
        )
        assert booking is not None
        assert booking.status == "confirmed"
    finally:
        db.close()


def test_rejected_plan_is_explicit_and_writes_nothing(headers):
    plan = _create_plan(headers)
    before = _business_counts()

    approval = client.post(
        f"/api/v1/agents/plans/{plan['plan_id']}/approval",
        headers=headers,
        json={"decision": "reject", "comment": "Créneau inadapté"},
    )
    assert approval.status_code == 200
    data = approval.json()
    assert data["status"] == "rejected"
    assert data["approval_comment"] == "Créneau inadapté"

    rejected = [s for s in data["steps"] if s["status"] == "rejected"]
    assert rejected
    assert all(s["error"]["code"] == "PLAN_REJECTED" for s in rejected)

    execution = client.post(
        f"/api/v1/agents/plans/{plan['plan_id']}/execute",
        headers=headers,
    )
    assert execution.status_code == 409
    assert _business_counts() == before


def test_approval_decision_is_audited(headers):
    plan = _create_plan(headers)
    client.post(
        f"/api/v1/agents/plans/{plan['plan_id']}/approval",
        headers=headers,
        json={"decision": "approve", "comment": "Validé en démo"},
    )

    db = _db()
    try:
        row = (
            db.query(AuditLog)
            .filter(AuditLog.action == "PLAN_APPROVED")
            .order_by(AuditLog.created_at.desc())
            .first()
        )
        assert row is not None
        assert row.payload["comment"] == "Validé en démo"
    finally:
        db.close()


# ---------------------------------------------------------------------------
# AC-I3 — an invalid agent output is rejected without any side effect
# ---------------------------------------------------------------------------
def test_invalid_agent_output_is_rejected_without_side_effect(monkeypatch, headers):
    monkeypatch.setattr(
        "backend.agents.llm_bridge.llm_config",
        _provider_stub("zai"),
    )
    monkeypatch.setattr(
        "backend.agents.llm_bridge.llm_client.generate",
        lambda **kwargs: {"content": "this is definitely not json", "provider": "zai"},
    )

    before = _business_counts()
    plan = _create_plan(headers)

    assert plan["status"] == "failed"
    failed = [s for s in plan["steps"] if s["status"] == "failed"]
    assert failed
    assert failed[0]["error"]["code"] == "LLM_OUTPUT_INVALID"
    assert _business_counts() == before


def test_out_of_catalog_intent_is_rejected(monkeypatch, headers):
    monkeypatch.setattr(
        "backend.agents.llm_bridge.llm_config",
        _provider_stub("zai"),
    )
    monkeypatch.setattr(
        "backend.agents.llm_bridge.llm_client.generate",
        lambda **kwargs: {
            "content": '{"intent": "inventer_un_pouvoir", "confidence": 0.9}',
            "provider": "zai",
        },
    )

    plan = _create_plan(headers)
    assert plan["status"] == "failed"
    failed = [s for s in plan["steps"] if s["status"] == "failed"]
    assert failed
    assert failed[0]["error"]["code"] == "LLM_OUTPUT_INVALID"


# ---------------------------------------------------------------------------
# AC-I4 — latency and cost of every model call are measured and logged
# ---------------------------------------------------------------------------
def test_llm_call_latency_and_cost_are_logged(headers):
    plan = _create_plan(headers)

    db = _db()
    try:
        rows = db.query(AuditLog).filter(AuditLog.action == "LLM_CALL").all()
        offline_rows = [r for r in rows if r.payload.get("provider") == "offline"]
        assert len(offline_rows) >= 1
        row = offline_rows[-1]
        assert row.payload["latency_ms"] is not None
        assert "estimated_cost_usd" in row.payload
        assert "purpose" in row.payload
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Tool allowlist
# ---------------------------------------------------------------------------
def test_tool_allowlist_rejects_unknown_tool():
    db = _db()
    try:
        ctx = ToolContext(db=db, payload={})
        with pytest.raises(ToolNotAllowedError):
            call_tool("drop_everything", ctx, agent="room_agent")
    finally:
        db.close()


def test_agent_cannot_use_tool_outside_its_allowlist():
    db = _db()
    try:
        ctx = ToolContext(db=db, payload={})
        # `create_exam_with_registrations` belongs to the orchestrator only.
        with pytest.raises(ToolNotAllowedError):
            call_tool("create_exam_with_registrations", ctx, agent="room_agent")
    finally:
        db.close()


def test_every_tool_declares_its_agents():
    for name, tool in TOOL_REGISTRY.items():
        assert tool.agents, f"tool {name} has no allowed agent"
        assert tool.description, f"tool {name} has no description"


# ---------------------------------------------------------------------------
# Failure handling and dependencies
# ---------------------------------------------------------------------------
def test_failed_write_step_skips_its_dependents(headers):
    plan = _create_plan(headers)

    # Block the slot of the room that the plan actually selected.
    selected_code = None
    for step in plan["steps"]:
        if step["action"] == "select_rooms":
            selected = step["output"]["selected"]
            assert selected
            selected_code = selected[0]["code"]
            break
    assert selected_code

    db = _db()
    try:
        target = db.query(Room).filter(Room.code == selected_code).first()
        start = datetime.fromisoformat(f"{TEST_DATE}T08:00:00+00:00")
        db.add(
            RoomBooking(
                room_id=target.id,
                booked_by=None,
                booking_date=datetime.fromisoformat(TEST_DATE).date(),
                start_time=start,
                end_time=start + timedelta(hours=1),
                status="confirmed",
            )
        )
        db.commit()
    finally:
        db.close()

    client.post(
        f"/api/v1/agents/plans/{plan['plan_id']}/approval",
        headers=headers,
        json={"decision": "approve"},
    )
    execution = client.post(
        f"/api/v1/agents/plans/{plan['plan_id']}/execute",
        headers=headers,
    )
    assert execution.status_code == 200
    data = execution.json()
    assert data["status"] == "failed"

    steps = {s["action"]: s for s in data["steps"]}
    assert steps["book_rooms"]["status"] == "failed"
    assert steps["book_rooms"]["error"]["code"] == "ROOM_BOOKING_CONFLICT"
    assert steps["open_sessions"]["status"] == "skipped"
    assert steps["open_sessions"]["error"]["code"] == "DEPENDENCY_NOT_SATISFIED"


def test_execution_order_follows_dependencies(headers):
    plan = _create_plan(headers)
    client.post(
        f"/api/v1/agents/plans/{plan['plan_id']}/approval",
        headers=headers,
        json={"decision": "approve"},
    )
    data = client.post(
        f"/api/v1/agents/plans/{plan['plan_id']}/execute",
        headers=headers,
    ).json()

    steps = data["steps"]
    ids = {s["id"]: s for s in steps}
    for step in steps:
        for dependency in step["depends_on"]:
            parent = ids[dependency]
            assert parent["status"] == "succeeded", (
                f"{step['action']} ran before its dependency {parent['action']}"
            )


# ---------------------------------------------------------------------------
# Offline operation
# ---------------------------------------------------------------------------
def test_orchestrator_works_offline_without_api_keys(monkeypatch, headers):
    """The offline mode needs neither an API key nor the network.

    An API key may be configured in the environment for the online mode; the
    offline path must not use it and must not reach any hosted provider.
    """
    from backend.config import settings

    assert settings.llm_mode == "offline"

    def _no_network(*args, **kwargs):
        raise AssertionError("the orchestrator must not reach the network offline")

    # Any attempt to call a hosted provider fails the test.
    monkeypatch.setattr("backend.llm.client.LLMClient._call_provider", _no_network)

    plan = _create_plan(headers)
    assert plan["status"] == "awaiting_approval"
    assert plan["llm_mode"] == "offline"
    assert all(s["status"] == "succeeded" for s in plan["steps"])


# ---------------------------------------------------------------------------
# RBAC
# ---------------------------------------------------------------------------
def test_student_cannot_create_a_plan(student_token):
    response = client.post(
        "/api/v1/agents/plans",
        headers={"Authorization": f"Bearer {student_token}"},
        json={"text": TEST_TEXT, "payload": _payload()},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_teacher_can_create_a_plan(teacher_token):
    response = client.post(
        "/api/v1/agents/plans",
        headers={"Authorization": f"Bearer {teacher_token}"},
        json={"text": TEST_TEXT, "payload": _payload()},
    )
    assert response.status_code == 201


def test_unknown_plan_returns_not_found(headers):
    response = client.get(
        "/api/v1/agents/plans/11111111-1111-1111-1111-111111111111",
        headers=headers,
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PLAN_NOT_FOUND"
