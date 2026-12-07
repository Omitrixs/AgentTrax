
"""Tests for run status and trace retrieval routes."""

from fastapi.testclient import TestClient

from agenttrax.api.app import create_app
from agenttrax.api.sessions import RunSessionManager
from agenttrax.scenarios.state import SCENARIO_ID


def make_client() -> TestClient:
    return TestClient(create_app(RunSessionManager()))


def test_get_run_returns_current_run_status() -> None:
    with make_client() as client:
        created = client.post(
            "/api/v1/runs",
            json={"scenario_id": SCENARIO_ID},
        )
        run_id = created.json()["run_id"]

        response = client.get(f"/api/v1/runs/{run_id}")

    assert response.status_code == 200

    body = response.json()
    assert body["run_id"] == run_id
    assert body["scenario_id"] == SCENARIO_ID
    assert body["status"] == "AWAITING_APPROVAL"
    assert body["pending_approval"]["action_id"].endswith(
        "-action-002"
    )


def test_get_run_returns_safe_not_found_error() -> None:
    with make_client() as client:
        response = client.get("/api/v1/runs/unknown-run")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RUN_NOT_FOUND"


def test_get_trace_returns_ordered_lifecycle_events() -> None:
    with make_client() as client:
        created = client.post(
            "/api/v1/runs",
            json={"scenario_id": SCENARIO_ID},
        )
        run_id = created.json()["run_id"]

        response = client.get(f"/api/v1/runs/{run_id}/trace")

    assert response.status_code == 200

    body = response.json()
    assert body["run_id"] == run_id

    events = body["events"]
    assert len(events) == 7
    assert [event["sequence"] for event in events] == list(
        range(1, 8)
    )
    assert events[0]["event_type"] == "PROPOSAL_CREATED"
    assert events[-1]["event_type"] == "APPROVAL_REQUESTED"


def test_get_trace_returns_not_found_for_unknown_run() -> None:
    with make_client() as client:
        response = client.get("/api/v1/runs/unknown-run/trace")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RUN_NOT_FOUND"
