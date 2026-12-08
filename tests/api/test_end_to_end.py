"""End-to-end HTTP integration test for the AgentTrax API."""

from collections import Counter

from fastapi.testclient import TestClient

from agenttrax.api.app import create_app
from agenttrax.api.sessions import RunSessionManager
from agenttrax.scenarios.state import SCENARIO_ID


def test_complete_run_approval_status_and_trace_workflow() -> None:
    manager = RunSessionManager()

    with TestClient(create_app(manager)) as client:
        # 1. Start the scenario through the HTTP API.
        created = client.post(
            "/api/v1/runs",
            json={"scenario_id": SCENARIO_ID},
        )

        assert created.status_code == 201

        created_body = created.json()
        run_id = created_body["run_id"]
        pending_approval = created_body["pending_approval"]
        action_id = pending_approval["action_id"]

        assert created_body["status"] == "AWAITING_APPROVAL"
        assert created_body["task_verification_status"] is None
        assert action_id == f"{run_id}-action-002"

        # 2. Retrieve the initial trace and confirm the blocked refund.
        initial_trace_response = client.get(
            f"/api/v1/runs/{run_id}/trace"
        )

        assert initial_trace_response.status_code == 200

        initial_events = initial_trace_response.json()["events"]

        assert len(initial_events) == 7
        assert [event["sequence"] for event in initial_events] == list(
            range(1, 8)
        )

        blocked_action_id = f"{run_id}-action-001"
        blocked_events = initial_events[:4]

        assert all(
            event["action_id"] == blocked_action_id
            for event in blocked_events
        )
        assert blocked_events[2]["event_type"] == "EXECUTION_SKIPPED"
        assert (
            blocked_events[3]["event_type"]
            == "VERIFICATION_COMPLETED"
        )

        # 3. Confirm the approval request belongs to the pending refund.
        approval_requested = initial_events[-1]

        assert approval_requested["action_id"] == action_id
        assert approval_requested["event_type"] == "APPROVAL_REQUESTED"

        # 4. Approve the pending action through the HTTP API.
        approval_response = client.post(
            f"/api/v1/runs/{run_id}/approvals/{action_id}",
            json={"decision": "approve"},
        )

        assert approval_response.status_code == 200

        approval_body = approval_response.json()

        assert approval_body["run_id"] == run_id
        assert approval_body["status"] == "COMPLETED"
        assert (
            approval_body["task_verification_status"]
            == "VERIFIED_SUCCESS"
        )
        assert approval_body["pending_approval"] is None

        # 5. Retrieve the updated run status independently.
        status_response = client.get(f"/api/v1/runs/{run_id}")

        assert status_response.status_code == 200

        status_body = status_response.json()

        assert status_body["status"] == "COMPLETED"
        assert (
            status_body["task_verification_status"]
            == "VERIFIED_SUCCESS"
        )
        assert status_body["pending_approval"] is None

        # 6. Retrieve the complete trace after workflow completion.
        final_trace_response = client.get(
            f"/api/v1/runs/{run_id}/trace"
        )

        assert final_trace_response.status_code == 200

        final_events = final_trace_response.json()["events"]

        assert len(final_events) == 22
        assert [event["sequence"] for event in final_events] == list(
            range(1, 23)
        )
        assert final_events[:7] == initial_events

        event_counts = Counter(
            event["event_type"] for event in final_events
        )

        assert event_counts["APPROVAL_REQUESTED"] == 1
        assert event_counts["APPROVAL_GRANTED"] == 1
        assert event_counts["APPROVAL_DENIED"] == 0
        assert event_counts["APPROVAL_EXPIRED"] == 0
        assert event_counts["EXECUTION_STARTED"] == 3
        assert event_counts["EXECUTION_SUCCEEDED"] == 3
        assert event_counts["EXECUTION_SKIPPED"] == 1
        assert event_counts["VERIFICATION_COMPLETED"] == 5

        assert final_events[-1]["event_type"] == "VERIFICATION_COMPLETED"
        assert final_events[-1]["action_id"] is None

    # 7. Confirm final scenario state against the existing showcase behavior.
    session = manager.get_session(run_id)
    snapshot = session.state.snapshot()

    assert snapshot.order.refunded_minor_units == 2500
    assert snapshot.order.remaining_refundable_minor_units == 10499
    assert snapshot.support_case.status.value == "CLOSED"
    assert tuple(
        case_note.note for case_note in snapshot.support_case.notes
    ) == (
        "Refund of USD 25.00 processed and verified.",
    )
