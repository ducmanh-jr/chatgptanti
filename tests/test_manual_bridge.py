"""Gates 1, 3, and 6 tests: Workspace, Manual Bridge, and Full End-to-End loop."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from aios.cli import app
from aios.config import AIOSConfig
from aios.core.models import RunStatus
from aios.core.orchestrator import Orchestrator
from aios.protocols.decision import DecisionType
from aios.protocols.report import ExecutionReportProtocol, ExecutionStatus, TestResult


def test_end_to_end_manual_bridge_loop(tmp_path: Path) -> None:
    """Gate 6 E2E:
    1. Init workspace & set goal with acceptance criteria.
    2. Executor creates initial report -> AIOS exports packet.
    3. GPT sends REQUEST_EVIDENCE -> AIOS transitions to EVIDENCE_REQUESTED.
    4. Executor attaches evidence -> creates report 2 -> AIOS exports packet.
    5. GPT sends CONTINUE -> AIOS transitions to EXECUTING & creates next task.
    6. Executor completes work, verifies criteria -> creates report 3 -> AIOS exports packet.
    7. GPT sends COMPLETE -> AIOS verifies criteria & evidence and marks COMPLETED.
    8. Verify full consistency & traceability.
    """
    config = AIOSConfig.from_root(tmp_path)
    orch = Orchestrator(config)

    # 1. Init & Set Goal
    state = orch.init()
    assert state.status == RunStatus.INITIALIZED
    assert config.db_path.exists()
    assert config.state_file.exists()

    state = orch.set_goal(
        title="Complete Multi-Agent RAG",
        description="Fix retrieval and pass all tests.",
        criteria=["Retrieval unit tests pass"],
    )
    assert state.status == RunStatus.EXECUTING
    assert state.current_task_id is not None

    # 2. Report 1 -> Handoff
    rep1 = ExecutionReportProtocol(
        report_id="REP-E2E-001",
        run_id=state.run_id,
        task_id=state.current_task_id,
        execution_status=ExecutionStatus.READY_FOR_REVIEW,
        completed_items=["Updated retriever scoring"],
        test_results=[TestResult(name="pytest", passed=True, summary="4 passed")],
    )
    packet1 = Path(orch.handoff(rep1))
    assert packet1.exists()
    assert "REP-E2E-001" in packet1.read_text(encoding="utf-8")

    # 3. GPT -> REQUEST_EVIDENCE
    dec1_file = config.inbox_dir / "gpt_decision.json"
    dec1_file.write_text(
        json.dumps(
            {
                "protocol_version": "1.0",
                "message_id": "MSG-E2E-001",
                "run_id": state.run_id,
                "based_on_report_id": "REP-E2E-001",
                "decision": "REQUEST_EVIDENCE",
                "summary": "Need raw pytest log artifact.",
                "evidence_requests": ["Attach pytest_output.log"],
                "next_prompt": "Save pytest output to workspace/current/evidence/pytest_output.log and re-submit.",
            }
        ),
        encoding="utf-8",
    )
    res1 = orch.ingest_decision_file(dec1_file)
    assert res1.decision.decision == DecisionType.REQUEST_EVIDENCE
    assert res1.state.status == RunStatus.EVIDENCE_REQUESTED

    # 4. Executor adds evidence & submits Report 2
    ev_file = config.evidence_dir / "pytest_output.log"
    ev_file.write_text("4 passed in 0.21s\n", encoding="utf-8")
    ev_rec = orch.evidence_manager.register_evidence(
        run_id=state.run_id,
        title="Pytest Output Log",
        file_path=ev_file,
        task_id=res1.state.current_task_id,
        report_id="REP-E2E-002",
    )
    rep2 = ExecutionReportProtocol(
        report_id="REP-E2E-002",
        run_id=state.run_id,
        task_id=res1.state.current_task_id or "TASK-2",
        execution_status=ExecutionStatus.READY_FOR_REVIEW,
        completed_items=["Attached pytest_output.log"],
        evidence_references=[ev_rec.file_path],
    )
    orch.handoff(rep2)

    # 5. GPT -> CONTINUE
    dec2_file = config.inbox_dir / "gpt_decision.json"
    dec2_file.write_text(
        json.dumps(
            {
                "protocol_version": "1.0",
                "message_id": "MSG-E2E-002",
                "run_id": state.run_id,
                "based_on_report_id": "REP-E2E-002",
                "decision": "CONTINUE",
                "summary": "Evidence verified. Perform final regression check.",
                "verified_findings": ["Pytest log hash verified"],
                "next_prompt": "Run final regression suite and submit for completion.",
            }
        ),
        encoding="utf-8",
    )
    res2 = orch.ingest_decision_file(dec2_file)
    assert res2.state.status == RunStatus.EXECUTING

    # 6. Mark AC-01 verified with evidence and submit Report 3
    orch.workspace.mark_criterion_verified("AC-01", evidence_id=ev_rec.evidence_id)
    rep3 = ExecutionReportProtocol(
        report_id="REP-E2E-003",
        run_id=state.run_id,
        task_id=res2.state.current_task_id or "TASK-3",
        execution_status=ExecutionStatus.READY_FOR_REVIEW,
        completed_items=["Final regression suite passed"],
        test_results=[TestResult(name="regression", passed=True, summary="10 passed")],
        evidence_references=[ev_rec.file_path],
    )
    orch.handoff(rep3)

    # 7. GPT -> COMPLETE
    dec3_file = config.inbox_dir / "gpt_decision.json"
    dec3_file.write_text(
        json.dumps(
            {
                "protocol_version": "1.0",
                "message_id": "MSG-E2E-003",
                "run_id": state.run_id,
                "based_on_report_id": "REP-E2E-003",
                "decision": "COMPLETE",
                "summary": "All acceptance criteria verified with evidence.",
                "verified_findings": ["AC-01 verified"],
                "next_prompt": "",
            }
        ),
        encoding="utf-8",
    )
    res3 = orch.ingest_decision_file(dec3_file)
    assert res3.state.status == RunStatus.COMPLETED

    # 8. Verify consistency & history
    verification = orch.verify_consistency()
    assert verification.ok is True
    assert verification.reports_count == 3
    assert verification.decisions_count == 3
    assert verification.evidence_count == 1


def test_cli_smoke_workflow(tmp_path: Path) -> None:
    """Verify required CLI commands run cleanly on Windows."""
    runner = CliRunner()
    root_arg = str(tmp_path)

    r_init = runner.invoke(app, ["init", "--root", root_arg])
    assert r_init.exit_code == 0, r_init.output

    r_goal = runner.invoke(
        app,
        [
            "goal",
            "set",
            "--title",
            "CLI Smoke",
            "--description",
            "Test CLI commands",
            "--criterion",
            "CLI works",
            "--root",
            root_arg,
        ],
    )
    assert r_goal.exit_code == 0, r_goal.output

    r_status = runner.invoke(app, ["status", "--root", root_arg])
    assert r_status.exit_code == 0, r_status.output
    assert "EXECUTING" in r_status.output

    r_next = runner.invoke(app, ["next", "--root", root_arg])
    assert r_next.exit_code == 0, r_next.output
    assert "Test CLI commands" in r_next.output

    r_verify = runner.invoke(app, ["verify", "--root", root_arg])
    assert r_verify.exit_code == 0, r_verify.output
