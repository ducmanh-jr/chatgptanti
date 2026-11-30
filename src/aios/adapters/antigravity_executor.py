"""Future Antigravity Executor Adapter (Extension Point - Not Implemented in MVP).

Planned implementation will integrate with the official `google-antigravity` Python SDK
(`Agent`, `LocalAgentConfig`, `CapabilitiesConfig`) or verified `agy` CLI commands.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from aios.adapters.base import ExecutorAdapter
from aios.core.models import RunStatus
from aios.protocols.report import ExecutionReportProtocol
from aios.protocols.task import TaskProtocol


class AntigravityExecutorAdapter(ExecutorAdapter):
    """Extension point for automated Antigravity SDK / CLI Executor."""

    def submit_task(self, task: TaskProtocol) -> str:
        raise NotImplementedError(
            "AntigravityExecutorAdapter is an extension point for post-MVP automation. "
            "Use ManualExecutorAdapter in MVP."
        )

    def get_execution_status(self, task_id: str) -> RunStatus:
        raise NotImplementedError(
            "AntigravityExecutorAdapter is an extension point for post-MVP automation."
        )

    def receive_execution_report(self, source: Optional[Path] = None) -> ExecutionReportProtocol:
        raise NotImplementedError(
            "AntigravityExecutorAdapter is an extension point for post-MVP automation."
        )

    def stop_execution(self, task_id: str, reason: str) -> None:
        raise NotImplementedError(
            "AntigravityExecutorAdapter is an extension point for post-MVP automation."
        )
