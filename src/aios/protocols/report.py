"""Execution Report Protocol (v1.0) - Structured report from Executor to Supervisor."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from aios.config import DEFAULT_PROTOCOL_VERSION, SUPPORTED_PROTOCOL_VERSIONS
from aios.core.models import utc_now


class ExecutionStatus(str, Enum):
    """Status reported by Executor. Note: Executor cannot self-declare COMPLETE."""

    IN_PROGRESS = "IN_PROGRESS"
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"


class TestResult(BaseModel):
    """Structured outcome of a test or verification check."""

    __test__ = False
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    passed: bool
    summary: str = ""
    command: Optional[str] = None
    output_ref: Optional[str] = None


class Rebuttal(BaseModel):
    """Structured technical objection/rebuttal from Executor to a Supervisor decision."""

    model_config = ConfigDict(extra="forbid")

    decision_id: str = Field(..., min_length=1)
    technical_argument: str = Field(..., min_length=1)
    evidence_references: list[str] = Field(default_factory=list)
    alternative_proposal: str = Field(..., min_length=1)


class ExecutionReportProtocol(BaseModel):
    """Structured execution report produced by Antigravity (Executor)."""

    model_config = ConfigDict(extra="forbid")

    protocol_version: str = Field(default=DEFAULT_PROTOCOL_VERSION)
    report_id: str = Field(..., min_length=1)
    run_id: str = Field(..., min_length=1)
    task_id: str = Field(..., min_length=1)
    execution_status: ExecutionStatus
    completed_items: list[str] = Field(default_factory=list)
    modified_files: list[str] = Field(default_factory=list)
    git_diff_reference: Optional[str] = None
    test_results: list[TestResult] = Field(default_factory=list)
    evidence_references: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    unresolved_issues: list[str] = Field(default_factory=list)
    technical_risks: list[str] = Field(default_factory=list)
    questions_for_supervisor: list[str] = Field(default_factory=list)
    rebuttals: list[Rebuttal] = Field(default_factory=list)
    suggested_next_steps: list[str] = Field(default_factory=list)
    resource_usage: Optional[dict[str, Any]] = None
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("protocol_version")
    @classmethod
    def validate_protocol_version(cls, value: str) -> str:
        """Ensure protocol_version is supported."""
        if value not in SUPPORTED_PROTOCOL_VERSIONS:
            raise ValueError(
                f"Unsupported protocol_version '{value}'. Supported: {sorted(SUPPORTED_PROTOCOL_VERSIONS)}"
            )
        return value

    @model_validator(mode="after")
    def validate_evidence_for_review(self) -> "ExecutionReportProtocol":
        """Require at least one evidence or test result when submitting READY_FOR_REVIEW."""
        if (
            self.execution_status == ExecutionStatus.READY_FOR_REVIEW
            and not self.evidence_references
            and not self.test_results
        ):
            raise ValueError(
                "READY_FOR_REVIEW requires at least one entry in 'evidence_references' or 'test_results'."
            )
        return self
