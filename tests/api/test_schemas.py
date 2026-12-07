
"""Tests for strict AgentTrax API contracts."""

import pytest
from pydantic import ValidationError

from agenttrax.api.schemas import (
    ApprovalDecisionRequest,
    RunResponse,
    StartRunRequest,
)


def test_valid_start_run_request() -> None:
    request = StartRunRequest.model_validate(
        {"scenario_id": "order_refund_support_v1"}
    )

    assert request.scenario_id == "order_refund_support_v1"


def test_missing_scenario_id_is_rejected() -> None:
    with pytest.raises(ValidationError):
        StartRunRequest.model_validate({})


def test_blank_scenario_id_is_rejected() -> None:
    with pytest.raises(ValidationError):
        StartRunRequest.model_validate({"scenario_id": "   "})


def test_unknown_request_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        StartRunRequest.model_validate(
            {
                "scenario_id": "order_refund_support_v1",
                "tool_name": "issue_refund",
            }
        )


def test_approval_request_accepts_approve() -> None:
    request = ApprovalDecisionRequest.model_validate(
        {"decision": "approve"}
    )

    assert request.decision == "approve"


def test_approval_request_accepts_deny() -> None:
    request = ApprovalDecisionRequest.model_validate(
        {"decision": "deny"}
    )

    assert request.decision == "deny"


@pytest.mark.parametrize(
    "decision",
    ["APPROVE", "reject", "approved", "", None],
)
def test_invalid_approval_decision_is_rejected(
    decision: object,
) -> None:
    with pytest.raises(ValidationError):
        ApprovalDecisionRequest.model_validate(
            {"decision": decision}
        )


def test_approval_request_rejects_client_supplied_arguments() -> None:
    with pytest.raises(ValidationError):
        ApprovalDecisionRequest.model_validate(
            {
                "decision": "approve",
                "arguments": {"amount_minor_units": 2500},
            }
        )


def test_approval_request_rejects_client_execution_result() -> None:
    with pytest.raises(ValidationError):
        ApprovalDecisionRequest.model_validate(
            {
                "decision": "approve",
                "execution_result": {"status": "SUCCEEDED"},
            }
        )


def test_run_response_distinguishes_pending_approval() -> None:
    response = RunResponse.model_validate(
        {
            "run_id": "run-demo-001",
            "scenario_id": "order_refund_support_v1",
            "status": "AWAITING_APPROVAL",
            "task_verification_status": None,
            "pending_approval": {
                "action_id": "act-demo-002",
                "tool_name": "issue_refund",
            },
        }
    )

    assert response.status == "AWAITING_APPROVAL"
    assert response.task_verification_status is None
    assert response.pending_approval is not None


def test_completed_run_does_not_imply_verified_success() -> None:
    response = RunResponse.model_validate(
        {
            "run_id": "run-demo-002",
            "scenario_id": "order_refund_support_v1",
            "status": "COMPLETED",
            "task_verification_status": "INCONCLUSIVE",
            "pending_approval": None,
        }
    )

    assert response.status == "COMPLETED"
    assert response.task_verification_status == "INCONCLUSIVE"


def test_run_response_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        RunResponse.model_validate(
            {
                "run_id": "run-demo-003",
                "scenario_id": "order_refund_support_v1",
                "status": "RUNNING",
                "unexpected_field": "not allowed",
            }
        )
