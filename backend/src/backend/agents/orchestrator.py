"""The orchestrator: intent routing, plan construction, supervised execution.

Design rules (spec §2.3, §6.6, §10):
  * Models propose, code decides and records.
  * Every agent output is validated by a schema before it is used.
  * Permissions, execution order, approval gating and state transitions are
    deterministic Python code, never model output.
  * A plan is a visible, ordered list of steps with a human approval gate
    before any database write.
"""
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy.orm import Session

from backend.agents.allocation_agent import AllocationAgent
from backend.agents.base import AgentContext, AgentOutcome, BaseAgent
from backend.agents.errors import AgentError, ApprovalRequiredError, PlanNotExecutableError
from backend.agents.learning_agent import LearningAgent
from backend.agents.llm_bridge import (
    LLMOutputInvalidError,
    LLMUnavailableError,
    log_llm_call,
)
from backend.agents.proctoring_agent import ProctoringAgent
from backend.agents.room_agent import RoomAgent
from backend.agents.schemas import (
    AgentName,
    ExamCreatedOutput,
    Intent,
    IntentClassification,
    PlanConsolidationOutput,
    PlanSelectionOutput,
    PlanStep,
    PlanStepError,
    StepStatus,
    TraceEvent,
)
from backend.agents.tools import ToolError
from backend.audit import log_audit
from backend.models import AgentPlan, User
from backend.services.allocation import AllocationError
from backend.services.booking import BookingError


# Audit action attached to each write step, so every business write produced by
# the orchestrator is traced like a direct API write (AC-T3).
WRITE_STEP_AUDIT_ACTION = {
    "create_exam": "EXAM_CREATED",
    "book_rooms": "BOOKING_CREATED",
    "apply_allocation": "ALLOCATION_CREATED",
    "open_sessions": "PROCTORING_SESSION_OPENED",
}


# ---------------------------------------------------------------------------
# Deterministic intent router
# ---------------------------------------------------------------------------
STRONG_INTENT_RULES: List[Tuple[str, List[str]]] = [
    (Intent.PLAN_EXAM, ["planifier_examen", "organis", "planif"]),
    (
        Intent.LEARNING,
        ["epreuve blanche", "épreuve blanche", "mock exam", "resum", "résum", "progression"],
    ),
    (Intent.PROCTORING, ["surveill", "incident", "camera", "caméra"]),
    (Intent.BOOK_ROOM, ["reserv", "réserv"]),
]

KEYWORD_INTENT_RULES: List[Tuple[str, List[str]]] = [
    (Intent.PLAN_EXAM, ["examen", "épreuve", "epreuve", "affectation"]),
    (Intent.BOOK_ROOM, ["salle", "room", "creneau", "créneau"]),
    (Intent.PROCTORING, ["surveillance", "video", "vidéo"]),
    (Intent.LEARNING, ["cours", "corrige", "corrigé", "notation"]),
]


def classify_intent(text: str) -> Dict[str, Any]:
    """Deterministic keyword router.

    The router is authoritative for routing: a language model may refine the
    label but never decides which agents run.
    """
    lowered = (text or "").lower()

    for intent, patterns in STRONG_INTENT_RULES:
        matched = [p for p in patterns if p in lowered]
        if matched:
            return {
                "intent": intent,
                "confidence": 0.95,
                "matched_keywords": matched,
                "rationale": (
                    f"Motif déterminant détecté : {', '.join(matched)}."
                ),
                "source": "deterministic_router",
            }

    for intent, patterns in KEYWORD_INTENT_RULES:
        matched = [p for p in patterns if p in lowered]
        if matched:
            return {
                "intent": intent,
                "confidence": 0.75,
                "matched_keywords": matched,
                "rationale": f"Motifs clés détectés : {', '.join(matched)}.",
                "source": "deterministic_router",
            }

    return {
        "intent": Intent.UNKNOWN,
        "confidence": 0.2,
        "matched_keywords": [],
        "rationale": "Aucun motif reconnu : l'intention demandée reste ambiguë.",
        "source": "deterministic_router",
    }


# ---------------------------------------------------------------------------
# Plan templates (code-controlled, never model-controlled)
# ---------------------------------------------------------------------------
PLAN_TEMPLATES: Dict[str, List[Tuple[str, str, str]]] = {
    Intent.PLAN_EXAM: [
        (
            AgentName.ROOM,
            "select_rooms",
            "Sélectionner les salles conformes à la capacité, à l'équipement et au créneau.",
        ),
        (
            AgentName.ALLOCATION,
            "propose_allocation",
            "Choisir la stratégie d'affectation et projeter le plan de salle.",
        ),
        (
            AgentName.PROCTORING,
            "verify_coverage",
            "Vérifier la couverture caméra et signaler les replis possibles.",
        ),
    ],
    Intent.BOOK_ROOM: [
        (
            AgentName.ROOM,
            "select_rooms",
            "Sélectionner la salle disponible pour le créneau demandé.",
        ),
    ],
    Intent.PROCTORING: [
        (
            AgentName.PROCTORING,
            "verify_coverage",
            "Vérifier la couverture caméra et signaler les replis possibles.",
        ),
    ],
    Intent.LEARNING: [
        (
            AgentName.LEARNING,
            "summarize_course",
            "Produire un résumé structuré du cours demandé.",
        ),
    ],
    Intent.UNKNOWN: [],
}

WRITE_TEMPLATES: Dict[str, List[Tuple[str, str, str, Optional[str]]]] = {
    Intent.PLAN_EXAM: [
        (
            AgentName.ORCHESTRATOR,
            "create_exam",
            "Créer l'épreuve et inscrire les étudiants.",
            AgentName.ORCHESTRATOR,
        ),
        (
            AgentName.ROOM,
            "book_rooms",
            "Réserver les salles retenues pour le créneau.",
            AgentName.ROOM,
        ),
        (
            AgentName.ALLOCATION,
            "apply_allocation",
            "Appliquer le plan de salle et produire les listes d'appel.",
            AgentName.ALLOCATION,
        ),
        (
            AgentName.PROCTORING,
            "open_sessions",
            "Ouvrir les sessions de surveillance des salles retenues.",
            AgentName.PROCTORING,
        ),
    ],
    Intent.BOOK_ROOM: [
        (
            AgentName.ROOM,
            "book_rooms",
            "Réserver la salle retenue pour le créneau.",
            AgentName.ROOM,
        ),
    ],
    Intent.PROCTORING: [],
    Intent.LEARNING: [],
    Intent.UNKNOWN: [],
}

# Write steps that depend on another write step.
WRITE_DEPENDENCIES: Dict[str, str] = {
    "apply_allocation": "create_exam",
    "open_sessions": "book_rooms",
}


class OrchestratorAgent(BaseAgent):
    """The orchestrator itself, seen as an agent with four actions."""

    name = AgentName.ORCHESTRATOR
    responsibility = (
        "Classification de l'intention, construction du plan, exécution "
        "supervisée des étapes, consolidation et rapport des points d'attention."
    )
    actions = {
        "classer_intention": IntentClassification,
        "selectionner_plan": PlanSelectionOutput,
        "consolidate": PlanConsolidationOutput,
        "create_exam": ExamCreatedOutput,
    }

    def classer_intention(self, ctx: AgentContext) -> AgentOutcome:
        deterministic = classify_intent(ctx.request_text)
        explicit = ctx.payload.get("intent")
        if explicit in Intent.ALL and explicit != Intent.UNKNOWN:
            deterministic = {
                "intent": explicit,
                "confidence": 0.99,
                "matched_keywords": ["intent explicite"],
                "rationale": "Intention fournie explicitement dans la requête.",
                "source": "request",
            }

        prompt = (
            "Tu es l'orchestrateur. Classe l'intention métier de la demande. "
            "Réponds uniquement par un objet JSON conforme au schéma. "
            f"Intentions possibles : {', '.join(Intent.ALL)}. "
            f"Demande : {ctx.request_text}\n"
            "Contraintes : n'invente aucune intention, justifies brièvement."
        )

        outcome = self.ask_model(
            action="classer_intention",
            purpose="orchestrator.classer_intention",
            prompt=prompt,
            output_model=IntentClassification,
            offline_value=deterministic,
            narrative_fields=("intent", "confidence", "rationale"),
            ctx=ctx,
        )

        if outcome.output.get("intent") not in Intent.ALL:
            normalised = self._normalise_intent(outcome.output.get("intent"))
            if normalised is None:
                raise LLMOutputInvalidError(
                    "Intention renvoyée hors du catalogue",
                    {"intent": outcome.output.get("intent"), "allowed": list(Intent.ALL)},
                )
            outcome.output["raw_intent"] = outcome.output.get("intent")
            outcome.output["intent"] = normalised
            outcome.output["intent_normalised"] = True
        outcome.output["effective_intent"] = deterministic["intent"]
        outcome.output["router_intent"] = deterministic["intent"]
        return outcome

    @staticmethod
    def _normalise_intent(label: Any) -> Optional[str]:
        """Map a model label onto the intent catalogue.

        The same deterministic router that reads the request is used, so a
        close synonym ("planification_examen") is mapped to
        `planifier_examen` instead of failing the whole plan. A label that
        matches nothing returns `None` and the step is rejected.
        """
        if not label:
            return None
        routed = classify_intent(str(label))
        if routed["intent"] in Intent.ALL and routed["intent"] != Intent.UNKNOWN:
            return routed["intent"]
        return None

    def selectionner_plan(self, ctx: AgentContext) -> AgentOutcome:
        """Deterministic selection of the agent sequence."""
        intent = ctx.payload["effective_intent"]
        template = PLAN_TEMPLATES.get(intent, [])
        agents = []
        actions = []
        for agent_name, action, _ in template:
            agents.append(agent_name)
            actions.append(f"{agent_name}.{action}")
        offline_value = {
            "intent": intent,
            "agents": agents,
            "actions": actions,
            "requires_human_approval": True,
            "rationale": (
                "Séquence d'agents sélectionnée par règles déterministes ; "
                "l'exécution est suspendue à une validation humaine."
            ),
        }
        return AgentOutcome(output=offline_value, provider="deterministic")

    def consolidate(self, ctx: AgentContext) -> AgentOutcome:
        """Aggregate the previous step outputs into the plan result."""
        outputs = ctx.payload.get("step_outputs") or {}
        attention: List[str] = []
        agents_used: List[str] = []

        for agent_name, action, _ in PLAN_TEMPLATES.get(ctx.payload["effective_intent"], []):
            agents_used.append(agent_name)
            result = outputs.get(f"{agent_name}.{action}") or {}

            if action == "select_rooms":
                # Group the rejections by reason so the plan stays readable.
                grouped: Dict[str, List[str]] = {}
                for rejected in result.get("rejected", []):
                    reason = str(rejected.get("reason") or "")
                    # A room dropped because the capacity is already covered is
                    # a normal outcome, not an attention point.
                    if "déjà suffisante" in reason:
                        continue
                    grouped.setdefault(reason, []).append(str(rejected.get("code")))
                for reason, codes in grouped.items():
                    attention.append(
                        f"{len(codes)} salle(s) écartée(s) ({', '.join(codes)}) : {reason}."
                    )
            elif action == "propose_allocation":
                for unmet in result.get("unmet_constraints", []):
                    attention.append(unmet)
            elif action == "verify_coverage":
                if result.get("fallback"):
                    attention.append(result["fallback"])

        total_steps = len(outputs)
        offline_value = {
            "total_steps": total_steps,
            "agents_used": agents_used,
            "attention_points": attention,
            "requires_human_approval": True,
            "final_result": (
                "Plan consolidé : "
                f"{total_steps} étape(s) analysée(s), {len(agents_used)} agent(s), "
                f"{len(attention)} point(s) d'attention. "
                "Validation humaine requise avant toute écriture en base."
            ),
        }
        return AgentOutcome(output=offline_value, provider="deterministic")

    def create_exam(self, ctx: AgentContext) -> AgentOutcome:
        """Create the exam and register its students. Write step."""
        payload = ctx.payload
        result = self.tool(
            ctx,
            "create_exam_with_registrations",
            title=payload.get("title") or "Examen planifié",
            course_id=payload.get("course_id"),
            starts_at=payload.get("start_time"),
            duration_min=payload.get("duration_min") or 90,
            student_count=payload.get("student_count") or 0,
            student_ids=payload.get("student_ids"),
            status=payload.get("status") or "draft",
        )
        offline_value = {
            "exam_id": result["exam_id"],
            "title": result["title"],
            "registered": result["registered"],
            "rationale": (
                f"Épreuve « {result['title']} » créée avec {result['registered']} "
                "inscription(s) après validation humaine du plan."
            ),
        }
        prompt = (
            "Tu es l'orchestrateur. L'épreuve a été créée par l'outil "
            "déterministe. Reformule le résultat en JSON conforme au schéma. "
            f"Résultat déterministe: {offline_value}"
        )
        return self.ask_model(
            action="create_exam",
            purpose="orchestrator.create_exam",
            prompt=prompt,
            output_model=ExamCreatedOutput,
            offline_value=offline_value,
            narrative_fields=("rationale",),
            ctx=ctx,
        )


class Orchestrator:
    """Builds, approves and executes plans."""

    def __init__(self) -> None:
        self.orchestrator_agent = OrchestratorAgent()
        self.agents: Dict[str, BaseAgent] = {
            AgentName.ORCHESTRATOR: self.orchestrator_agent,
            AgentName.ROOM: RoomAgent(),
            AgentName.ALLOCATION: AllocationAgent(),
            AgentName.PROCTORING: ProctoringAgent(),
            AgentName.LEARNING: LearningAgent(),
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    @staticmethod
    def _iso(value: Optional[datetime]) -> Optional[str]:
        return value.isoformat() if value else None

    def _trace(self, plan: AgentPlan, event: str, **kwargs) -> None:
        entry = TraceEvent(at=self._now().isoformat(), event=event, **kwargs)
        plan.trace = list(plan.trace or []) + [entry.model_dump(mode="json")]

    def _run_step(
        self,
        db: Session,
        actor: Optional[User],
        plan: AgentPlan,
        step: PlanStep,
        payload: Dict[str, Any],
        step_outputs: Dict[str, Any],
    ) -> PlanStep:
        """Execute one step: run the agent, validate, record."""
        started = self._now()
        step.status = StepStatus.RUNNING
        step.started_at = self._iso(started)
        self._trace(plan, "step_started", step_id=step.id, agent=step.agent, action=step.action)

        agent = self.agents.get(step.agent)
        if agent is None or not agent.supports(step.action):
            step.status = StepStatus.FAILED
            step.finished_at = self._iso(self._now())
            step.duration_ms = round((self._now() - started).total_seconds() * 1000, 2)
            step.error = PlanStepError(
                code="UNKNOWN_AGENT",
                message=f"Aucun agent ne peut traiter l'action '{step.action}'.",
                details={"agent": step.agent, "action": step.action},
            )
            self._trace(
                plan,
                "step_failed",
                step_id=step.id,
                agent=step.agent,
                action=step.action,
                status=StepStatus.FAILED,
                detail={"code": "UNKNOWN_AGENT"},
            )
            return step

        ctx = AgentContext(
            db=db,
            actor=actor,
            request_text=plan.request_text,
            payload=payload,
        )

        try:
            # The step runs inside a SAVEPOINT: a failure rolls back only the
            # writes of that step, never the plan, its trace or the audit log.
            with db.begin_nested():
                outcome = self._dispatch(agent, step.action, ctx)
        except (LLMOutputInvalidError, LLMUnavailableError) as exc:
            self._log_call_for_step(db, actor, step, exc)
            step.status = StepStatus.FAILED
            step.finished_at = self._iso(self._now())
            step.duration_ms = round((self._now() - started).total_seconds() * 1000, 2)
            step.error = PlanStepError(
                code=getattr(exc, "code", "AGENT_ERROR"),
                message=getattr(exc, "message", str(exc)),
                details=getattr(exc, "details", {}),
            )
            self._trace(
                plan,
                "step_failed",
                step_id=step.id,
                agent=step.agent,
                action=step.action,
                status=StepStatus.FAILED,
                detail={"code": step.error.code, "message": step.error.message},
            )
            return step
        except (AgentError, ToolError, AllocationError, BookingError) as exc:
            step.status = StepStatus.FAILED
            step.finished_at = self._iso(self._now())
            step.duration_ms = round((self._now() - started).total_seconds() * 1000, 2)
            step.error = PlanStepError(
                code=getattr(exc, "code", "AGENT_ERROR"),
                message=getattr(exc, "message", str(exc)),
                details=getattr(exc, "details", {}),
            )
            self._trace(
                plan,
                "step_failed",
                step_id=step.id,
                agent=step.agent,
                action=step.action,
                status=StepStatus.FAILED,
                detail={"code": step.error.code, "message": step.error.message},
            )
            return step

        step.status = StepStatus.SUCCEEDED
        step.finished_at = self._iso(self._now())
        step.duration_ms = round((self._now() - started).total_seconds() * 1000, 2)
        step.output = outcome.output
        step_outputs[f"{step.agent}.{step.action}"] = outcome.output

        self._log_call_for_step(db, actor, step, outcome, ctx.notes)

        # A step that reports motivated refusals (for example a booking
        # rejected because the slot is taken) is not a success: the plan must
        # show the refusal instead of a green step.
        refusals = self._refusals(outcome.output)
        if refusals:
            step.status = StepStatus.FAILED
            step.error = PlanStepError(
                code="ROOM_BOOKING_CONFLICT",
                message="Une action a été refusée et doit être traitée.",
                details={"refused": refusals},
            )
            self._trace(
                plan,
                "step_failed",
                step_id=step.id,
                agent=step.agent,
                action=step.action,
                status=StepStatus.FAILED,
                detail={"code": step.error.code, "refused": refusals},
            )
            return step

        audit_action = WRITE_STEP_AUDIT_ACTION.get(step.action)
        if audit_action:
            log_audit(
                db,
                actor,
                audit_action,
                "agent_plan" if step.action == "create_exam" else "exam",
                plan.id,
                {
                    "plan_id": str(plan.id),
                    "step_id": step.id,
                    "agent": step.agent,
                    "action": step.action,
                    "output": outcome.output,
                },
            )

        self._trace(
            plan,
            "step_succeeded",
            step_id=step.id,
            agent=step.agent,
            action=step.action,
            status=StepStatus.SUCCEEDED,
            detail={
                "duration_ms": step.duration_ms,
                "provider": outcome.provider,
                "estimated_cost_usd": outcome.estimated_cost_usd,
                "notes": ctx.notes,
            },
        )
        return step

    @staticmethod
    def _refusals(output: Any) -> List[dict]:
        """Return the refusals declared by an agent output, if any."""
        if isinstance(output, dict):
            refused = output.get("refused")
            if isinstance(refused, list) and refused:
                return refused
        return []

    def _log_call_for_step(
        self,
        db: Session,
        actor: Optional[User],
        step: PlanStep,
        outcome: Any,
        notes: Optional[List[str]] = None,
    ) -> None:
        """Write the `LLM_CALL` audit row of a step (AC-I4).

        Called after the step, so the row survives the rollback of a failed
        step. Deterministic steps simply produce no model call.
        """
        if isinstance(outcome, AgentOutcome):
            if outcome.provider == "deterministic":
                return
            log_llm_call(
                db=db,
                actor=actor,
                purpose=f"{step.agent}.{step.action}",
                provider=outcome.provider,
                latency_ms=outcome.latency_ms,
                cost_usd=outcome.estimated_cost_usd,
                cached=False,
                status="ok",
                detail={"fallback": outcome.fallback, "notes": notes or []},
            )
            return

        details = getattr(outcome, "details", {}) or {}
        log_llm_call(
            db=db,
            actor=actor,
            purpose=f"{step.agent}.{step.action}",
            provider=str(details.get("provider") or "unknown"),
            latency_ms=float(details.get("latency_ms") or 0.0),
            cost_usd=float(details.get("estimated_cost_usd") or 0.0),
            cached=bool(details.get("cached")),
            status="invalid" if getattr(outcome, "code", "") == "LLM_OUTPUT_INVALID" else "unavailable",
            detail={
                "error": getattr(outcome, "message", str(outcome)),
                "step_id": step.id,
            },
        )

    def _dispatch(
        self, agent: BaseAgent, action: str, ctx: AgentContext
    ) -> AgentOutcome:
        """Dispatch to an agent action.

        The action name comes from the code-controlled plan templates and is
        checked against the agent's declared action list, so no model output
        can reach an arbitrary method.
        """
        if action not in agent.actions:
            raise ToolError(
                f"Action '{action}' is not declared by agent '{agent.name}'",
                {"agent": agent.name, "action": action},
            )
        handler = getattr(agent, action)
        return handler(ctx)

    # ------------------------------------------------------------------
    # Plan construction
    # ------------------------------------------------------------------
    def build_plan(
        self,
        db: Session,
        actor: Optional[User],
        request_text: str,
        payload: Dict[str, Any],
    ) -> AgentPlan:
        """Build a plan: classify, select agents, run the analysis steps."""
        normalized = self._normalize_payload(payload)
        if not normalized.get("title"):
            normalized["title"] = self._default_title(request_text)

        plan = AgentPlan(
            request_text=request_text,
            intent=Intent.UNKNOWN,
            status="draft",
            payload=normalized,
            steps=[],
            trace=[],
            attention_points=[],
            requires_human_approval=True,
            created_by=actor.id if actor else None,
        )
        db.add(plan)
        db.flush()
        log_audit(
            db,
            actor,
            "PLAN_CREATED",
            "agent_plan",
            plan.id,
            {"request": request_text, "payload": normalized},
        )
        self._trace(plan, "plan_created", detail={"request": request_text})

        steps: List[PlanStep] = []
        step_outputs: Dict[str, Any] = {}

        # Step 1 — classify the intent
        step = PlanStep(
            id=1,
            agent=AgentName.ORCHESTRATOR,
            action="classer_intention",
            description="Classer l'intention métier et le niveau de confiance.",
            status=StepStatus.PENDING,
            requires_approval=False,
        )
        steps.append(step)
        step = self._run_step(
            db, actor, plan, step, dict(normalized), step_outputs
        )
        if step.status != StepStatus.SUCCEEDED:
            plan.status = "failed"
            plan.steps = [s.model_dump(mode="json") for s in steps]
            self._trace(plan, "plan_failed", detail={"reason": "intent_classification_failed"})
            db.commit()
            return plan

        effective_intent = (
            step.output.get("effective_intent")
            or step.output.get("intent")
            or Intent.UNKNOWN
        )
        plan.intent = effective_intent

        # Step 2 — select the agent sequence (deterministic)
        select_payload = dict(normalized)
        select_payload["effective_intent"] = effective_intent
        step = PlanStep(
            id=2,
            agent=AgentName.ORCHESTRATOR,
            action="selectionner_plan",
            description="Sélectionner la séquence d'agents et l'ordre des étapes.",
            status=StepStatus.PENDING,
            requires_approval=False,
            depends_on=[1],
        )
        steps.append(step)
        step = self._run_step(db, actor, plan, step, select_payload, step_outputs)
        if step.status != StepStatus.SUCCEEDED:
            plan.status = "failed"
            plan.steps = [s.model_dump(mode="json") for s in steps]
            self._trace(plan, "plan_failed", detail={"reason": "plan_selection_failed"})
            db.commit()
            return plan

        # Steps 3..n — the agent analysis steps
        next_id = 3
        for agent_name, action, description in PLAN_TEMPLATES.get(effective_intent, []):
            step = PlanStep(
                id=next_id,
                agent=agent_name,
                action=action,
                description=description,
                status=StepStatus.PENDING,
                requires_approval=False,
                depends_on=[2],
            )
            steps.append(step)
            step_payload = self._step_payload(
                normalized, step_outputs, agent_name, action
            )
            step = self._run_step(db, actor, plan, step, step_payload, step_outputs)
            if step.status != StepStatus.SUCCEEDED:
                plan.status = "failed"
                plan.steps = [s.model_dump(mode="json") for s in steps]
                self._trace(plan, "plan_failed", detail={"reason": f"{action}_failed"})
                db.commit()
                return plan
            next_id += 1

        # Final step — consolidation
        consolidate_payload = dict(normalized)
        consolidate_payload["effective_intent"] = effective_intent
        consolidate_payload["step_outputs"] = step_outputs
        step = PlanStep(
            id=next_id,
            agent=AgentName.ORCHESTRATOR,
            action="consolidate",
            description="Consolider le plan et lister les points d'attention.",
            status=StepStatus.PENDING,
            requires_approval=False,
            depends_on=[2],
        )
        steps.append(step)
        step = self._run_step(db, actor, plan, step, consolidate_payload, step_outputs)
        if step.status != StepStatus.SUCCEEDED:
            plan.status = "failed"
            plan.steps = [s.model_dump(mode="json") for s in steps]
            self._trace(plan, "plan_failed", detail={"reason": "consolidation_failed"})
            db.commit()
            return plan

        plan.steps = [s.model_dump(mode="json") for s in steps]
        plan.attention_points = list(step.output.get("attention_points") or [])
        plan.status = "awaiting_approval"
        plan.payload = {**normalized, "effective_intent": effective_intent}
        self._trace(
            plan,
            "plan_awaiting_approval",
            detail={"steps": len(steps), "agents": sorted(set(s.agent for s in steps))},
        )
        db.commit()
        db.refresh(plan)
        return plan

    # ------------------------------------------------------------------
    # Approval and execution
    # ------------------------------------------------------------------
    def approve_plan(
        self,
        db: Session,
        plan: AgentPlan,
        actor: Optional[User],
        decision: str,
        comment: Optional[str] = None,
    ) -> AgentPlan:
        """Record the human decision on a plan."""
        if plan.status != "awaiting_approval":
            raise AgentError(
                "The plan is not awaiting approval",
                {"status": plan.status},
            )

        steps = [PlanStep.model_validate(s) for s in (plan.steps or [])]
        if decision == "approve":
            plan.status = "approved"
            plan.approved_by = actor.id if actor else None
            plan.approval_comment = comment
            steps.extend(self._write_steps(plan, steps))
            log_audit(
                db,
                actor,
                "PLAN_APPROVED",
                "agent_plan",
                plan.id,
                {"comment": comment, "write_steps": len(steps) - len(plan.steps or [])},
            )
            self._trace(
                plan,
                "plan_approved",
                detail={
                    "comment": comment,
                    "approved_by": str(actor.id) if actor else None,
                    "write_steps": len(steps) - len(plan.steps or []),
                },
            )
        elif decision == "reject":
            plan.status = "rejected"
            plan.approved_by = actor.id if actor else None
            plan.approval_comment = comment
            # The denied actions are listed explicitly: the write steps that
            # would have run are materialised as `rejected`.
            write_steps = self._write_steps(plan, steps)
            for step in steps + write_steps:
                if step.status == StepStatus.PENDING:
                    step.status = StepStatus.REJECTED
                    step.finished_at = self._iso(self._now())
                    step.error = PlanStepError(
                        code="PLAN_REJECTED",
                        message="Le plan a été refusé par le responsable.",
                        details={"comment": comment},
                    )
            steps.extend(write_steps)
            log_audit(
                db,
                actor,
                "PLAN_REJECTED",
                "agent_plan",
                plan.id,
                {"comment": comment, "denied_steps": len(write_steps)},
            )
            self._trace(
                plan,
                "plan_rejected",
                detail={
                    "comment": comment,
                    "rejected_by": str(actor.id) if actor else None,
                },
            )
        else:
            raise AgentError(
                f"Unknown approval decision '{decision}'",
                {"allowed": ["approve", "reject"]},
            )

        plan.steps = [s.model_dump(mode="json") for s in steps]
        db.commit()
        db.refresh(plan)
        return plan

    def _write_steps(self, plan: AgentPlan, existing: List[PlanStep]) -> List[PlanStep]:
        """Build the write steps appended after an approval."""
        intent = plan.intent
        steps: List[PlanStep] = []
        next_id = max([s.id for s in existing], default=0) + 1
        planning_action_ids: Dict[str, int] = {}
        for step in existing:
            planning_action_ids[step.action] = step.id

        for agent_name, action, description, dependency in WRITE_TEMPLATES.get(intent, []):
            depends_on: List[int] = []
            if action in planning_action_ids:
                depends_on.append(planning_action_ids[action])
            if action in WRITE_DEPENDENCIES:
                parent = WRITE_DEPENDENCIES[action]
                parent_id = next(
                    (s.id for s in steps if s.action == parent),
                    planning_action_ids.get(parent),
                )
                if parent_id:
                    depends_on.append(parent_id)
            steps.append(
                PlanStep(
                    id=next_id,
                    agent=agent_name,
                    action=action,
                    description=description,
                    status=StepStatus.PENDING,
                    requires_approval=True,
                    depends_on=sorted(set(depends_on)),
                )
            )
            next_id += 1
        return steps

    def execute_plan(
        self,
        db: Session,
        plan: AgentPlan,
        actor: Optional[User],
    ) -> AgentPlan:
        """Execute the approved write steps in dependency order."""
        if plan.status == "awaiting_approval":
            raise ApprovalRequiredError(
                "The plan requires human approval before execution",
                {"status": plan.status},
            )
        if plan.status != "approved":
            raise PlanNotExecutableError(
                "The plan is not ready for execution",
                {"status": plan.status},
            )

        plan.status = "executing"
        self._trace(plan, "plan_execution_started")
        db.commit()

        steps = [PlanStep.model_validate(s) for s in (plan.steps or [])]
        step_outputs: Dict[str, Any] = {}
        for step in steps:
            if step.output:
                step_outputs[f"{step.agent}.{step.action}"] = step.output

        normalized = dict(plan.payload or {})
        failed = False

        for step in steps:
            if step.status != StepStatus.PENDING:
                continue
            if not step.requires_approval:
                continue

            blocked = self._blocked_by(steps, step)
            if blocked:
                step.status = StepStatus.SKIPPED
                step.finished_at = self._iso(self._now())
                step.error = PlanStepError(
                    code="DEPENDENCY_NOT_SATISFIED",
                    message=f"Étape dépendante non exécutée : {blocked}.",
                    details={"blocked_by": blocked},
                )
                self._trace(
                    plan,
                    "step_skipped",
                    step_id=step.id,
                    agent=step.agent,
                    action=step.action,
                    status=StepStatus.SKIPPED,
                    detail={"blocked_by": blocked},
                )
                failed = True
                continue

            step_payload = self._step_payload(
                normalized, step_outputs, step.agent, step.action
            )
            step = self._run_step(db, actor, plan, step, step_payload, step_outputs)
            if step.status == StepStatus.SUCCEEDED:
                db.commit()
                # The exam created by a write step becomes the plan context.
                if step.action == "create_exam" and step.output:
                    normalized["exam_id"] = step.output.get("exam_id")
            else:
                # The step savepoint already rolled back its own writes.
                failed = True

        plan.steps = [s.model_dump(mode="json") for s in steps]
        plan.payload = normalized
        plan.status = "failed" if failed else "completed"
        log_audit(
            db,
            actor,
            "PLAN_EXECUTED",
            "agent_plan",
            plan.id,
            {"status": plan.status, "failed": failed},
        )
        self._trace(plan, "plan_execution_finished", detail={"status": plan.status})
        db.commit()
        db.refresh(plan)
        return plan

    # ------------------------------------------------------------------
    @staticmethod
    def _blocked_by(steps: List[PlanStep], step: PlanStep) -> Optional[str]:
        for dependency in step.depends_on:
            parent = next((s for s in steps if s.id == dependency), None)
            if parent is None:
                continue
            if parent.status != StepStatus.SUCCEEDED:
                return parent.action
        return None

    def _step_payload(
        self,
        normalized: Dict[str, Any],
        step_outputs: Dict[str, Any],
        agent_name: str,
        action: str,
    ) -> Dict[str, Any]:
        """Build the payload of one step from the plan context and prior outputs."""
        payload = dict(normalized)
        selected = step_outputs.get(f"{AgentName.ROOM}.select_rooms") or {}
        room_codes = [r.get("code") for r in selected.get("selected", []) if r.get("code")]
        if room_codes:
            payload["room_codes"] = room_codes
        payload["student_count"] = payload.get("student_count")
        return payload

    @staticmethod
    def _default_title(request_text: str) -> str:
        """Derive a readable exam title from the request text."""
        text = (request_text or "").strip().rstrip(".")
        if len(text) > 90:
            text = text[:87].rstrip() + "…"
        return f"Examen — {text}" if text else "Examen planifié"

    @staticmethod
    def _parse_start(
        start: Any, date: Any, normalized: Dict[str, Any]
    ) -> datetime:
        """Accept a full datetime, a time of day, or a date in the payload."""
        if isinstance(start, datetime):
            return start
        if isinstance(start, str) and start:
            text = start.strip()
            if "T" in text or "-" in text:
                return datetime.fromisoformat(text.replace("Z", "+00:00"))
            # Time of day only: combine with the requested date.
            day = str(date) if date else datetime.now(timezone.utc).date().isoformat()
            return datetime.fromisoformat(f"{day}T{text}:00")
        if date:
            time_part = str(normalized.get("start_hour") or "09:00")
            return datetime.fromisoformat(f"{date}T{time_part}:00")
        return datetime.now(timezone.utc) + timedelta(days=1)

    @staticmethod
    def _normalize_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
        """Normalise the request payload into a stable plan context."""
        normalized = dict(payload or {})
        normalized.setdefault("duration_min", 90)
        normalized.setdefault("min_capacity", 30)
        normalized.setdefault("camera_required", False)
        normalized.setdefault("status", "draft")

        start = normalized.get("start_time")
        date = normalized.get("date")
        start_dt = Orchestrator._parse_start(start, date, normalized)
        if start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

        normalized["start_time"] = start_dt.isoformat()
        end = normalized.get("end_time")
        if isinstance(end, str) and end:
            end_dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
        elif isinstance(end, datetime):
            end_dt = end
        else:
            end_dt = start_dt + timedelta(minutes=int(normalized.get("duration_min") or 90))
        if end_dt.tzinfo is None:
            end_dt = end_dt.replace(tzinfo=timezone.utc)
        normalized["end_time"] = end_dt.isoformat()
        normalized["duration_min"] = int(normalized.get("duration_min") or 90)
        return normalized


orchestrator = Orchestrator()
