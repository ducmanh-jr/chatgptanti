"""Round 003 regression tests: Evidence SHA-256 integrity during packet generation, large files, and secret redaction."""

from __future__ import annotations

from pathlib import Path

from aios.config import AIOSConfig
from aios.core.orchestrator import Orchestrator
from aios.protocols.report import ExecutionReportProtocol, ExecutionStatus


def _setup_run(tmp_path: Path) -> tuple[Orchestrator, str, str]:
    orch = Orchestrator(AIOSConfig.from_root(tmp_path))
    state = orch.init()
    state = orch.set_goal(
        title="Evidence Integrity Test",
        description="Verify SHA-256 on packet generation",
        criteria=["Evidence integrity preserved"],
    )
    return orch, state.run_id, state.current_task_id or "TASK-1"


def test_packet_flags_integrity_mismatch_and_omits_tampered_content(tmp_path: Path) -> None:
    orch, run_id, task_id = _setup_run(tmp_path)
    ev_file = orch.config.evidence_dir / "authentic.log"
    ev_file.write_text("AUTHENTIC_PASS_LINE\n", encoding="utf-8")
    ev = orch.evidence_manager.register_evidence(
        run_id=run_id,
        title="Authentic Log",
        file_path=ev_file,
        task_id=task_id,
    )

    # Tamper with the evidence file AFTER registration, BEFORE handoff
    ev_file.write_text("TAMPERED_FAKE_PASS\n", encoding="utf-8")

    rep = ExecutionReportProtocol(
        report_id="REP-R3-TAMPER",
        run_id=run_id,
        task_id=task_id,
        execution_status=ExecutionStatus.READY_FOR_REVIEW,
        completed_items=["Ran check"],
        evidence_references=[ev.file_path],
    )
    packet_path = Path(orch.handoff(rep))
    content = packet_path.read_text(encoding="utf-8")

    assert "INTEGRITY_MISMATCH" in content
    assert "TAMPERED_FAKE_PASS" not in content
    assert "Content omitted" in content


def test_packet_streams_large_text_evidence_and_adds_manifest(tmp_path: Path) -> None:
    orch, run_id, task_id = _setup_run(tmp_path)
    ev_file = orch.config.evidence_dir / "large_test.log"
    # Create a > 20 KB, 400-line log file
    lines = [f"LINE-{i:04d}: test execution output padding 0123456789abcdef" for i in range(400)]
    ev_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    ev = orch.evidence_manager.register_evidence(
        run_id=run_id,
        title="Large Log",
        file_path=ev_file,
        task_id=task_id,
    )

    rep = ExecutionReportProtocol(
        report_id="REP-R3-LARGE",
        run_id=run_id,
        task_id=task_id,
        execution_status=ExecutionStatus.READY_FOR_REVIEW,
        completed_items=["Ran large suite"],
        evidence_references=[ev.file_path],
    )
    packet_path = Path(orch.handoff(rep))
    content = packet_path.read_text(encoding="utf-8")

    assert "INTEGRITY_MISMATCH" not in content
    assert "LINE-0000:" in content
    assert "LINE-0399:" not in content
    assert "Attachment Manifest" in content
    assert "truncated inline" in content


def test_packet_verifies_hash_and_redacts_secrets_in_evidence(tmp_path: Path) -> None:
    orch, run_id, task_id = _setup_run(tmp_path)
    ev_file = orch.config.evidence_dir / "secret_bearing.log"
    ev_file.write_text(
        "ALL_TESTS_PASSED\nOPENAI_API_KEY=sk-proj-secret98765432109876543210\n",
        encoding="utf-8",
    )
    ev = orch.evidence_manager.register_evidence(
        run_id=run_id,
        title="Secret Bearing Log",
        file_path=ev_file,
        task_id=task_id,
    )

    rep = ExecutionReportProtocol(
        report_id="REP-R3-SECRET",
        run_id=run_id,
        task_id=task_id,
        execution_status=ExecutionStatus.READY_FOR_REVIEW,
        completed_items=["Ran check"],
        evidence_references=[ev.file_path],
    )
    packet_path = Path(orch.handoff(rep))
    content = packet_path.read_text(encoding="utf-8")

    assert "INTEGRITY_MISMATCH" not in content
    assert "ALL_TESTS_PASSED" in content
    assert "sk-proj-secret98765432109876543210" not in content
    assert "[REDACTED:" in content
