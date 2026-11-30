"""Gate 4 tests: Decision run_id, report_id, and COMPLETE criteria enforcement."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aios.config import AIOSConfig
from aios.core.exceptions import (
    CompletionCriteriaNotMetError,
    DecisionRejectedError,
)
from aios.core.orchestrator import Orchestrator
from aios.protocols.report import ExecutionReportProtocol, ExecutionStatus, TestResult


def _setup_run_with_report(tmp_path: Path) -> tuple[Orchestrator, str, str]:
    orch = Orchestrator(AIOSConfig.from_root(tmp_path))
    state = orch.init()
    orch.set_goal(
        title="Test Goal",
        description="Complete test task",
        criteria=["All unit tests pass"],
    )
    report = ExecutionReportProtocol(
        report_id="REP-001",
        run_id=state.run_id,
        task_id=state.current_task_id or "TASK-001",
        execution_status=ExecutionStatus.READY_FOR_REVIEW,
        completed_items=["Implemented feature"],
        test_results=[TestResult(name="pytest", passed=True, summary="3 passed")],
    )
    orch.handoff(report)
    return orch, state.run_id, report.report_id


def test_reject_decision_from_different_run(tmp_path: Path) -> None:
    orch, _, report_id = _setup_run_with_report(tmp_path)
    payload = json.dumps(
        {
            "protocol_version": "1.0",
            "message_id": "MSG-WRONG-RUN",
            "run_id": "RUN-OTHER-999",
            "based_on_report_id": report_id,
            "decision": "CONTINUE",
            "summary": "Wrong run",
            "next_prompt": "Continue",
        }
    )
    with pytest.raises(DecisionRejectedError, match="does not match active run_id"):
        orch.decision_ingestor.ingest_raw(payload)


def test_reject_decision_for_old_or_unknown_report(tmp_path: Path) -> None:
    orch, run_id, _ = _setup_run_with_report(tmp_path)
    payload = json.dumps(
        {
            "protocol_version": "1.0",
            "message_id": "MSG-OLD-REP",
            "run_id": run_id,
            "based_on_report_id": "REP-000-OLD",
            "decision": "CONTINUE",
            "summary": "Stale report",
            "next_prompt": "Continue",
        }
    )
    with pytest.raises(DecisionRejectedError, match="does not match the latest active report"):
        orch.decision_ingestor.ingest_raw(payload)


def test_reject_complete_when_acceptance_criteria_unverified(tmp_path: Path) -> None:
    orch, run_id, report_id = _setup_run_with_report(tmp_path)
    payload = json.dumps(
        {
            "protocol_version": "1.0",
            "message_id": "MSG-PREMATURE-COMPLETE",
            "run_id": run_id,
            "based_on_report_id": report_id,
            "decision": "COMPLETE",
            "summary": "Declaring complete prematurely",
            "next_prompt": "",
        }
    )
    with pytest.raises(CompletionCriteriaNotMetError, match="unverified acceptance criteria"):
        orch.decision_ingestor.ingest_raw(payload)
