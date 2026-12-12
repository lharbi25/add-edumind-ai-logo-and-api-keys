"""Errors raised by the agentic layer."""
from typing import Optional


class AgentError(Exception):
    """Base class for agent failures. Carries a stable error code."""

    code = "AGENT_ERROR"

    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class PlanInconsistentError(AgentError):
    """The proposed plan does not match the real state of the database."""

    code = "PLAN_INCONSISTENT"


class StepFailedError(AgentError):
    """A step could not be completed."""

    code = "STEP_FAILED"


class ToolNotPermittedError(AgentError):
    """An action tried to use a tool outside its allowlist."""

    code = "TOOL_NOT_ALLOWED"


class ApprovalRequiredError(AgentError):
    """The plan has not been approved by a human yet."""

    code = "PLAN_APPROVAL_REQUIRED"


class PlanNotExecutableError(AgentError):
    """The plan is not in a state that allows execution."""

    code = "PLAN_NOT_EXECUTABLE"
