"""Tests for isolated in-memory API run sessions."""

from datetime import UTC, datetime

import pytest

from agenttrax.api.sessions import (
    RunSessionManager,
    RunSessionNotFoundError,
)


def fixed_clock() -> datetime:
    """Return a deterministic timestamp for tests."""
    return datetime(2026, 1, 1, tzinfo=UTC)


def test_create_session_assigns_run_and_task_ids() -> None:
    ids = iter(("run-001", "task-001"))
    manager = RunSessionManager(
        clock=fixed_clock,
        id_factory=lambda: next(ids),
    )

    session = manager.create_session("order_refund_support_v1")

    assert session.run_id == "run-001"
    assert session.task_id == "task-001"
    assert session.scenario_id == "order_refund_support_v1"


def test_created_session_contains_runtime_components() -> None:
    manager = RunSessionManager(clock=fixed_clock)

    session = manager.create_session("order_refund_support_v1")

    assert session.state is not None
    assert session.executor is not None
    assert session.verifier is not None
    assert session.recorder is not None
    assert session.executor.state is session.state


def test_get_session_returns_the_created_session() -> None:
    manager = RunSessionManager(clock=fixed_clock)
    created = manager.create_session("order_refund_support_v1")

    retrieved = manager.get_session(created.run_id)

    assert retrieved is created


def test_separate_sessions_have_unique_ids_and_runtime_components() -> None:
    manager = RunSessionManager(clock=fixed_clock)

    first = manager.create_session("order_refund_support_v1")
    second = manager.create_session("order_refund_support_v1")

    assert first.run_id != second.run_id
    assert first.task_id != second.task_id

    assert first.state is not second.state
    assert first.executor is not second.executor
    assert first.verifier is not second.verifier
    assert first.recorder is not second.recorder
    assert first.lock is not second.lock

    assert first.executor.state is first.state
    assert second.executor.state is second.state


def test_unknown_run_id_raises_not_found_error() -> None:
    manager = RunSessionManager(clock=fixed_clock)

    with pytest.raises(RunSessionNotFoundError):
        manager.get_session("unknown-run")


@pytest.mark.parametrize("scenario_id", ["", " ", "\t"])
def test_create_session_rejects_blank_scenario_id(scenario_id: str) -> None:
    manager = RunSessionManager(clock=fixed_clock)

    with pytest.raises(ValueError, match="scenario_id"):
        manager.create_session(scenario_id)


def test_create_session_rejects_duplicate_run_id() -> None:
    ids = iter(("run-001", "task-001", "run-001", "task-002"))
    manager = RunSessionManager(
        clock=fixed_clock,
        id_factory=lambda: next(ids),
    )

    manager.create_session("order_refund_support_v1")

    with pytest.raises(RuntimeError, match="duplicate run ID"):
        manager.create_session("order_refund_support_v1")

def test_create_session_rejects_duplicate_task_id() -> None:
    ids = iter(("run-001", "task-001", "run-002", "task-001"))
    manager = RunSessionManager(
        clock=fixed_clock,
        id_factory=lambda: next(ids),
    )

    manager.create_session("order_refund_support_v1")

    with pytest.raises(RuntimeError, match="duplicate task ID"):
        manager.create_session("order_refund_support_v1")

def test_start_run_pauses_at_pending_approval() -> None:
    from agenttrax.api.sessions import RunStatus

    ids = iter(("run-start-001", "task-start-001"))
    manager = RunSessionManager(
        clock=fixed_clock,
        id_factory=lambda: next(ids),
    )

    session = manager.start_run("order_refund_support_v1")

    assert session.status == RunStatus.AWAITING_APPROVAL
    assert session.pending_proposal is not None
    assert session.pending_decision is not None
    assert session.approval_id is not None
    assert session.task_verification_status is None


def test_start_run_records_expected_seven_trace_events() -> None:
    from agenttrax.contracts.tracing import TraceEventType

    manager = RunSessionManager(clock=fixed_clock)
    session = manager.start_run("order_refund_support_v1")

    events = session.recorder.get_task_events(session.task_id)

    assert len(events) == 7
    assert [event.event_type for event in events] == [
        TraceEventType.PROPOSAL_CREATED,
        TraceEventType.POLICY_DECIDED,
        TraceEventType.EXECUTION_SKIPPED,
        TraceEventType.VERIFICATION_COMPLETED,
        TraceEventType.PROPOSAL_CREATED,
        TraceEventType.POLICY_DECIDED,
        TraceEventType.APPROVAL_REQUESTED,
    ]


def test_start_run_records_blocked_refund_without_state_change() -> None:
    from agenttrax.contracts.tracing import TraceEventType

    manager = RunSessionManager(clock=fixed_clock)
    session = manager.start_run("order_refund_support_v1")

    events = session.recorder.get_task_events(session.task_id)
    blocked_events = events[:4]

    assert all(
        event.action_id == f"{session.run_id}-action-001"
        for event in blocked_events
    )
    assert blocked_events[2].event_type == TraceEventType.EXECUTION_SKIPPED
    assert blocked_events[3].event_type == TraceEventType.VERIFICATION_COMPLETED

    snapshot = session.state.snapshot()
    assert snapshot.order.refunded_minor_units == 0
    assert snapshot.order.remaining_refundable_minor_units == 12999


def test_start_run_retains_exact_refund_proposal_and_approval_decision() -> None:
    from agenttrax.contracts.models import PolicyDecisionType

    manager = RunSessionManager(clock=fixed_clock)
    session = manager.start_run("order_refund_support_v1")

    assert session.pending_proposal is not None
    assert session.pending_decision is not None

    assert session.pending_proposal.action_id == (
        f"{session.run_id}-action-002"
    )
    assert session.pending_proposal.task_id == session.task_id
    assert session.pending_proposal.tool_name == "issue_refund"
    assert session.pending_proposal.arguments["amount_minor_units"] == 2500
    assert (
        session.pending_decision.decision
        == PolicyDecisionType.REQUIRE_APPROVAL
    )
    assert (
        session.pending_decision.action_id
        == session.pending_proposal.action_id
    )


def test_start_run_keeps_approval_pending_and_does_not_execute_refund() -> None:
    manager = RunSessionManager(clock=fixed_clock)
    session = manager.start_run("order_refund_support_v1")

    assert session.approval_id is not None

    approval_status = session.executor.get_approval_status(
        session.approval_id
    )
    if hasattr(approval_status, "status"):
        approval_status = approval_status.status

    status_value = getattr(approval_status, "value", approval_status)
    assert status_value == "PENDING"

    snapshot = session.state.snapshot()
    assert snapshot.order.refunded_minor_units == 0
    assert snapshot.order.remaining_refundable_minor_units == 12999
    assert snapshot.support_case.status.value == "OPEN"
    assert snapshot.support_case.notes == ()


def test_start_run_does_not_record_approval_or_execution_events() -> None:
    from agenttrax.contracts.tracing import TraceEventType

    manager = RunSessionManager(clock=fixed_clock)
    session = manager.start_run("order_refund_support_v1")

    event_types = [
        event.event_type
        for event in session.recorder.get_task_events(session.task_id)
    ]

    assert TraceEventType.APPROVAL_GRANTED not in event_types
    assert TraceEventType.APPROVAL_DENIED not in event_types
    assert TraceEventType.EXECUTION_STARTED not in event_types
    assert TraceEventType.EXECUTION_SUCCEEDED not in event_types


def test_start_run_rejects_unsupported_scenario_without_creating_session() -> None:
    from agenttrax.api.sessions import (
        RunSessionNotFoundError,
        UnsupportedScenarioError,
    )

    ids = iter(("run-unused-001", "task-unused-001"))
    manager = RunSessionManager(
        clock=fixed_clock,
        id_factory=lambda: next(ids),
    )

    with pytest.raises(UnsupportedScenarioError):
        manager.start_run("unsupported_scenario")

    with pytest.raises(RunSessionNotFoundError):
        manager.get_session("run-unused-001")


def test_started_runs_have_independent_state_and_trace_records() -> None:
    manager = RunSessionManager(clock=fixed_clock)

    first = manager.start_run("order_refund_support_v1")
    second = manager.start_run("order_refund_support_v1")

    assert first.run_id != second.run_id
    assert first.task_id != second.task_id
    assert first.approval_id != second.approval_id
    assert first.state is not second.state
    assert first.executor is not second.executor
    assert first.recorder is not second.recorder

    assert len(first.recorder.get_task_events(first.task_id)) == 7
    assert len(second.recorder.get_task_events(second.task_id)) == 7

    assert first.state.snapshot() == second.state.snapshot()
    assert first.state.snapshot().order.refunded_minor_units == 0


# AT-10 Stage 4: approval decisions and workflow resumption.


def test_approve_resumes_and_completes_the_entire_workflow() -> None:
    from agenttrax.api.sessions import RunStatus
    from agenttrax.contracts.models import (
        VerificationStatus,
        compute_proposal_digest,
    )
    from agenttrax.contracts.tracing import TraceEventType

    manager = RunSessionManager(clock=fixed_clock)
    session = manager.start_run("order_refund_support_v1")

    original_proposal = session.pending_proposal
    assert original_proposal is not None
    action_id = original_proposal.action_id

    result = manager.decide_approval(
        session.run_id,
        action_id,
        "approve",
    )

    assert result is session
    assert session.status == RunStatus.COMPLETED
    assert session.task_verification_status == (
        VerificationStatus.VERIFIED_SUCCESS
    )
    assert session.approval_evidence is not None
    assert session.approval_evidence.action_id == action_id
    assert session.approval_evidence.proposal_digest == (
        compute_proposal_digest(original_proposal)
    )

    snapshot = session.state.snapshot()
    assert snapshot.order.refunded_minor_units == 2500
    assert snapshot.order.remaining_refundable_minor_units == 10499
    assert snapshot.support_case.status.value == "CLOSED"
    assert tuple(
        note.note for note in snapshot.support_case.notes
    ) == ("Refund of USD 25.00 processed and verified.",)

    events = session.recorder.get_task_events(session.task_id)
    event_types = [event.event_type for event in events]

    assert len(events) == 22
    assert event_types.count(TraceEventType.APPROVAL_REQUESTED) == 1
    assert event_types.count(TraceEventType.APPROVAL_GRANTED) == 1
    assert event_types.count(TraceEventType.APPROVAL_DENIED) == 0
    assert event_types.count(TraceEventType.APPROVAL_EXPIRED) == 0
    assert event_types.count(TraceEventType.EXECUTION_STARTED) == 3
    assert event_types.count(TraceEventType.EXECUTION_SUCCEEDED) == 3
    assert event_types.count(TraceEventType.EXECUTION_SKIPPED) == 1
    assert event_types.count(TraceEventType.VERIFICATION_COMPLETED) == 5

    assert events[-1].event_type == TraceEventType.VERIFICATION_COMPLETED
    assert events[-1].action_id is None

    assert session.pending_proposal is None
    assert session.pending_decision is None
    assert session.approval_id is None


def test_deny_records_skipped_execution_and_verified_task_failure() -> None:
    from agenttrax.api.sessions import RunStatus
    from agenttrax.contracts.models import VerificationStatus
    from agenttrax.contracts.tracing import TraceEventType

    manager = RunSessionManager(clock=fixed_clock)
    session = manager.start_run("order_refund_support_v1")
    action_id = session.pending_proposal.action_id

    manager.decide_approval(session.run_id, action_id, "deny")

    assert session.status == RunStatus.COMPLETED
    assert session.task_verification_status == (
        VerificationStatus.VERIFIED_FAILURE
    )

    snapshot = session.state.snapshot()
    assert snapshot.order.refunded_minor_units == 0
    assert snapshot.order.remaining_refundable_minor_units == 12999
    assert snapshot.support_case.status.value == "OPEN"
    assert snapshot.support_case.notes == ()

    events = session.recorder.get_task_events(session.task_id)
    action_events = [
        event for event in events if event.action_id == action_id
    ]
    event_types = [event.event_type for event in action_events]

    assert TraceEventType.APPROVAL_DENIED in event_types
    assert TraceEventType.EXECUTION_SKIPPED in event_types
    assert TraceEventType.EXECUTION_STARTED not in event_types
    assert TraceEventType.EXECUTION_SUCCEEDED not in event_types
    assert event_types[-1] == TraceEventType.VERIFICATION_COMPLETED

    assert session.pending_proposal is None
    assert session.approval_id is None


def test_expired_approval_is_rejected_without_executing_refund() -> None:
    from datetime import timedelta

    from agenttrax.api.sessions import (
        ApprovalConflictError,
        RunStatus,
    )
    from agenttrax.contracts.models import VerificationStatus
    from agenttrax.contracts.tracing import TraceEventType

    current_time = [fixed_clock()]
    manager = RunSessionManager(clock=lambda: current_time[0])
    session = manager.start_run("order_refund_support_v1")
    action_id = session.pending_proposal.action_id

    current_time[0] += timedelta(minutes=16)

    with pytest.raises(ApprovalConflictError, match="expired"):
        manager.decide_approval(session.run_id, action_id, "approve")

    assert session.status == RunStatus.FAILED
    assert session.task_verification_status == (
        VerificationStatus.VERIFIED_FAILURE
    )

    snapshot = session.state.snapshot()
    assert snapshot.order.refunded_minor_units == 0
    assert snapshot.order.remaining_refundable_minor_units == 12999
    assert snapshot.support_case.status.value == "OPEN"

    events = session.recorder.get_task_events(session.task_id)
    action_events = [
        event for event in events if event.action_id == action_id
    ]
    event_types = [event.event_type for event in action_events]

    assert TraceEventType.APPROVAL_EXPIRED in event_types
    assert TraceEventType.EXECUTION_SKIPPED in event_types
    assert TraceEventType.EXECUTION_STARTED not in event_types
    assert TraceEventType.EXECUTION_SUCCEEDED not in event_types
    assert event_types[-1] == TraceEventType.VERIFICATION_COMPLETED

    assert session.pending_proposal is None
    assert session.approval_id is None


def test_wrong_action_id_does_not_consume_pending_approval() -> None:
    from agenttrax.api.sessions import ActionNotFoundError, RunStatus

    manager = RunSessionManager(clock=fixed_clock)
    session = manager.start_run("order_refund_support_v1")
    original_approval_id = session.approval_id

    with pytest.raises(ActionNotFoundError):
        manager.decide_approval(
            session.run_id,
            "some-other-action",
            "approve",
        )

    assert session.status == RunStatus.AWAITING_APPROVAL
    assert session.approval_id == original_approval_id
    assert session.executor.get_approval_status(original_approval_id) == "PENDING" or (
        getattr(
            session.executor.get_approval_status(original_approval_id),
            "value",
            None,
        )
        == "PENDING"
    )
    assert session.state.snapshot().order.refunded_minor_units == 0
    assert len(session.recorder.get_task_events(session.task_id)) == 7


def test_duplicate_approval_attempt_cannot_execute_refund_twice() -> None:
    from agenttrax.api.sessions import ApprovalConflictError, RunStatus
    from agenttrax.contracts.tracing import TraceEventType

    manager = RunSessionManager(clock=fixed_clock)
    session = manager.start_run("order_refund_support_v1")
    action_id = session.pending_proposal.action_id

    manager.decide_approval(session.run_id, action_id, "approve")

    with pytest.raises(ApprovalConflictError):
        manager.decide_approval(session.run_id, action_id, "approve")

    assert session.status == RunStatus.COMPLETED
    assert session.state.snapshot().order.refunded_minor_units == 2500

    events = session.recorder.get_task_events(session.task_id)
    action_events = [
        event for event in events if event.action_id == action_id
    ]
    event_types = [event.event_type for event in action_events]

    assert event_types.count(TraceEventType.APPROVAL_GRANTED) == 1
    assert event_types.count(TraceEventType.EXECUTION_SUCCEEDED) == 1


def test_duplicate_denial_attempt_cannot_change_terminal_run() -> None:
    from agenttrax.api.sessions import ApprovalConflictError, RunStatus
    from agenttrax.contracts.tracing import TraceEventType

    manager = RunSessionManager(clock=fixed_clock)
    session = manager.start_run("order_refund_support_v1")
    action_id = session.pending_proposal.action_id

    manager.decide_approval(session.run_id, action_id, "deny")

    with pytest.raises(ApprovalConflictError):
        manager.decide_approval(session.run_id, action_id, "deny")

    assert session.status == RunStatus.COMPLETED
    assert session.state.snapshot().order.refunded_minor_units == 0

    events = session.recorder.get_task_events(session.task_id)
    action_events = [
        event for event in events if event.action_id == action_id
    ]
    assert sum(
        event.event_type == TraceEventType.APPROVAL_DENIED
        for event in action_events
    ) == 1


def test_concurrent_approval_attempts_execute_refund_exactly_once() -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from agenttrax.api.sessions import ApprovalConflictError, RunStatus
    from agenttrax.contracts.tracing import TraceEventType

    manager = RunSessionManager(clock=fixed_clock)
    session = manager.start_run("order_refund_support_v1")
    action_id = session.pending_proposal.action_id
    barrier = Barrier(2)

    def submit_approval():
        barrier.wait()
        try:
            return manager.decide_approval(
                session.run_id,
                action_id,
                "approve",
            )
        except ApprovalConflictError as exc:
            return exc

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: submit_approval(), range(2)))

    successes = [result for result in results if result is session]
    conflicts = [
        result
        for result in results
        if isinstance(result, ApprovalConflictError)
    ]

    assert len(successes) == 1
    assert len(conflicts) == 1
    assert session.status == RunStatus.COMPLETED
    assert session.state.snapshot().order.refunded_minor_units == 2500

    events = session.recorder.get_task_events(session.task_id)
    action_events = [
        event for event in events if event.action_id == action_id
    ]

    assert sum(
        event.event_type == TraceEventType.APPROVAL_GRANTED
        for event in action_events
    ) == 1
    assert sum(
        event.event_type == TraceEventType.EXECUTION_SUCCEEDED
        for event in action_events
    ) == 1

    assert [event.sequence for event in events] == list(
        range(1, len(events) + 1)
    )
