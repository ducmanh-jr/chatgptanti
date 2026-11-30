"""Gate 2 tests: Protocol validation, JSON parsing, and schema compliance."""

from __future__ import annotations

import json

import pytest

from aios.core.exceptions import (
    ProtocolValidationError,
    UnsupportedProtocolVersionError,
)
from aios.protocols.decision import DecisionType
from aios.protocols.report import ExecutionStatus
from aios.protocols.validator import (
    validate_decision,
    validate_execution_report,
    validate_task,
)


def test_valid_task_protocol() -> None:
    raw = json.dumps(
        {
            "protocol_version": "1.0",
            "task_id": "TASK-001",
            "run_id": "RUN-001",
            "objective": "Fix RAG chunker",
            "task_description": "Fix empty chunk bug and add tests.",
            "priority": "HIGH",
            "acceptance_criteria": ["All unit tests pass"],
        }
    )
    task = validate_task(raw)
    assert task.task_id == "TASK-001"
    assert task.priority.value == "HIGH"


def test_valid_execution_report_protocol() -> None:
    raw = json.dumps(
        {
            "protocol_version": "1.0",
            "report_id": "REP-001",
            "run_id": "RUN-001",
            "task_id": "TASK-001",
            "execution_status": "READY_FOR_REVIEW",
            "completed_items": ["Fixed bug"],
            "test_results": [
                {"name": "pytest", "passed": True, "summary": "5 passed"}
            ],
            "evidence_references": ["workspace/current/evidence/pytest.log"],
        }
    )
    report = validate_execution_report(raw)
    assert report.execution_status == ExecutionStatus.READY_FOR_REVIEW
    assert len(report.test_results) == 1


def test_ready_for_review_requires_evidence_or_tests() -> None:
    raw = json.dumps(
        {
            "protocol_version": "1.0",
            "report_id": "REP-002",
            "run_id": "RUN-001",
            "task_id": "TASK-001",
            "execution_status": "READY_FOR_REVIEW",
            "completed_items": ["Claimed done without proof"],
        }
    )
    with pytest.raises(ProtocolValidationError):
        validate_execution_report(raw)


def test_valid_decision_in_markdown_fence() -> None:
    raw = """Here is my evaluation:
```json
{
  "protocol_version": "1.0",
  "message_id": "MSG-001",
  "run_id": "RUN-001",
  "based_on_report_id": "REP-001",
  "decision": "CONTINUE",
  "summary": "Looks good, proceed to integration tests.",
  "next_prompt": "Run integration tests and attach logs."
}
```
"""
    decision = validate_decision(raw)
    assert decision.decision == DecisionType.CONTINUE
    assert decision.message_id == "MSG-001"


def test_invalid_json_rejected() -> None:
    with pytest.raises(ProtocolValidationError, match="Invalid JSON"):
        validate_decision("{not valid json")


def test_unsupported_protocol_version_rejected() -> None:
    raw = json.dumps(
        {
            "protocol_version": "9.9",
            "message_id": "MSG-002",
            "run_id": "RUN-001",
            "based_on_report_id": "REP-001",
            "decision": "CONTINUE",
            "summary": "Test",
            "next_prompt": "Continue",
        }
    )
    with pytest.raises(UnsupportedProtocolVersionError):
        validate_decision(raw)


def test_missing_required_fields_rejected() -> None:
    raw = json.dumps(
        {
            "protocol_version": "1.0",
            "message_id": "MSG-003",
            "run_id": "RUN-001",
        }
    )
    with pytest.raises(ProtocolValidationError):
        validate_decision(raw)
