"""Decision Protocol (v1.0) - Structured decision from Supervisor (ChatGPT) to Orchestrator."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from aios.config import DEFAULT_PROTOCOL_VERSION, SUPPORTED_PROTOCOL_VERSIONS
from aios.core.models import utc_now


class DecisionType(str, Enum):
    """Valid Supervisor decisions."""

    CONTINUE = "CONTINUE"
    REQUEST_EVIDENCE = "REQUEST_EVIDENCE"
    REVISE_PLAN = "REVISE_PLAN"
    COMPLETE = "COMPLETE"
    BLOCKED = "BLOCKED"
    HUMAN_APPROVAL = "HUMAN_APPROVAL"


class DecisionProtocol(BaseModel):
    """Structured Supervisor decision payload."""

    model_config = ConfigDict(extra="forbid")

    protocol_version: str = Field(default=DEFAULT_PROTOCOL_VERSION)
    message_id: str = Field(..., min_length=1)
    run_id: str = Field(..., min_length=1)
    based_on_report_id: str = Field(..., min_length=1)
    decision: DecisionType
    summary: str = Field(..., min_length=1)
    verified_findings: list[str] = Field(default_factory=list)
    rejected_findings: list[str] = Field(default_factory=list)
    evidence_requests: list[str] = Field(default_factory=list)
    next_prompt: str = Field(default="")
    acceptance_updates: list[str | dict[str, Any]] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    human_action_required: bool = False
    human_action_description: Optional[str] = None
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
    def validate_decision_semantics(self) -> "DecisionProtocol":
        """Enforce decision-specific invariants."""
        if self.decision == DecisionType.REQUEST_EVIDENCE:
            if not self.evidence_requests:
                raise ValueError(
                    "Decision 'REQUEST_EVIDENCE' must specify at least one item in 'evidence_requests'."
                )
            if not self.next_prompt.strip():
                self.next_prompt = (
                    "Provide the requested evidence and attach verifiable artifacts: "
                    + "; ".join(self.evidence_requests)
                )
        if self.decision in {DecisionType.CONTINUE, DecisionType.REVISE_PLAN} and not self.next_prompt.strip():
            raise ValueError(
                f"Decision '{self.decision.value}' must include a non-empty 'next_prompt'."
            )
        if self.decision == DecisionType.HUMAN_APPROVAL and not (
            self.human_action_required or (self.human_action_description and self.human_action_description.strip())
        ):
            raise ValueError(
                "Decision 'HUMAN_APPROVAL' must set 'human_action_required=true' or provide 'human_action_description'."
            )
        return self
