"""Task Protocol (v1.0) - Task assignment from Orchestrator/Supervisor to Executor."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from aios.config import DEFAULT_PROTOCOL_VERSION, SUPPORTED_PROTOCOL_VERSIONS
from aios.core.models import utc_now


class Priority(str, Enum):
    """Task execution priority."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class TaskProtocol(BaseModel):
    """Structured task assignment for the Executor."""

    model_config = ConfigDict(extra="forbid")

    protocol_version: str = Field(default=DEFAULT_PROTOCOL_VERSION)
    task_id: str = Field(..., min_length=1)
    run_id: str = Field(..., min_length=1)
    parent_task_id: Optional[str] = None
    objective: str = Field(..., min_length=1)
    task_description: str = Field(..., min_length=1)
    priority: Priority = Priority.MEDIUM
    constraints: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    expected_outputs: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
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
