"""Gate 4 tests: Duplicate message_id idempotency protection."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aios.config import AIOSConfig
from aios.core.exceptions import DuplicateMessageError
from aios.core.orchestrator import Orchestrator
from aios.protocols.report import ExecutionReportProtocol, ExecutionStatus, TestResult


def test_duplicate_message_id_rejected(tmp_path: Path) -> None:
    orch = Orchestrator(AIOSConfig.from_root(tmp_path))
    state = orch.init()
    orch.set_goal(title="Idempotency Test", description="Test duplicate message rejection")
    report = ExecutionReportProtocol(
        report_id="REP-001",
        run_id=state.run_id,
        task_id=state.current_task_id or "TASK-001",
        execution_status=ExecutionStatus.READY_FOR_REVIEW,
        completed_items=["Step 1"],
        test_results=[TestResult(name="pytest", passed=True, summary="1 passed")],
    )
    orch.handoff(report)

    decision_payload = json.dumps(
        {
            "protocol_version": "1.0",
            "message_id": "UUID-1234-DUPLICATE",
            "run_id": state.run_id,
            "based_on_report_id": "REP-001",
            "decision": "CONTINUE",
            "summary": "Proceed",
            "next_prompt": "Do step 2",
        }
    )

    first = orch.decision_ingestor.ingest_raw(decision_payload)
    assert first.decision.message_id == "UUID-1234-DUPLICATE"

    with pytest.raises(DuplicateMessageError, match="already been processed"):
        orch.decision_ingestor.ingest_raw(decision_payload)
