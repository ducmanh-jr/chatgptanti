"""Core domain models for AIOS state, acceptance criteria, and evidence."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class RunStatus(str, Enum):
    """Lifecycle states for an AIOS orchestration run."""

    INITIALIZED = "INITIALIZED"
    EXECUTING = "EXECUTING"
    AWAITING_REVIEW = "AWAITING_REVIEW"
    EVIDENCE_REQUESTED = "EVIDENCE_REQUESTED"
    PLAN_REVISION_REQUIRED = "PLAN_REVISION_REQUIRED"
    BLOCKED = "BLOCKED"
    HUMAN_APPROVAL_REQUIRED = "HUMAN_APPROVAL_REQUIRED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class AcceptanceCriterion(BaseModel):
    """A single verifiable acceptance criterion for the active goal."""

    id: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    verified: bool = False
    evidence_ids: list[str] = Field(default_factory=list)
    notes: Optional[str] = None


class EvidenceRecord(BaseModel):
    """Metadata for a technical evidence artifact stored in the workspace."""

    evidence_id: str = Field(..., min_length=1)
    run_id: str = Field(..., min_length=1)
    task_id: Optional[str] = None
    report_id: Optional[str] = None
    title: str = Field(..., min_length=1)
    file_path: str = Field(..., min_length=1)
    sha256: str = Field(..., min_length=1)
    description: Optional[str] = None
    created_at: datetime = Field(default_factory=utc_now)


class WorkspaceState(BaseModel):
    """Current orchestration state persisted in SQLite and mirrored to state.json."""

    run_id: str
    status: RunStatus = RunStatus.INITIALIZED
    iteration: int = 0
    current_task_id: Optional[str] = None
    last_report_id: Optional[str] = None
    last_decision_id: Optional[str] = None
    last_message_id: Optional[str] = None
    next_prompt: Optional[str] = None
    goal_title: Optional[str] = None
    updated_at: datetime = Field(default_factory=utc_now)


class StateTransition(BaseModel):
    """Audit record of a state transition."""

    run_id: str
    from_status: RunStatus
    to_status: RunStatus
    reason: str
    triggered_by: str
    created_at: datetime = Field(default_factory=utc_now)
