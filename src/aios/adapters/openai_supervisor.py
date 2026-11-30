"""Future OpenAI Responses API Supervisor Adapter (Extension Point - Not Implemented in MVP).

Planned implementation will use the official OpenAI Python SDK Responses API:
    client.responses.parse(
        model=...,
        input=[...],
        text_format=DecisionProtocol,
    )
to guarantee 100% JSON Schema compliance with DecisionProtocol v1.0.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from aios.adapters.base import SupervisorAdapter
from aios.protocols.decision import DecisionProtocol
from aios.protocols.report import ExecutionReportProtocol


class OpenAISupervisorAdapter(SupervisorAdapter):
    """Extension point for automated OpenAI Responses API Supervisor."""

    def __init__(self, model: str = "gpt-4o", api_key: Optional[str] = None) -> None:
        self.model = model
        self.api_key = api_key

    def submit_review(
        self,
        report: ExecutionReportProtocol,
        diff_text: Optional[str] = None,
    ) -> str:
        raise NotImplementedError(
            "OpenAISupervisorAdapter is an extension point for post-MVP automation. "
            "Use ManualSupervisorAdapter in MVP."
        )

    def receive_decision(self, source: Optional[Path] = None) -> DecisionProtocol:
        raise NotImplementedError(
            "OpenAISupervisorAdapter is an extension point for post-MVP automation. "
            "Use ManualSupervisorAdapter in MVP."
        )
