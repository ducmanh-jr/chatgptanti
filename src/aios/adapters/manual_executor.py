"""Manual Executor Adapter for Antigravity human-in-the-loop workflow (MVP)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from aios.adapters.base import ExecutorAdapter
from aios.config import AIOSConfig, resolve_safe_path
from aios.core.models import RunStatus, utc_now
from aios.core.state_machine import RunStateMachine
from aios.protocols.report import ExecutionReportProtocol
from aios.protocols.task import TaskProtocol
from aios.protocols.validator import validate_execution_report
from aios.services.workspace import WorkspaceService
from aios.storage.database import Database
from aios.storage.repositories import AIOSRepository


class ManualExecutorAdapter(ExecutorAdapter):
    """File-based manual Executor adapter for Antigravity."""

    def __init__(self, config: AIOSConfig) -> None:
        self.config = config
        self.repo = AIOSRepository(Database(config.db_path))
        self.workspace = WorkspaceService(config)

    def submit_task(self, task: TaskProtocol) -> str:
        """Persist task and write `next_task.json` in inbox for Antigravity."""
        if self.repo.get_task(task.task_id) is None:
            self.repo.save_task(task)
        task_file = self.config.inbox_dir / "next_task.json"
        self.config.inbox_dir.mkdir(parents=True, exist_ok=True)
        task_file.write_text(task.model_dump_json(indent=2), encoding="utf-8")
        return task.task_id

    def get_execution_status(self, task_id: str) -> RunStatus:
        """Return the current run status from SQLite."""
        state = self.workspace.ensure_initialized()
        return state.status

    def receive_execution_report(self, source: Optional[Path] = None) -> ExecutionReportProtocol:
        """Read and validate an ExecutionReport JSON file from the workspace."""
        target = source or (self.config.outbox_dir / "execution_report.json")
        resolved = resolve_safe_path(self.config.root_dir, target)
        raw = resolved.read_text(encoding="utf-8")
        return validate_execution_report(raw)

    def stop_execution(self, task_id: str, reason: str) -> None:
        """Mark the run as BLOCKED when execution is stopped."""
        state = self.workspace.ensure_initialized()
        if state.status != RunStatus.BLOCKED:
            transition = RunStateMachine.transition(
                run_id=state.run_id,
                from_status=state.status,
                to_status=RunStatus.BLOCKED,
                reason=f"Stopped task {task_id}: {reason}",
                triggered_by="orchestrator",
            )
            self.repo.save_transition(transition)
            state.status = RunStatus.BLOCKED
            state.updated_at = utc_now()
            self.repo.update_run(state)
            self.workspace.sync_state_file(state)
