"""Gate 4 tests: State machine transitions and invariants."""

from __future__ import annotations

import pytest

from aios.core.exceptions import StateTransitionError
from aios.core.models import RunStatus
from aios.core.state_machine import RunStateMachine
from aios.protocols.decision import DecisionType


def test_valid_transitions() -> None:
    t1 = RunStateMachine.transition(
        run_id="RUN-1",
        from_status=RunStatus.INITIALIZED,
        to_status=RunStatus.EXECUTING,
        reason="Goal set",
        triggered_by="user",
    )
    assert t1.to_status == RunStatus.EXECUTING

    t2 = RunStateMachine.transition(
        run_id="RUN-1",
        from_status=RunStatus.EXECUTING,
        to_status=RunStatus.AWAITING_REVIEW,
        reason="Report submitted",
        triggered_by="executor",
    )
    assert t2.to_status == RunStatus.AWAITING_REVIEW


def test_invalid_transition_from_completed_raises() -> None:
    with pytest.raises(StateTransitionError):
        RunStateMachine.transition(
            run_id="RUN-1",
            from_status=RunStatus.COMPLETED,
            to_status=RunStatus.EXECUTING,
            reason="Should fail",
            triggered_by="user",
        )


def test_cannot_jump_from_initialized_to_completed() -> None:
    with pytest.raises(StateTransitionError):
        RunStateMachine.transition(
            run_id="RUN-1",
            from_status=RunStatus.INITIALIZED,
            to_status=RunStatus.COMPLETED,
            reason="Skip review",
            triggered_by="executor",
        )


def test_decision_status_mapping() -> None:
    assert RunStateMachine.status_for_decision(DecisionType.CONTINUE) == RunStatus.EXECUTING
    assert RunStateMachine.status_for_decision(DecisionType.REQUEST_EVIDENCE) == RunStatus.EVIDENCE_REQUESTED
    assert RunStateMachine.status_for_decision(DecisionType.REVISE_PLAN) == RunStatus.PLAN_REVISION_REQUIRED
    assert RunStateMachine.status_for_decision(DecisionType.COMPLETE) == RunStatus.COMPLETED
    assert RunStateMachine.status_for_decision(DecisionType.BLOCKED) == RunStatus.BLOCKED
    assert RunStateMachine.status_for_decision(DecisionType.HUMAN_APPROVAL) == RunStatus.HUMAN_APPROVAL_REQUIRED
