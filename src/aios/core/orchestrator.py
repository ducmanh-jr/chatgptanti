"""Central Orchestrator coordinating Executor, Supervisor, and Workspace state."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from aios.adapters.base import ExecutorAdapter, SupervisorAdapter
from aios.adapters.manual_executor import ManualExecutorAdapter
from aios.adapters.manual_supervisor import ManualSupervisorAdapter
from aios.config import AIOSConfig
from aios.core.models import WorkspaceState
from aios.protocols.report import ExecutionReportProtocol
from aios.services.decision_ingestor import DecisionIngestor, IngestionResult
from aios.services.evidence_manager import EvidenceManager
from aios.services.history_manager import HistoryManager
from aios.services.packet_generator import PacketGenerator
from aios.services.workspace import WorkspaceService
from aios.storage.database import Database
from aios.storage.repositories import AIOSRepository


@dataclass
class VerificationSummary:
    """Consistency check results for the active AIOS workspace."""

    ok: bool
    issues: list[str]
    run_id: str
    reports_count: int
    decisions_count: int
    tasks_count: int
    evidence_count: int


class Orchestrator:
    """Central AIOS coordinator independent of specific AI transport/adapters."""

    def __init__(
        self,
        config: AIOSConfig,
        supervisor: Optional[SupervisorAdapter] = None,
        executor: Optional[ExecutorAdapter] = None,
    ) -> None:
        self.config = config
        self.db = Database(config.db_path)
        self.repo = AIOSRepository(self.db)
        self.workspace = WorkspaceService(config)
        self.packet_generator = PacketGenerator(config)
        self.decision_ingestor = DecisionIngestor(config)
        self.evidence_manager = EvidenceManager(config)
        self.history_manager = HistoryManager(config)
        self.supervisor = supervisor or ManualSupervisorAdapter(config)
        self.executor = executor or ManualExecutorAdapter(config)

    def init(self, force_new_run: bool = False) -> WorkspaceState:
        """Initialize the AIOS workspace."""
        return self.workspace.init_workspace(force_new_run=force_new_run)

    def set_goal(
        self,
        title: str,
        description: str,
        criteria: Optional[list[str]] = None,
    ) -> WorkspaceState:
        """Define the ultimate goal and acceptance criteria."""
        return self.workspace.set_goal(title=title, description=description, criteria=criteria)

    def get_status(self) -> WorkspaceState:
        """Return the current WorkspaceState."""
        return self.workspace.ensure_initialized()

    def handoff(
        self,
        report: ExecutionReportProtocol,
        diff_text: Optional[str] = None,
    ) -> str:
        """Submit an execution report and hand off review to the SupervisorAdapter."""
        return self.supervisor.submit_review(report=report, diff_text=diff_text)

    def ingest_decision_file(self, file_path: Path) -> IngestionResult:
        """Ingest and validate a Supervisor decision from a file."""
        return self.decision_ingestor.ingest_file(file_path)

    def verify_consistency(self) -> VerificationSummary:
        """Verify consistency across SQLite records, state.json, and workspace files."""
        state = self.workspace.ensure_initialized()
        issues: list[str] = []

        tasks = self.repo.list_tasks(state.run_id)
        reports = self.repo.list_reports(state.run_id)
        decisions = self.repo.list_decisions(state.run_id)
        evidence = self.repo.list_evidence(state.run_id)

        if not self.config.state_file.exists():
            issues.append("Missing workspace/current/state.json.")
        else:
            mirrored = WorkspaceState.model_validate_json(
                self.config.state_file.read_text(encoding="utf-8")
            )
            if mirrored.run_id != state.run_id or mirrored.status != state.status:
                issues.append("state.json is out of sync with SQLite state.")

        report_ids = {r.report_id for r in reports}
        for dec in decisions:
            if dec.based_on_report_id not in report_ids:
                issues.append(
                    f"Decision '{dec.message_id}' references missing report '{dec.based_on_report_id}'."
                )

        if state.last_report_id and state.last_report_id not in report_ids:
            issues.append(f"State references missing last_report_id '{state.last_report_id}'.")

        return VerificationSummary(
            ok=len(issues) == 0,
            issues=issues,
            run_id=state.run_id,
            reports_count=len(reports),
            decisions_count=len(decisions),
            tasks_count=len(tasks),
            evidence_count=len(evidence),
        )
