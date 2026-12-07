
"""Tests for approval decision HTTP routes."""

from fastapi.testclient import TestClient

from agenttrax.api.app import create_app
from agenttrax.api.sessions import RunSessionManager
from agenttrax.scenarios.state import SCENARIO_ID


def make_client() -> TestClient:
    return TestClient(create_app(RunSessionManager()))


def create_pending_run(client: TestClient) -> tuple[str, str]:
    response = client.post(
        "/api/v1/runs",
        json={"scenario_id": SCENARIO_ID},
    )
    assert response.status_code == 201

    body = response.json()
    return (
        body["run_id"],
        body["pending_approval"]["action_id"],
    )


def test_approve_pending_action_completes_verified_run() -> None:
    with make_client() as client:
        run_id, action_id = create_pending_run(client)

        response = client.post(
            f"/api/v1/runs/{run_id}/approvals/{action_id}",
            json={"decision": "approve"},
        )

    assert response.status_code == 200

    body = response.json()
    assert body["run_id"] == run_id
    assert body["status"] == "COMPLETED"
    assert body["task_verification_status"] == "VERIFIED_SUCCESS"
    assert body["pending_approval"] is None


def test_deny_pending_action_completes_verified_failure() -> None:
    with make_client() as client:
        run_id, action_id = create_pending_run(client)

        response = client.post(
            f"/api/v1/runs/{run_id}/approvals/{action_id}",
            json={"decision": "deny"},
        )

    assert response.status_code == 200

    body = response.json()
    assert body["run_id"] == run_id
    assert body["status"] == "COMPLETED"
    assert body["task_verification_status"] == "VERIFIED_FAILURE"
    assert body["pending_approval"] is None


def test_approval_returns_not_found_for_unknown_run() -> None:
    with make_client() as client:
        response = client.post(
            "/api/v1/runs/unknown-run/approvals/unknown-action",
            json={"decision": "approve"},
        )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RUN_NOT_FOUND"


def test_approval_returns_not_found_for_wrong_action() -> None:
    with make_client() as client:
        run_id, _ = create_pending_run(client)

        response = client.post(
            f"/api/v1/runs/{run_id}/approvals/wrong-action",
            json={"decision": "approve"},
        )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ACTION_NOT_FOUND"


def test_duplicate_approval_decision_returns_conflict() -> None:
    with make_client() as client:
        run_id, action_id = create_pending_run(client)
        path = f"/api/v1/runs/{run_id}/approvals/{action_id}"

        first_response = client.post(
            path,
            json={"decision": "approve"},
        )
        second_response = client.post(
            path,
            json={"decision": "approve"},
        )

    assert first_response.status_code == 200
    assert second_response.status_code == 409
    assert second_response.json()["error"]["code"] == "APPROVAL_CONFLICT"


def test_approval_rejects_invalid_decision_safely() -> None:
    with make_client() as client:
        run_id, action_id = create_pending_run(client)

        response = client.post(
            f"/api/v1/runs/{run_id}/approvals/{action_id}",
            json={
                "decision": "accept",
                "private_token": "must-not-be-echoed",
            },
        )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REQUEST"
    assert "must-not-be-echoed" not in response.text


def test_expired_approval_returns_conflict_without_executing_refund() -> None:
    from datetime import UTC, datetime, timedelta

    current_time = [datetime(2026, 1, 1, tzinfo=UTC)]
    manager = RunSessionManager(clock=lambda: current_time[0])

    with TestClient(create_app(manager)) as client:
        run_id, action_id = create_pending_run(client)

        current_time[0] += timedelta(minutes=16)

        response = client.post(
            f"/api/v1/runs/{run_id}/approvals/{action_id}",
            json={"decision": "approve"},
        )

        run_response = client.get(f"/api/v1/runs/{run_id}")
        trace_response = client.get(f"/api/v1/runs/{run_id}/trace")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "APPROVAL_CONFLICT"
    assert response.json()["error"]["request_id"]

    assert run_response.status_code == 200
    run_body = run_response.json()
    assert run_body["status"] == "FAILED"
    assert run_body["task_verification_status"] == "VERIFIED_FAILURE"
    assert run_body["pending_approval"] is None

    assert trace_response.status_code == 200
    event_types = [
        event["event_type"]
        for event in trace_response.json()["events"]
    ]

    assert "APPROVAL_EXPIRED" in event_types
    assert "EXECUTION_SKIPPED" in event_types
    assert "EXECUTION_STARTED" not in event_types
    assert "EXECUTION_SUCCEEDED" not in event_types
