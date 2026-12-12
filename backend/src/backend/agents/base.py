"""Common base class for the specialized agents.

An agent is a bounded component with:
  * an explicit responsibility,
  * a closed list of actions,
  * an explicit list of allowlisted tools,
  * a Pydantic output model per action.

Agents never write to the database directly: they call allowlisted tools.
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Type

from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.agents.llm_bridge import (
    LLMOutputInvalidError,
    LLMUnavailableError,
    call_model,
    log_llm_call,
)
from backend.agents.tools import ToolContext, ToolError, call_tool
from backend.models import User


@dataclass
class AgentContext:
    """Everything an agent is allowed to see while it works."""

    db: Session
    actor: Optional[User] = None
    request_text: str = ""
    payload: Dict[str, Any] = field(default_factory=dict)
    notes: List[str] = field(default_factory=list)


@dataclass
class AgentOutcome:
    """Result of an agent action."""

    output: Dict[str, Any]
    provider: str = "offline"
    latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0
    fallback: bool = False
    notes: List[str] = field(default_factory=list)
    # Raw answer of the model, before the deterministic facts are restored.
    model_output: Optional[Dict[str, Any]] = None


class BaseAgent:
    """Base class holding the agent contract."""

    name: str = "agent"
    responsibility: str = ""
    actions: Dict[str, Type[BaseModel]] = {}

    def supports(self, action: str) -> bool:
        return action in self.actions

    def output_model(self, action: str) -> Type[BaseModel]:
        if action not in self.actions:
            raise ToolError(
                f"Agent '{self.name}' does not support action '{action}'",
                {"agent": self.name, "action": action, "supported": sorted(self.actions)},
            )
        return self.actions[action]

    def tool(self, ctx: AgentContext, name: str, **params: Any) -> dict:
        """Call an allowlisted tool on behalf of this agent."""
        tool_ctx = ToolContext(db=ctx.db, actor=ctx.actor, payload=params)
        return call_tool(name, tool_ctx, agent=self.name)

    def ask_model(
        self,
        *,
        action: str,
        purpose: str,
        prompt: str,
        output_model: Type[BaseModel],
        offline_value: Dict[str, Any],
        ctx: AgentContext,
        narrative_fields: Tuple[str, ...] = (),
    ) -> AgentOutcome:
        """Ask the model layer for a structured answer and validate it.

        Offline mode uses the deterministic substitute, validated by the same
        schema. Any schema mismatch raises `LLMOutputInvalidError`, which the
        orchestrator turns into a failed step with no side effect.

        `narrative_fields` lists the fields the model is allowed to fill. The
        factual fields always come from the deterministic tools: the models
        propose, the code decides and records (spec §2.3).
        """
        schema_hint = output_model.model_json_schema()
        try:
            result = call_model(
                purpose=purpose,
                prompt=prompt,
                output_model=output_model,
                schema_hint=str(schema_hint),
                db=ctx.db,
                actor=ctx.actor,
                offline_result=offline_value,
            )
        except LLMUnavailableError as exc:
            ctx.notes.append(
                f"Model indisponible ({exc.details.get('provider')}) : substitut déterministe utilisé."
            )
            log_llm_call(
                db=ctx.db,
                actor=ctx.actor,
                purpose=purpose,
                provider=str(exc.details.get("provider") or "unknown"),
                latency_ms=float(exc.details.get("latency_ms") or 0.0),
                cost_usd=float(exc.details.get("estimated_cost_usd") or 0.0),
                cached=bool(exc.details.get("cached")),
                status="unavailable",
                detail={"error": exc.details.get("error"), "fallback": "deterministic"},
            )
            validated = output_model.model_validate(offline_value)
            return AgentOutcome(
                output=validated.model_dump(mode="json"),
                provider="offline",
                latency_ms=0.0,
                estimated_cost_usd=0.0,
                fallback=True,
                notes=list(ctx.notes),
                model_output=None,
            )
        except LLMOutputInvalidError:
            # Propagate: the orchestrator rejects the step without side effect.
            raise

        model_data = result["data"]
        merged = dict(offline_value)
        for name in narrative_fields:
            value = model_data.get(name)
            if value:
                merged[name] = value
        final = output_model.model_validate(merged)

        return AgentOutcome(
            output=final.model_dump(mode="json"),
            provider=result["provider"],
            latency_ms=result["latency_ms"],
            estimated_cost_usd=result["estimated_cost_usd"],
            fallback=bool(result.get("fallback")),
            notes=list(ctx.notes),
            model_output=model_data,
        )
