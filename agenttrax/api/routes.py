
"""HTTP routes for the AgentTrax API."""

from __future__ import annotations

from fastapi import APIRouter, Request

from agenttrax.api.errors import ApiError
from agenttrax.api.schemas import (
    ApiErrorCode,
    ApprovalDecisionRequest,
    PendingApprovalSummary,
    RunResponse,
    StartRunRequest,
    TraceEventResponse,
    TraceResponse,
)
from agenttrax.api.sessions import (
    ActionNotFoundError,
    ApprovalConflictError,
    RunSession,
    RunSessionManager,
    RunSessionNotFoundError,
    UnsupportedScenarioError,
)

router = APIRouter(prefix="/api/v1", tags=["runs"])


def _request_id(request: Request) -> str:
    """Retrieve the request ID assigned by the API middleware."""
    return request.state.request_id


def _to_run_response(session: RunSession) -> RunResponse:
    """Convert an internal session into its safe public response."""

    with session.lock:
        pending_approval = None

        if session.pending_proposal is not None:
            pending_approval = PendingApprovalSummary(
                action_id=session.pending_proposal.action_id,
                tool_name=session.pending_proposal.tool_name,
            )

        verification_status = session.task_verification_status

        return RunResponse(
            run_id=session.run_id,
            scenario_id=session.scenario_id,
            status=session.status.value,
            task_verification_status=(
                verification_status.value
                if verification_status is not None
                else None
            ),
            pending_approval=pending_approval,
        )


@router.post(
    "/runs",
    response_model=RunResponse,
    status_code=201,
    summary="Start an AgentTrax scenario run",
    description=(
        "Starts the supported order-refund scenario and pauses "
        "when the refund action requires approval."
    ),
)
def start_run(
    payload: StartRunRequest,
    request: Request,
) -> RunResponse:
    """Start a new scenario through the existing session manager."""

    manager: RunSessionManager = request.app.state.session_manager

    try:
        session = manager.start_run(payload.scenario_id)
    except UnsupportedScenarioError as exc:
        raise ApiError(
            ApiErrorCode.UNSUPPORTED_SCENARIO,
            _request_id(request),
        ) from exc

    return _to_run_response(session)


@router.get(
    "/runs/{run_id}",
    response_model=RunResponse,
    summary="Retrieve run status",
)
def get_run(run_id: str, request: Request) -> RunResponse:
    """Retrieve the current status of one run."""

    manager: RunSessionManager = request.app.state.session_manager

    try:
        session = manager.get_session(run_id)
    except RunSessionNotFoundError as exc:
        raise ApiError(
            ApiErrorCode.RUN_NOT_FOUND,
            _request_id(request),
        ) from exc

    return _to_run_response(session)


@router.get(
    "/runs/{run_id}/trace",
    response_model=TraceResponse,
    summary="Retrieve run trace",
)
def get_run_trace(run_id: str, request: Request) -> TraceResponse:
    """Return the run's recorded lifecycle events in sequence order."""

    manager: RunSessionManager = request.app.state.session_manager

    try:
        session = manager.get_session(run_id)
    except RunSessionNotFoundError as exc:
        raise ApiError(
            ApiErrorCode.RUN_NOT_FOUND,
            _request_id(request),
        ) from exc

    with session.lock:
        events = session.recorder.get_events()

        return TraceResponse(
            run_id=session.run_id,
            events=tuple(
                TraceEventResponse(
                    event_id=event.event_id,
                    sequence=event.sequence,
                    event_type=event.event_type.value,
                    task_id=event.task_id,
                    action_id=event.action_id,
                    timestamp=event.timestamp,
                    details=dict(event.details),
                )
                for event in events
            ),
        )


@router.post(
    "/runs/{run_id}/approvals/{action_id}",
    response_model=RunResponse,
    summary="Approve or deny a pending action",
    description=(
        "Applies an approval decision to the exact pending action "
        "and resumes or terminates the scenario run."
    ),
)
def decide_run_approval(
    run_id: str,
    action_id: str,
    payload: ApprovalDecisionRequest,
    request: Request,
) -> RunResponse:
    """Apply a decision to a run's pending approval."""

    manager: RunSessionManager = request.app.state.session_manager

    try:
        session = manager.decide_approval(
            run_id=run_id,
            action_id=action_id,
            decision=payload.decision,
        )
    except RunSessionNotFoundError as exc:
        raise ApiError(
            ApiErrorCode.RUN_NOT_FOUND,
            _request_id(request),
        ) from exc
    except ActionNotFoundError as exc:
        raise ApiError(
            ApiErrorCode.ACTION_NOT_FOUND,
            _request_id(request),
        ) from exc
    except ApprovalConflictError as exc:
        raise ApiError(
            ApiErrorCode.APPROVAL_CONFLICT,
            _request_id(request),
        ) from exc

    return _to_run_response(session)
