"""HTTP application and run-creation tests."""

from fastapi.testclient import TestClient

from agenttrax.api.app import create_app
from agenttrax.api.sessions import RunSessionManager
from agenttrax.scenarios.state import SCENARIO_ID


def make_client() -> TestClient:
    return TestClient(create_app(RunSessionManager()))


def test_create_run_returns_201_and_pending_approval() -> None:
    with make_client() as client:
        response = client.post(
            "/api/v1/runs",
            json={"scenario_id": SCENARIO_ID},
        )

    assert response.status_code == 201

    body = response.json()
    assert body["run_id"]
    assert body["scenario_id"] == SCENARIO_ID
    assert body["status"] == "AWAITING_APPROVAL"
    assert body["task_verification_status"] is None
    assert body["pending_approval"]["action_id"]
    assert body["pending_approval"]["tool_name"]


def test_create_run_rejects_unsupported_scenario() -> None:
    with make_client() as client:
        response = client.post(
            "/api/v1/runs",
            json={"scenario_id": "unsupported_scenario"},
        )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "UNSUPPORTED_SCENARIO"
    assert response.json()["error"]["request_id"]


def test_create_run_rejects_invalid_request_safely() -> None:
    with make_client() as client:
        response = client.post(
            "/api/v1/runs",
            json={
                "scenario_id": " ",
                "private_token": "must-not-be-echoed",
            },
        )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REQUEST"
    assert "must-not-be-echoed" not in response.text


def test_swagger_and_openapi_are_available() -> None:
    with make_client() as client:
        docs_response = client.get("/docs")
        schema_response = client.get("/openapi.json")

    assert docs_response.status_code == 200
    assert schema_response.status_code == 200
    assert "/api/v1/runs" in schema_response.json()["paths"]
    assert "post" in schema_response.json()["paths"]["/api/v1/runs"]
