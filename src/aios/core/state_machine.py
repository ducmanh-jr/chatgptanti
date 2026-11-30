"""Deterministic state machine for AIOS orchestration runs."""

from __future__ import annotations

from aios.core.exceptions import StateTransitionError
from aios.core.models import RunStatus, StateTransition
from aios.protocols.decision import DecisionType

ALLOWED_TRANSITIONS: dict[RunStatus, frozenset[RunStatus]] = {
    RunStatus.INITIALIZED: frozenset({
        RunStatus.EXECUTING,
        RunStatus.AWAITING_REVIEW,
        RunStatus.BLOCKED,
        RunStatus.FAILED,
    }),
    RunStatus.EXECUTING: frozenset({
        RunStatus.AWAITING_REVIEW,
        RunStatus.BLOCKED,
        RunStatus.HUMAN_APPROVAL_REQUIRED,
        RunStatus.FAILED,
    }),
    RunStatus.AWAITING_REVIEW: frozenset({
        RunStatus.EXECUTING,
        RunStatus.EVIDENCE_REQUESTED,
        RunStatus.PLAN_REVISION_REQUIRED,
        RunStatus.COMPLETED,
        RunStatus.BLOCKED,
        RunStatus.HUMAN_APPROVAL_REQUIRED,
        RunStatus.FAILED,
    }),
    RunStatus.EVIDENCE_REQUESTED: frozenset({
        RunStatus.EXECUTING,
        RunStatus.AWAITING_REVIEW,
        RunStatus.BLOCKED,
        RunStatus.FAILED,
    }),
    RunStatus.PLAN_REVISION_REQUIRED: frozenset({
        RunStatus.EXECUTING,
        RunStatus.AWAITING_REVIEW,
        RunStatus.BLOCKED,
        RunStatus.FAILED,
    }),
    RunStatus.BLOCKED: frozenset({
        RunStatus.EXECUTING,
        RunStatus.AWAITING_REVIEW,
        RunStatus.FAILED,
    }),
    RunStatus.HUMAN_APPROVAL_REQUIRED: frozenset({
        RunStatus.EXECUTING,
        RunStatus.AWAITING_REVIEW,
        RunStatus.BLOCKED,
        RunStatus.FAILED,
    }),
    RunStatus.COMPLETED: frozenset(),
    RunStatus.FAILED: frozenset({RunStatus.EXECUTING}),
}

DECISION_TO_STATUS: dict[DecisionType, RunStatus] = {
    DecisionType.CONTINUE: RunStatus.EXECUTING,
    DecisionType.REQUEST_EVIDENCE: RunStatus.EVIDENCE_REQUESTED,
    DecisionType.REVISE_PLAN: RunStatus.PLAN_REVISION_REQUIRED,
    DecisionType.COMPLETE: RunStatus.COMPLETED,
    DecisionType.BLOCKED: RunStatus.BLOCKED,
    DecisionType.HUMAN_APPROVAL: RunStatus.HUMAN_APPROVAL_REQUIRED,
}


class RunStateMachine:
    """Validates and records state transitions for an AIOS run."""

    @staticmethod
    def can_transition(from_status: RunStatus, to_status: RunStatus) -> bool:
        """Return True if transitioning from `from_status` to `to_status` is allowed."""
        return to_status in ALLOWED_TRANSITIONS.get(from_status, frozenset())

    @staticmethod
    def transition(
        run_id: str,
        from_status: RunStatus,
        to_status: RunStatus,
        reason: str,
        triggered_by: str,
    ) -> StateTransition:
        """Validate a state transition and return a StateTransition audit record."""
        if not RunStateMachine.can_transition(from_status, to_status):
            raise StateTransitionError(
                f"Invalid state transition for run '{run_id}': {from_status.value} -> {to_status.value}."
            )
        return StateTransition(
            run_id=run_id,
            from_status=from_status,
            to_status=to_status,
            reason=reason,
            triggered_by=triggered_by,
        )

    @staticmethod
    def status_for_decision(decision: DecisionType) -> RunStatus:
        """Map a Supervisor DecisionType to the corresponding RunStatus."""
        return DECISION_TO_STATUS[decision]
