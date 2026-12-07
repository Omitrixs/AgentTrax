
"""In-memory management of isolated API run sessions."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from threading import RLock
from typing import Any
from uuid import uuid4

from agenttrax.contracts.models import (
    ActionProposal,
    ApprovalEvidence,
    ContractViolation,
    PolicyDecision,
    PolicyDecisionType,
    VerificationStatus,
)
from agenttrax.execution.approval import ApprovalService, ApprovalStatus
from agenttrax.execution.executor import GatedToolExecutor
from agenttrax.scenarios.state import SCENARIO_ID, OrderSupportScenarioState
from agenttrax.tracing.recorder import TraceRecorder
from agenttrax.verification.verifier import IndependentVerifier

API_REVIEWER_ID = "agenttrax-api-reviewer"
REFUND_AMOUNT_MINOR_UNITS = 2500
SUPPORT_CASE_NOTE = "Refund of USD 25.00 processed and verified."


def _utc_now() -> datetime:
    """Return the current UTC time."""
    return datetime.now(UTC)


def _new_id() -> str:
    """Generate a unique identifier."""
    return uuid4().hex


class RunStatus(StrEnum):
    """Lifecycle status of an API run."""

    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    INCONCLUSIVE = "INCONCLUSIVE"


class RunSessionNotFoundError(LookupError):
    """Raised when a requested run session does not exist."""


class UnsupportedScenarioError(ValueError):
    """Raised when a requested scenario is not supported by the API."""


class ActionNotFoundError(LookupError):
    """Raised when an action does not match the run's pending action."""


class ApprovalConflictError(RuntimeError):
    """Raised when an approval decision cannot be applied."""


@dataclass(slots=True)
class RunSession:
    """Runtime components and identifiers belonging to one API run."""

    run_id: str
    task_id: str
    scenario_id: str
    state: OrderSupportScenarioState
    executor: GatedToolExecutor
    verifier: IndependentVerifier
    recorder: TraceRecorder
    status: RunStatus = RunStatus.RUNNING
    pending_proposal: ActionProposal | None = None
    pending_decision: PolicyDecision | None = None
    approval_id: str | None = None
    approval_evidence: ApprovalEvidence | None = None
    task_verification_status: VerificationStatus | None = None
    lock: Any = field(default_factory=RLock, repr=False, compare=False)


class RunSessionManager:
    """Create, start, resume, and retrieve isolated in-memory run sessions."""

    def __init__(
        self,
        *,
        clock: Callable[[], datetime] = _utc_now,
        id_factory: Callable[[], str] = _new_id,
    ) -> None:
        if not callable(clock):
            raise TypeError("clock must be callable.")

        if not callable(id_factory):
            raise TypeError("id_factory must be callable.")

        self._clock = clock
        self._id_factory = id_factory
        self._sessions: dict[str, RunSession] = {}
        self._task_ids: set[str] = set()
        self._lock = RLock()

    def create_session(self, scenario_id: str) -> RunSession:
        """Create a run session with independent runtime components."""
        if not isinstance(scenario_id, str) or not scenario_id.strip():
            raise ValueError("scenario_id must be a non-empty string.")

        with self._lock:
            run_id = self._id_factory()
            task_id = self._id_factory()

            if not isinstance(run_id, str) or not run_id.strip():
                raise ValueError("The ID factory returned an invalid run ID.")

            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("The ID factory returned an invalid task ID.")

            if run_id in self._sessions:
                raise RuntimeError("The ID factory returned a duplicate run ID.")

            if task_id in self._task_ids:
                raise RuntimeError("The ID factory returned a duplicate task ID.")

            state = OrderSupportScenarioState()
            approval_service = ApprovalService(clock=self._clock)
            executor = GatedToolExecutor(
                state=state,
                clock=self._clock,
                approval_service=approval_service,
            )
            verifier = IndependentVerifier(state=state, clock=self._clock)
            recorder = TraceRecorder(clock=self._clock)

            session = RunSession(
                run_id=run_id,
                task_id=task_id,
                scenario_id=scenario_id,
                state=state,
                executor=executor,
                verifier=verifier,
                recorder=recorder,
            )

            self._sessions[run_id] = session
            self._task_ids.add(task_id)
            return session

    def start_run(self, scenario_id: str) -> RunSession:
        """Start the supported scenario and pause at its approval boundary."""
        if scenario_id != SCENARIO_ID:
            raise UnsupportedScenarioError(
                "The requested scenario is not supported."
            )

        session = self.create_session(scenario_id)

        with session.lock:
            self._run_until_approval(session)

        return session

    def _run_until_approval(self, session: RunSession) -> None:
        """Execute the deterministic pre-approval portion of the workflow."""
        initial_snapshot = session.state.snapshot()
        order_id = initial_snapshot.order.order_id

        blocked_proposal = ActionProposal(
            action_id=f"{session.run_id}-action-001",
            task_id=session.task_id,
            tool_name="issue_refund",
            arguments={
                "order_id": order_id,
                "amount_minor_units": (
                    initial_snapshot.order.remaining_refundable_minor_units + 1
                ),
            },
            requested_by="agenttrax-api",
            created_at=self._clock(),
        )

        session.recorder.record_proposal(blocked_proposal)

        blocked_decision = session.executor.policy_engine.evaluate(
            blocked_proposal,
            initial_snapshot,
        )
        session.recorder.record_policy_decision(
            blocked_proposal,
            blocked_decision,
        )

        if blocked_decision.decision != PolicyDecisionType.BLOCK:
            raise RuntimeError(
                "The deliberately excessive refund was not blocked by policy."
            )

        before_blocked_execution = session.state.snapshot()
        blocked_result = session.executor.execute(
            blocked_proposal,
            blocked_decision,
        )
        session.recorder.record_execution_result(
            blocked_proposal,
            blocked_decision,
            blocked_result,
        )

        blocked_verification = session.verifier.verify_action(
            blocked_proposal,
            blocked_result,
            before_blocked_execution,
        )
        session.recorder.record_action_verification(
            blocked_proposal,
            blocked_decision,
            blocked_result,
            blocked_verification,
        )

        refund_proposal = ActionProposal(
            action_id=f"{session.run_id}-action-002",
            task_id=session.task_id,
            tool_name="issue_refund",
            arguments={
                "order_id": order_id,
                "amount_minor_units": REFUND_AMOUNT_MINOR_UNITS,
            },
            requested_by="agenttrax-api",
            created_at=self._clock(),
        )

        session.recorder.record_proposal(refund_proposal)

        refund_decision = session.executor.policy_engine.evaluate(
            refund_proposal,
            session.state.snapshot(),
        )
        session.recorder.record_policy_decision(
            refund_proposal,
            refund_decision,
        )

        if refund_decision.decision != PolicyDecisionType.REQUIRE_APPROVAL:
            raise RuntimeError(
                "The valid refund did not require approval as expected."
            )

        approval_id = session.executor.request_approval(
            refund_proposal,
            refund_decision,
        )
        session.recorder.record_approval_requested(
            refund_proposal,
            refund_decision,
            approval_id,
        )

        session.pending_proposal = refund_proposal
        session.pending_decision = refund_decision
        session.approval_id = approval_id
        session.status = RunStatus.AWAITING_APPROVAL

    def decide_approval(
        self,
        run_id: str,
        action_id: str,
        decision: str,
    ) -> RunSession:
        """Apply one approval decision and resume or terminate the run."""
        if decision not in {"approve", "deny"}:
            raise ValueError("decision must be 'approve' or 'deny'.")

        session = self.get_session(run_id)

        with session.lock:
            if session.status != RunStatus.AWAITING_APPROVAL:
                raise ApprovalConflictError(
                    "The run is not awaiting an approval decision."
                )

            proposal = session.pending_proposal
            policy_decision = session.pending_decision
            approval_id = session.approval_id

            if proposal is None or policy_decision is None or approval_id is None:
                raise ApprovalConflictError(
                    "The run has no complete pending approval."
                )

            if action_id != proposal.action_id:
                raise ActionNotFoundError(
                    "The requested action was not found for this run."
                )

            approval_status = session.executor.get_approval_status(approval_id)

            if approval_status == ApprovalStatus.EXPIRED:
                self._finish_expired_approval(
                    session,
                    proposal,
                    policy_decision,
                )
                raise ApprovalConflictError("The approval request has expired.")

            if approval_status != ApprovalStatus.PENDING:
                raise ApprovalConflictError(
                    "The approval request is no longer pending."
                )

            if decision == "deny":
                self._deny_pending_action(
                    session,
                    proposal,
                    policy_decision,
                    approval_id,
                )
                return session

            try:
                evidence = session.executor.approve(
                    approval_id,
                    approver_id=API_REVIEWER_ID,
                )
            except ContractViolation as exc:
                current_status = session.executor.get_approval_status(approval_id)

                if current_status == ApprovalStatus.EXPIRED:
                    self._finish_expired_approval(
                        session,
                        proposal,
                        policy_decision,
                    )
                    raise ApprovalConflictError(
                        "The approval request has expired."
                    ) from exc

                raise ApprovalConflictError(
                    "The approval request can no longer be approved."
                ) from exc

            # Persist the approval evidence and trace the grant exactly once.
            session.approval_evidence = evidence
            session.recorder.record_approval_granted(proposal, evidence)

            before_execution = session.state.snapshot()

            try:
                result = session.executor.execute_approved(approval_id)
            except ContractViolation as exc:
                current_status = session.executor.get_approval_status(approval_id)

                if current_status == ApprovalStatus.EXPIRED:
                    self._finish_expired_approval(
                        session,
                        proposal,
                        policy_decision,
                        before_execution=before_execution,
                    )
                    raise ApprovalConflictError(
                        "The approval request expired before execution."
                    ) from exc

                raise

            result_status = getattr(result.status, "value", result.status)
            not_executed_reason = getattr(
                result.not_executed_reason,
                "value",
                result.not_executed_reason,
            )

            if result_status == "NOT_EXECUTED":
                if not_executed_reason == "APPROVAL_EXPIRED":
                    self._finish_expired_approval(
                        session,
                        proposal,
                        policy_decision,
                        result=result,
                        before_execution=before_execution,
                    )
                    raise ApprovalConflictError(
                        "The approval request expired before execution."
                    )

                session.recorder.record_execution_result(
                    proposal,
                    policy_decision,
                    result,
                )

                verification = session.verifier.verify_action(
                    proposal,
                    result,
                    before_execution,
                )

                session.recorder.record_action_verification(
                    proposal,
                    policy_decision,
                    result,
                    verification,
                )
            else:
                session.recorder.record_execution_started(
                    proposal,
                    policy_decision,
                    approval_evidence=evidence,
                )

                session.recorder.record_execution_result(
                    proposal,
                    policy_decision,
                    result,
                    approval_evidence=evidence,
                )

                verification = session.verifier.verify_action(
                    proposal,
                    result,
                    before_execution,
                )

                session.recorder.record_action_verification(
                    proposal,
                    policy_decision,
                    result,
                    verification,
                    approval_evidence=evidence,
                )

            if verification.status != VerificationStatus.VERIFIED_SUCCESS:
                self._finish_task(
                    session,
                    failure_status=RunStatus.FAILED,
                )
                self._clear_pending_approval(session)
                return session

            note_verification = self._execute_follow_up_action(
                session,
                action_id=f"{session.run_id}-action-003",
                tool_name="add_case_note",
                arguments={
                    "case_id": session.state.snapshot().support_case.case_id,
                    "note": SUPPORT_CASE_NOTE,
                },
            )

            if note_verification.status != VerificationStatus.VERIFIED_SUCCESS:
                self._finish_task(
                    session,
                    failure_status=RunStatus.FAILED,
                )
                self._clear_pending_approval(session)
                return session

            close_verification = self._execute_follow_up_action(
                session,
                action_id=f"{session.run_id}-action-004",
                tool_name="close_case",
                arguments={
                    "case_id": session.state.snapshot().support_case.case_id,
                },
            )

            if close_verification.status != VerificationStatus.VERIFIED_SUCCESS:
                self._finish_task(
                    session,
                    failure_status=RunStatus.FAILED,
                )
                self._clear_pending_approval(session)
                return session

            self._finish_task(
                session,
                failure_status=RunStatus.FAILED,
            )
            self._clear_pending_approval(session)
            return session

    def _deny_pending_action(
        self,
        session: RunSession,
        proposal: ActionProposal,
        decision: PolicyDecision,
        approval_id: str,
    ) -> None:
        """Record denial and verify that the protected action did not execute."""
        try:
            session.executor.deny(
                approval_id,
                approver_id=API_REVIEWER_ID,
            )
        except ContractViolation as exc:
            raise ApprovalConflictError(
                "The approval request can no longer be denied."
            ) from exc

        session.recorder.record_approval_denied(
            proposal,
            decision,
            approval_id,
        )

        before_execution = session.state.snapshot()
        result = session.executor.execute_approved(approval_id)

        session.recorder.record_execution_result(
            proposal,
            decision,
            result,
        )

        verification = session.verifier.verify_action(
            proposal,
            result,
            before_execution,
        )
        session.recorder.record_action_verification(
            proposal,
            decision,
            result,
            verification,
        )

        self._finish_task(
            session,
            failure_status=RunStatus.COMPLETED,
        )
        self._clear_pending_approval(session)

    def _finish_expired_approval(
        self,
        session: RunSession,
        proposal: ActionProposal,
        decision: PolicyDecision,
        result: Any | None = None,
        before_execution: Any | None = None,
    ) -> None:
        """Record an expired approval and verify that its action did not execute."""
        approval_id = session.approval_id

        if approval_id is None:
            raise ApprovalConflictError(
                "The expired approval has no approval identifier."
            )

        session.recorder.record_approval_expired(
            proposal,
            decision,
            approval_id,
        )

        if before_execution is None:
            before_execution = session.state.snapshot()

        if result is None:
            result = session.executor.execute_approved(approval_id)

        session.recorder.record_execution_result(
            proposal,
            decision,
            result,
        )

        verification = session.verifier.verify_action(
            proposal,
            result,
            before_execution,
        )

        session.recorder.record_action_verification(
            proposal,
            decision,
            result,
            verification,
        )

        session.approval_evidence = None

        self._finish_task(
            session,
            failure_status=RunStatus.FAILED,
        )
        self._clear_pending_approval(session)

    def _execute_follow_up_action(
        self,
        session: RunSession,
        *,
        action_id: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> Any:
        """Execute a follow-up action through policy and the gated executor."""
        proposal = ActionProposal(
            action_id=action_id,
            task_id=session.task_id,
            tool_name=tool_name,
            arguments=arguments,
            requested_by="agenttrax-api",
            created_at=self._clock(),
        )

        session.recorder.record_proposal(proposal)

        before_snapshot = session.state.snapshot()
        decision = session.executor.policy_engine.evaluate(
            proposal,
            before_snapshot,
        )
        session.recorder.record_policy_decision(proposal, decision)

        if decision.decision == PolicyDecisionType.ALLOW:
            session.recorder.record_execution_started(proposal, decision)

        result = session.executor.execute(proposal, decision)
        session.recorder.record_execution_result(
            proposal,
            decision,
            result,
        )

        verification = session.verifier.verify_action(
            proposal,
            result,
            before_snapshot,
        )
        session.recorder.record_action_verification(
            proposal,
            decision,
            result,
            verification,
        )
        return verification

    def _finish_task(
        self,
        session: RunSession,
        *,
        failure_status: RunStatus,
    ) -> None:
        """Record independent task verification and derive the terminal status."""
        task_result = session.verifier.verify_task()
        session.recorder.record_task_verification(
            session.task_id,
            task_result,
        )
        session.task_verification_status = task_result.status

        if task_result.status == VerificationStatus.INCONCLUSIVE:
            session.status = RunStatus.INCONCLUSIVE
        elif task_result.status == VerificationStatus.VERIFIED_SUCCESS:
            session.status = RunStatus.COMPLETED
        else:
            session.status = failure_status

    @staticmethod
    def _clear_pending_approval(session: RunSession) -> None:
        """Remove the pending action from the active approval slot."""
        session.pending_proposal = None
        session.pending_decision = None
        session.approval_id = None

    def get_session(self, run_id: str) -> RunSession:
        """Return an existing session or raise a not-found error."""
        with self._lock:
            session = self._sessions.get(run_id)

        if session is None:
            raise RunSessionNotFoundError(
                "The requested run session was not found."
            )

        return session
