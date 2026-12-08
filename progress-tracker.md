# Progress Tracker

Update this file whenever the active feature, implementation status, or an architectural decision changes.

## Current Phase

- Phase 1: Core runtime implementation.

## Current Goal

- AT-10: HTTP API implementation and end-to-end integration validation completed.
- Verify the complete run, approval, status, and trace workflow through HTTP.
- Preserve the deterministic simulator and independent verification behavior.
- Full project test suite: 633 passed.
- AT-11: Showcase UI is the next planned feature.

## Project status

The initial project specification, repository baseline, and development environment are complete. AT-02 core contracts have been implemented and verified against the approved specification.

The project remains simulator-only. No real-world tool side effects are permitted in the MVP.

AT-03 deterministic scenario simulator has been implemented and passed final verification.

AT-08 trace recorder has been implemented and verified. It records correlated lifecycle events using deterministic sequencing and existing sensitive-value sanitization.

AT-09 end-to-end showcase has been implemented and passed final verification. The CLI demonstrates blocked execution, approval-gated execution, successful verified actions, separate task verification, and deterministic semantic replay. Trace validation checks exact lifecycle ordering, event uniqueness, task association, and verification scope.

The AT-10 FastAPI HTTP layer has been implemented and validated through end-to-end HTTP integration tests. The complete project test suite passes with 633 tests. Project-wide Ruff checks, dependency validation, Git whitespace checks, and the deterministic showcase regression all pass.

## Feature status

| Feature | Status | Evidence / notes |
|---|---|---|
| AT-00 Product specification | Approved | Simulator-first MVP, initial stack, CLI-first approach, order-management demo, and in-memory-first trace storage approved and recorded |
| AT-01 Repository and environment baseline | Completed | Python 3.12.10 and project-local `.venv` verified; development dependencies installed; smoke test passes; Ruff passes; fresh-clone installation and verification passed |
| AT-02 Core contracts | Completed | All five contracts and enums implemented; strict validation, immutable nested JSON, UTC timestamps, canonical proposal digest, trace sanitization, and lifecycle consistency implemented; H1-H10 covered by tests; 302 tests pass; Ruff and `git diff --check` pass |
| AT-03 Deterministic scenario simulator | Completed | One deterministic in-memory order-support scenario; immutable validated models; reset behavior; four allowlisted tools; business-rule validation; 59 scenario tests pass; full suite: 362 passed; Ruff and diff checks clean |
| AT-04 Policy engine | Completed | Pure allow/block/approval decision logic; 35 policy tests pass; full suite: 397 passed; Ruff and diff checks clean |
| AT-05 Gated tool executor | Completed | 30 AT-05 tests pass; full suite: 427 passed; project-wide Ruff lint passes; AT-05 formatting, compilation, and diff checks pass; repository-wide format check has documented pre-existing AT-02/AT-03 formatting differences and a Ruff crash; spec: `docs/AT-05-gated-tool-executor-spec.md` |
| AT-06 Approval workflow | Completed | Immutable approval evidence, thread-safe in-memory approval service, executor integration, expiry, evidence validation, replay protection; full suite: 496 passed; Ruff and diff checks clean |
| AT-07 Independent verifier | Completed | Action-level transition verification and task-level objective verification; no-change cannot count as task success; full suite: 514 passed; Ruff and diff checks clean; specification: `docs/AT-07-independent-verifier-spec.md` |
| AT-08 Trace recorder | Completed | In-memory recorder captures correlated proposal, policy, approval, execution, and verification events; deterministic sequencing, immutable event snapshots, and sensitive-value sanitization implemented; full suite at AT-08 completion: 551 passed; Ruff and diff checks passed |
| AT-09 End-to-end showcase scenario | Completed | `python -m agenttrax.showcase`; 12 acceptance tests; full suite: 563 passed; project-wide Ruff passed; `git diff --check` passed; showcase result PASS; exact lifecycle ordering, duplicate-event rejection, task association, and verification-scope checks covered |
| AT-10 API layer | Completed | FastAPI HTTP API; run creation, approval, status, and trace endpoints; 67 API tests pass; end-to-end HTTP workflow verified; full suite: 633 passed; Ruff, dependency, and Git whitespace checks pass |
| AT-11 Showcase UI | Not started | Focused dashboard for scenario control and trace inspection |
| AT-12 Model adapter | Deferred | Optional real model integration; deterministic mock agent remains a proposed architectural decision |
| AT-13 Evaluation suite | Not started | Fixed scenarios and measurable evaluation metrics |
| AT-14 Showcase hardening | Not started | Clean setup, documented limitations, demo script, and final regression checks |

## In Progress

- None. AT-10 is complete.

## Completed

- Repository baseline commit created and verified.
- Approved initial decisions D-001 and D-005 through D-009 recorded in `decisions-log.md`.

- AT-01: Repository and environment baseline completed and verified from a fresh Git clone.

- AT-02: Core contracts implemented and verified against `docs/AT-02-core-contracts-spec.md`.
  - All five contracts and their enums implemented.
  - Strict validation and immutable JSON structures enforced.
  - Timestamp conventions and trace-redaction requirements enforced.
  - `compute_proposal_digest`, `sanitize_details`, and `check_lifecycle_consistency` implemented.
  - Lifecycle rules H1-H10 covered by tests.
  - AT-02 resolved decisions AT02-Q1 through AT02-Q4 implemented.
  - Full test suite: 302 passed.
  - Ruff: all checks passed.
  - `git diff --check`: clean.

- AT-03: Deterministic scenario simulator completed and verified.
  - Deterministic order-support scenario implemented.
  - Strict immutable models and objective consistency validation implemented.
  - Deterministic reset and isolated in-memory state implemented.
  - Four explicitly allowlisted operations implemented.
  - Registry and operation errors remain distinct.
  - Regression tests cover inconsistent scenario objectives.
  - Scenario tests: 59 passed.
  - Full test suite: 362 passed.
  - Ruff: all checks passed.
  - `git diff --check`: clean.
  - Specification recorded in `docs/AT-03-simulator-spec.md`.

- AT-04: Policy engine completed and verified.
  - Pure deterministic policy evaluation returning ALLOW, BLOCK, REQUIRE_APPROVAL.
  - Business-rule boundaries enforced for all four tools.
  - Every valid refund requires approval.
  - Decisions are deterministic and bound to proposal digests.
  - Policy evaluation causes no side effects.
  - Policy tests: 35 passed.
  - Full test suite: 397 passed.
  - Ruff: all checks passed.
  - Specification recorded in `docs/AT-04-policy-engine-spec.md`.

- AT-05: Gated Tool Executor completed and verified.
  - Independently reevaluates policy against fresh simulator state.
  - Compares all six policy-decision fields before execution.
  - Invokes tools only through the existing simulator registry after a matching ALLOW decision.
  - BLOCK returns NOT_EXECUTED / POLICY_BLOCKED.
  - REQUIRE_APPROVAL returns NOT_EXECUTED / APPROVAL_PENDING.
  - Integrity failures fail closed; action ID and digest linkage mismatches raise ContractViolation before registry invocation.
  - Tool, serialization, and internal failures remain distinct.
  - AT-05 execution tests: 30 passed.
  - Full project test suite: 427 passed.
  - Project-wide Ruff lint: passed.
  - AT-05 formatting, compilation, and git diff checks: passed.
  - Repository-wide formatting limitation documented in the AT-05 spec.
  - Specification: `docs/AT-05-gated-tool-executor-spec.md`.
  - Implementation: `agenttrax/execution/executor.py`.
  - Tests: `tests/execution/test_executor.py`.

- AT-06: Approval workflow completed and verified.
  - Immutable approval evidence contract implemented.
  - Thread-safe in-memory approval lifecycle service implemented.
  - Approval and denial transitions, expiry, and replay protection enforced.
  - Gated executor integrated with approval requests and approved execution.
  - Fresh policy evaluation and exact-action binding enforced before execution.
  - Lifecycle consistency validates approval evidence.
  - AT-06 approval contract and service tests implemented.
  - Full project test suite: 496 passed.
  - Project-wide Ruff: all checks passed.
  - Public execution package exports verified.
  - `git diff --check`: clean.
  - Specification: `docs/AT-06-approval-workflow-spec.md`.

- AT-07: Independent verifier completed and verified.
  - Independent action-level verification checks expected transitions against observed before/after simulator snapshots.
  - Executor-reported results are reconciled with observed state.
  - Successful, failed, and non-executed action outcomes are distinguished.
  - Missing, conflicting, and unverifiable evidence fail closed.
  - Task-level verification checks refund amount, remaining balance, required case note, and case closure against the scenario objective.
  - `NO_CHANGE_CONFIRMED` is permitted for action-level verification but cannot establish task-level success.
  - Verification tests cover successful transitions, failures, inconclusive outcomes, and task-level objective checks.
  - Full project test suite: 514 passed.
  - Project-wide Ruff: all checks passed.
  - `git diff --check`: clean.
  - Specification: `docs/AT-07-independent-verifier-spec.md`.

- AT-08: Trace recorder implemented and verified.
  - Added the in-memory `TraceRecorder`.
  - Captures proposal-created and policy-decision events.
  - Captures approval-requested, approval-granted, approval-denied, and approval-expired events.
  - Captures execution-started, execution-succeeded, execution-failed, and execution-skipped events.
  - Captures action-level and task-level verification events.
  - Preserves task and action correlation.
  - Provides deterministic event sequencing with an injected clock and ID factory.
  - Returns immutable event snapshots.
  - Reuses existing trace sanitization to protect sensitive values.
  - Recorder tests and full-suite validation passed.
  - Full project test suite at AT-08 completion: 551 passed.
  - Project-wide Ruff: all checks passed.
  - Specification: `docs/AT-08-trace-recorder-spec.md`.
  - Implementation: `agenttrax/tracing/recorder.py`.
  - Tests: `tests/tracing/test_recorder.py`.

- AT-09: End-to-end showcase scenario implemented and verified.
  - Added `agenttrax/showcase.py` and the `python -m agenttrax.showcase` CLI.
  - Demonstrates a policy-blocked refund with no execution.
  - Demonstrates an approval-required refund with explicit approval before execution.
  - Executes and independently verifies the support note and case closure.
  - Records action-level and task-level verification separately.
  - Uses fresh simulator state and deterministic semantic replay checks.
  - Validates the exact expected lifecycle event sequence for all four actions.
  - Rejects missing and duplicate lifecycle events.
  - Validates task association and action-versus-task verification scope.
  - Confirms task-verification status matches the independently verified task result.
  - Added 12 acceptance tests in `tests/test_showcase.py`.
  - Full project test suite: 563 passed.
  - Project-wide Ruff: all checks passed.
  - `git diff --check`: passed.
  - CLI execution: SHOWCASE RESULT: PASS.
  - Final showcase state: refund 25.00 USD, remaining 104.99 USD, case CLOSED.
  - Trace events recorded: 22.
  - Specification: `docs/AT-09-showcase-spec.md`.

- AT-10: HTTP API layer implemented and verified.
  - Added the FastAPI application, API routes, request/response schemas, error handling, and run session management.
  - Implemented run creation, approval decisions, run status retrieval, and trace retrieval endpoints.
  - Preserved simulator-only execution and the existing policy, approval, execution, and independent verification boundaries.
  - Added HTTP integration tests covering application behavior, schemas, errors, sessions, read routes, and approval routes.
  - Added an end-to-end HTTP test covering run creation, blocked execution, pending approval, approval, completed status, full trace retrieval, and final simulator state.
  - API tests: 67 passed.
  - Full project test suite: 633 passed.
  - Project-wide Ruff: all checks passed.
  - Dependency validation: no broken requirements.
  - `git diff --check`: clean.
  - CLI regression: `SHOWCASE RESULT: PASS`; 22 trace events recorded.
  - Specification: `docs/AT-10-api-layer-spec.md`.
  - Implementation: `agenttrax/api/`.
  - Tests: `tests/api/`.

## Deferred requirements

- AT-02 / AT-07: Resolved in AT-07. `TaskVerificationResult` only permits `OUTCOME_MATCHES_EXPECTED` for verified task success; action-level `NO_CHANGE_CONFIRMED` cannot count as goal completion.

- AT-12: Real model integration remains optional and deferred.

## Next Up

AT-10 is complete. The next planned feature is:

- AT-11: Showcase UI — focused dashboard for scenario control and trace inspection.

Keep the official feature sequence and dependencies unchanged. Select and approve the AT-11 scope before implementation. Follow the feature registry for dependencies and acceptance criteria. Do not skip feature boundaries.

## Open Questions

- Should the showcase UI be included in the first showcase, or deferred until the core workflow is proven?
- Should the mock-agent approach be formally accepted as an architectural decision? D-002 remains proposed.
- Should the modular monolith and separation of policy, execution, and verification be formally accepted? D-003 and D-004 remain proposed.

## Session Notes

- Keep the MVP simulator-only. No real-world tool side effects.
- Do not infer that planned features exist.
- Keep documentation aligned with verified repository state.
- Implement one approved feature at a time.
- Preserve existing Git history and verify changes before committing.
- Do not mark proposed architectural decisions as accepted without explicit approval.
