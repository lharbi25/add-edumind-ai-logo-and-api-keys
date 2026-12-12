"""Orchestrator API: plan generation, approval, execution and trace."""
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from backend.agents.errors import AgentError
from backend.agents.orchestrator import orchestrator
from backend.agents.schemas import PlanRead, PlanStep, TraceEvent
from backend.audit import log_audit
from backend.auth import require_teacher
from backend.db import get_db
from backend.llm.config import llm_config
from backend.models import AgentPlan, User
from backend.schemas import AgentPlanApproval, AgentPlanCreate

router = APIRouter(prefix="/agents", tags=["Agents"])


def _plan_to_read(plan: AgentPlan) -> PlanRead:
    return PlanRead(
        plan_id=str(plan.id),
        intent=plan.intent,
        request_text=plan.request_text,
        status=plan.status,
        steps=[PlanStep.model_validate(s) for s in (plan.steps or [])],
        attention_points=list(plan.attention_points or []),
        requires_human_approval=plan.requires_human_approval,
        payload=dict(plan.payload or {}),
        trace=[TraceEvent.model_validate(e) for e in (plan.trace or [])],
        created_by=str(plan.created_by) if plan.created_by else None,
        approved_by=str(plan.approved_by) if plan.approved_by else None,
        approval_comment=plan.approval_comment,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
        llm_mode=llm_config.mode,
    )


def _get_plan(db: Session, plan_id: UUID) -> AgentPlan:
    plan = db.get(AgentPlan, plan_id)
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PLAN_NOT_FOUND", "message": "Plan not found"},
        )
    return plan


@router.post("/plans", response_model=PlanRead, status_code=status.HTTP_201_CREATED)
async def create_plan(
    request: Request,
    payload: AgentPlanCreate,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Build an orchestration plan from a natural-language request.

    The analysis steps are read-only. The plan stops at `awaiting_approval`:
    no business write happens before a human approves it.
    """
    plan = orchestrator.build_plan(
        db,
        current_user,
        payload.text,
        {**(payload.payload or {}), **({"intent": payload.intent} if payload.intent else {})},
    )
    return _plan_to_read(plan)


@router.get("/plans")
async def list_plans(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """List orchestration plans, most recent first."""
    total = db.query(AgentPlan).count()
    plans = (
        db.query(AgentPlan)
        .order_by(AgentPlan.created_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )
    return {
        "total": total,
        "items": [_plan_to_read(p).model_dump(mode="json") for p in plans],
    }


@router.get("/plans/{plan_id}", response_model=PlanRead)
async def get_plan(
    plan_id: UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Return a plan with its ordered steps and its execution trace."""
    return _plan_to_read(_get_plan(db, plan_id))


@router.get("/plans/{plan_id}/trace")
async def get_trace(
    plan_id: UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Return the execution trace of a plan."""
    plan = _get_plan(db, plan_id)
    return {
        "plan_id": str(plan.id),
        "intent": plan.intent,
        "status": plan.status,
        "llm_mode": llm_config.mode,
        "trace": [TraceEvent.model_validate(e).model_dump(mode="json") for e in (plan.trace or [])],
        "steps": [PlanStep.model_validate(s).model_dump(mode="json") for s in (plan.steps or [])],
    }


@router.post("/plans/{plan_id}/approval", response_model=PlanRead)
async def approve_plan(
    request: Request,
    plan_id: UUID,
    payload: AgentPlanApproval,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Record the human decision on a plan.

    Only an explicit human decision moves a plan forward. A model can never
    approve a plan, and no write step runs before this call.
    """
    plan = _get_plan(db, plan_id)
    try:
        plan = orchestrator.approve_plan(
            db, plan, current_user, payload.decision, payload.comment
        )
    except AgentError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc
    return _plan_to_read(plan)


@router.post("/plans/{plan_id}/execute", response_model=PlanRead)
async def execute_plan(
    request: Request,
    plan_id: UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Execute an approved plan.

    Rejected with `PLAN_APPROVAL_REQUIRED` when the plan has not been
    approved by a human.
    """
    plan = _get_plan(db, plan_id)
    try:
        plan = orchestrator.execute_plan(db, plan, current_user)
    except AgentError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc
    return _plan_to_read(plan)
