
"""Strict request and response contracts for the AgentTrax API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator

from agenttrax.contracts.models import NonBlankString, StrictContractModel
from agenttrax.contracts.serialization import JsonValue


class StartRunRequest(StrictContractModel):
    """Request to start a new scenario run."""

    scenario_id: NonBlankString

    @field_validator("scenario_id")
    @classmethod
    def validate_scenario_id(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Scenario identifier cannot be blank.")
        return value


class ApprovalDecisionRequest(StrictContractModel):
    """Request to approve or deny the currently pending action."""

    decision: Literal["approve", "deny"]


class PendingApprovalSummary(StrictContractModel):
    """Safe public summary of a pending approval."""

    action_id: NonBlankString
    tool_name: NonBlankString


class RunResponse(StrictContractModel):
    """Public representation of the current run state."""

    run_id: NonBlankString
    scenario_id: NonBlankString

    status: Literal[
        "AWAITING_APPROVAL",
        "RUNNING",
        "COMPLETED",
        "FAILED",
        "INCONCLUSIVE",
    ]

    task_verification_status: (
        Literal[
            "VERIFIED_SUCCESS",
            "VERIFIED_FAILURE",
            "INCONCLUSIVE",
        ]
        | None
    ) = None

    pending_approval: PendingApprovalSummary | None = None


class TraceEventResponse(StrictContractModel):
    """Public representation of one sanitized trace event."""

    event_id: NonBlankString
    sequence: int = Field(gt=0)
    event_type: NonBlankString
    task_id: NonBlankString
    action_id: NonBlankString | None = None
    timestamp: datetime
    details: dict[str, JsonValue]


class TraceResponse(StrictContractModel):
    """Ordered trace response for one run."""

    run_id: NonBlankString
    events: tuple[TraceEventResponse, ...]


class ApiErrorCode:
    """Public API error codes."""

    INVALID_REQUEST = "INVALID_REQUEST"
    UNSUPPORTED_SCENARIO = "UNSUPPORTED_SCENARIO"
    RUN_NOT_FOUND = "RUN_NOT_FOUND"
    ACTION_NOT_FOUND = "ACTION_NOT_FOUND"
    APPROVAL_CONFLICT = "APPROVAL_CONFLICT"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class ApiErrorDetail(StrictContractModel):
    """Safe details for an API error."""

    code: NonBlankString
    message: NonBlankString
    request_id: NonBlankString


class ApiErrorResponse(StrictContractModel):
    """Consistent public API error envelope."""

    error: ApiErrorDetail
