"""Round 002 regression tests for decision integrity, atomicity, completion gate, and packet content."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aios.config import AIOSConfig
from aios.core.exceptions import (
    CompletionCriteriaNotMetError,
    DecisionRejectedError,
    ProtocolValidationError,
    StateTransitionError,
)
from aios.core.models import RunStatus, WorkspaceState
from aios.core.orchestrator import Orchestrator
from aios.protocols.report import ExecutionReportProtocol, ExecutionStatus, Rebuttal, TestResult


def _init_with_criterion(tmp_path: Path, with_criterion: bool = True) -> tuple[Orchestrator, str, str]:
    orch = Orchestrator(AIOSConfig.from_root(tmp_path))
    state = orch.init()
    criteria = ["Unit tests pass"] if with_criterion else None
    state = orch.set_goal(title="Regression Goal", description="Test invariants", criteria=criteria)
    return orch, state.run_id, state.current_task_id or "TASK-1"


def test_two_different_message_ids_for_same_report_rejected(tmp_path: Path) -> None:
    orch, run_id, task_id = _init_with_criterion(tmp_path)
    rep = ExecutionReportProtocol(
        report_id="REP-1",
        run_id=run_id,
        task_id=task_id,
        execution_status=ExecutionStatus.READY_FOR_REVIEW,
        completed_items=["Done 1"],
        test_results=[TestResult(name="pytest", passed=True, summary="ok")],
    )
    orch.handoff(rep)

    dec1 = json.dumps({
        "protocol_version": "1.0",
        "message_id": "MSG-FIRST",
        "run_id": run_id,
        "based_on_report_id": "REP-1",
        "decision": "CONTINUE",
        "summary": "First decision",
        "next_prompt": "Proceed",
    })
    orch.decision_ingestor.ingest_raw(dec1)

    dec2 = json.dumps({
        "protocol_version": "1.0",
        "message_id": "MSG-SECOND-DIFFERENT",
        "run_id": run_id,
        "based_on_report_id": "REP-1",
        "decision": "REVISE_PLAN",
        "summary": "Conflicting second decision on same report",
        "next_prompt": "Stop and revise",
    })
    with pytest.raises(DecisionRejectedError):
        orch.decision_ingestor.ingest_raw(dec2)


def test_fault_injection_mid_decision_rolls_back_atomically(tmp_path: Path) -> None:
    orch, run_id, task_id = _init_with_criterion(tmp_path)
    rep = ExecutionReportProtocol(
        report_id="REP-FAULT-1",
        run_id=run_id,
        task_id=task_id,
        execution_status=ExecutionStatus.READY_FOR_REVIEW,
        completed_items=["Step 1"],
        test_results=[TestResult(name="pytest", passed=True, summary="ok")],
    )
    orch.handoff(rep)
    before_state_json = orch.config.state_file.read_text(encoding="utf-8")

    def boom(stage: str) -> None:
        if stage == "after_transition_insert":
            raise RuntimeError("Simulated crash mid-transaction")

    dec = json.dumps({
        "protocol_version": "1.0",
        "message_id": "MSG-CRASH-1",
        "run_id": run_id,
        "based_on_report_id": "REP-FAULT-1",
        "decision": "CONTINUE",
        "summary": "Should roll back",
        "next_prompt": "Continue",
    })
    with pytest.raises(RuntimeError, match="Simulated crash"):
        orch.decision_ingestor.ingest_raw(dec, fault_hook=boom)

    # DB must be completely rolled back and state.json untouched
    assert orch.repo.is_message_processed("MSG-CRASH-1") is False
    assert orch.repo.has_decision_for_report("REP-FAULT-1") is False
    assert orch.get_status().status == RunStatus.AWAITING_REVIEW
    assert orch.config.state_file.read_text(encoding="utf-8") == before_state_json


def test_request_evidence_with_empty_next_prompt_generates_valid_task(tmp_path: Path) -> None:
    orch, run_id, task_id = _init_with_criterion(tmp_path)
    rep = ExecutionReportProtocol(
        report_id="REP-REQ-1",
        run_id=run_id,
        task_id=task_id,
        execution_status=ExecutionStatus.READY_FOR_REVIEW,
        completed_items=["Done"],
        test_results=[TestResult(name="pytest", passed=True, summary="ok")],
    )
    orch.handoff(rep)

    dec = json.dumps({
        "protocol_version": "1.0",
        "message_id": "MSG-REQ-1",
        "run_id": run_id,
        "based_on_report_id": "REP-REQ-1",
        "decision": "REQUEST_EVIDENCE",
        "summary": "Need pytest log",
        "evidence_requests": ["Attach pytest.log"],
        "next_prompt": "",
    })
    res = orch.decision_ingestor.ingest_raw(dec)
    assert res.state.status == RunStatus.EVIDENCE_REQUESTED
    assert "Attach pytest.log" in (res.state.next_prompt or "")
    created_task = orch.repo.get_task(res.state.current_task_id or "")
    assert created_task is not None
    assert "Attach pytest.log" in created_task.task_description


def test_duplicate_report_id_with_altered_content_rejected(tmp_path: Path) -> None:
    orch, run_id, task_id = _init_with_criterion(tmp_path)
    rep1 = ExecutionReportProtocol(
        report_id="REP-DUP-1",
        run_id=run_id,
        task_id=task_id,
        execution_status=ExecutionStatus.READY_FOR_REVIEW,
        completed_items=["Original item"],
        test_results=[TestResult(name="pytest", passed=True, summary="ok")],
    )
    orch.handoff(rep1)

    rep_altered = ExecutionReportProtocol(
        report_id="REP-DUP-1",
        run_id=run_id,
        task_id=task_id,
        execution_status=ExecutionStatus.READY_FOR_REVIEW,
        completed_items=["Tampered item"],
        test_results=[TestResult(name="pytest", passed=True, summary="ok")],
    )
    with pytest.raises(ProtocolValidationError, match="altered content"):
        orch.handoff(rep_altered)


def test_complete_rejected_with_zero_criteria(tmp_path: Path) -> None:
    orch, run_id, task_id = _init_with_criterion(tmp_path, with_criterion=False)
    rep = ExecutionReportProtocol(
        report_id="REP-ZERO-1",
        run_id=run_id,
        task_id=task_id,
        execution_status=ExecutionStatus.READY_FOR_REVIEW,
        completed_items=["Done"],
        test_results=[TestResult(name="pytest", passed=True, summary="ok")],
    )
    orch.handoff(rep)

    dec = json.dumps({
        "protocol_version": "1.0",
        "message_id": "MSG-ZERO-1",
        "run_id": run_id,
        "based_on_report_id": "REP-ZERO-1",
        "decision": "COMPLETE",
        "summary": "No criteria",
        "next_prompt": "",
    })
    with pytest.raises(CompletionCriteriaNotMetError, match="no acceptance criteria"):
        orch.decision_ingestor.ingest_raw(dec)


def test_complete_rejected_when_evidence_modified_after_registration(tmp_path: Path) -> None:
    orch, run_id, task_id = _init_with_criterion(tmp_path, with_criterion=True)
    ev_file = orch.config.evidence_dir / "proof.log"
    ev_file.write_text("PASS 10/10\n", encoding="utf-8")
    ev = orch.evidence_manager.register_evidence(
        run_id=run_id,
        title="Proof Log",
        file_path=ev_file,
        task_id=task_id,
    )
    orch.workspace.mark_criterion_verified("AC-01", evidence_id=ev.evidence_id)

    # Tamper with evidence file after registration
    ev_file.write_text("TAMPERED\n", encoding="utf-8")

    rep = ExecutionReportProtocol(
        report_id="REP-TAMPER-1",
        run_id=run_id,
        task_id=task_id,
        execution_status=ExecutionStatus.READY_FOR_REVIEW,
        completed_items=["Done"],
        evidence_references=[ev.file_path],
    )
    orch.handoff(rep)

    dec = json.dumps({
        "protocol_version": "1.0",
        "message_id": "MSG-TAMPER-1",
        "run_id": run_id,
        "based_on_report_id": "REP-TAMPER-1",
        "decision": "COMPLETE",
        "summary": "Try complete with tampered evidence",
        "next_prompt": "",
    })
    with pytest.raises(CompletionCriteriaNotMetError, match="SHA-256 mismatch"):
        orch.decision_ingestor.ingest_raw(dec)


def test_failed_report_does_not_transition_to_awaiting_review(tmp_path: Path) -> None:
    orch, run_id, task_id = _init_with_criterion(tmp_path)
    rep = ExecutionReportProtocol(
        report_id="REP-FAIL-1",
        run_id=run_id,
        task_id=task_id,
        execution_status=ExecutionStatus.FAILED,
        completed_items=[],
        unresolved_issues=["Build crashed"],
    )
    with pytest.raises(StateTransitionError, match="Only READY_FOR_REVIEW"):
        orch.handoff(rep)
    assert orch.get_status().status == RunStatus.FAILED


def test_packet_embeds_actual_evidence_content_state_and_rebuttal(tmp_path: Path) -> None:
    orch, run_id, task_id = _init_with_criterion(tmp_path)
    ev_file = orch.config.evidence_dir / "test_output.log"
    ev_file.write_text("21 passed in 1.40s\nSECRET=sk-proj-12345678901234567890\n", encoding="utf-8")
    ev = orch.evidence_manager.register_evidence(
        run_id=run_id,
        title="Pytest Log",
        file_path=ev_file,
        task_id=task_id,
    )
    rep = ExecutionReportProtocol(
        report_id="REP-PKT-1",
        run_id=run_id,
        task_id=task_id,
        execution_status=ExecutionStatus.READY_FOR_REVIEW,
        completed_items=["Ran suite"],
        evidence_references=[ev.file_path],
        rebuttals=[
            Rebuttal(
                decision_id="MSG-PREV",
                technical_argument="SQLite WAL is unnecessary for single-writer CLI",
                evidence_references=[ev.file_path],
                alternative_proposal="Keep standard rollback journal",
            )
        ],
    )
    packet_path = Path(orch.handoff(rep))
    content = packet_path.read_text(encoding="utf-8")
    assert "state.status**: `AWAITING_REVIEW`" in content
    assert "21 passed in 1.40s" in content
    assert "sk-proj-12345678901234567890" not in content
    assert "Executor Technical Rebuttals" in content
    assert "SQLite WAL is unnecessary" in content
