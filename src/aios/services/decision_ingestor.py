"""Decision ingestion, validation, and state transition service."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from aios.config import AIOSConfig, resolve_safe_path
from aios.core.exceptions import (
    CompletionCriteriaNotMetError,
    DecisionRejectedError,
    DuplicateMessageError,
    SecurityViolationError,
)
from aios.core.models import RunStatus, WorkspaceState, utc_now
from aios.core.state_machine import RunStateMachine
from aios.protocols.decision import DecisionProtocol, DecisionType
from aios.protocols.task import Priority, TaskProtocol
from aios.protocols.validator import detect_dangerous_directives, validate_decision
from aios.services.history_manager import HistoryManager
from aios.services.security import is_sensitive_file
from aios.services.workspace import WorkspaceService
from aios.storage.database import Database
from aios.storage.repositories import AIOSRepository


@dataclass
class IngestionResult:
    """Result of ingesting a Supervisor Decision."""

    decision: DecisionProtocol
    state: WorkspaceState
    security_warnings: list[str] = field(default_factory=list)


class DecisionIngestor:
    """Validates and applies Supervisor decisions to the active AIOS run."""

    def __init__(self, config: AIOSConfig) -> None:
        self.config = config
        self.repo = AIOSRepository(Database(config.db_path))
        self.workspace = WorkspaceService(config)
        self.history = HistoryManager(config)

    def ingest_file(self, file_path: str | Path) -> IngestionResult:
        """Read a decision file inside the workspace, validate it, and apply it."""
        resolved = resolve_safe_path(self.config.root_dir, file_path)
        if is_sensitive_file(resolved):
            raise SecurityViolationError(
                f"Refusing to read sensitive file '{resolved.name}' as a decision."
            )
        if not resolved.exists() or not resolved.is_file():
            raise FileNotFoundError(f"Decision file not found: '{resolved}'.")

        raw_text = resolved.read_text(encoding="utf-8")
        return self.ingest_raw(raw_text)

    def ingest_raw(self, raw_text: str) -> IngestionResult:
        """Validate raw JSON (or fenced JSON) decision and update orchestration state."""
        state = self.workspace.ensure_initialized()
        decision = validate_decision(raw_text)

        if decision.run_id != state.run_id:
            raise DecisionRejectedError(
                f"Decision run_id '{decision.run_id}' does not match active run_id '{state.run_id}'."
            )

        if state.last_report_id is None:
            raise DecisionRejectedError(
                "No Execution Report has been submitted in the active run yet."
            )

        if decision.based_on_report_id != state.last_report_id:
            raise DecisionRejectedError(
                f"Decision based_on_report_id '{decision.based_on_report_id}' does not match "
                f"the latest active report '{state.last_report_id}'."
            )

        if self.repo.is_message_processed(decision.message_id):
            raise DuplicateMessageError(
                f"Decision message_id '{decision.message_id}' has already been processed."
            )

        if decision.decision == DecisionType.COMPLETE:
            self._enforce_completion_gate(state)

        warnings = detect_dangerous_directives(decision.next_prompt)
        target_status = RunStateMachine.status_for_decision(decision.decision)
        transition = RunStateMachine.transition(
            run_id=state.run_id,
            from_status=state.status,
            to_status=target_status,
            reason=f"Ingested Supervisor decision {decision.decision.value} ({decision.message_id}).",
            triggered_by="supervisor",
        )

        self.repo.save_decision(decision)
        self.repo.save_transition(transition)

        if decision.decision in {
            DecisionType.CONTINUE,
            DecisionType.REQUEST_EVIDENCE,
            DecisionType.REVISE_PLAN,
        }:
            task_seq = len(self.repo.list_tasks(state.run_id)) + 1
            next_task_id = f"TASK-{state.run_id}-{task_seq:03d}"
            next_task = TaskProtocol(
                task_id=next_task_id,
                run_id=state.run_id,
                parent_task_id=state.current_task_id,
                objective=state.goal_title or "Continue AIOS objective",
                task_description=decision.next_prompt,
                priority=Priority.HIGH if decision.decision == DecisionType.REVISE_PLAN else Priority.MEDIUM,
                acceptance_criteria=[
                    c.description for c in self.workspace.load_acceptance_criteria()
                ],
            )
            self.repo.save_task(next_task)
            state.current_task_id = next_task_id

        state.status = target_status
        state.last_decision_id = decision.message_id
        state.last_message_id = decision.message_id
        state.next_prompt = decision.next_prompt
        state.updated_at = utc_now()
        self.repo.update_run(state)
        self.workspace.sync_state_file(state)

        self.history.append_event(
            run_id=state.run_id,
            event_type="DECISION_INGESTED",
            payload={
                "message_id": decision.message_id,
                "based_on_report_id": decision.based_on_report_id,
                "decision": decision.decision.value,
                "new_status": target_status.value,
                "security_warnings": warnings,
            },
        )
        return IngestionResult(decision=decision, state=state, security_warnings=warnings)

    def _enforce_completion_gate(self, state: WorkspaceState) -> None:
        """Prevent COMPLETE unless acceptance criteria and evidence are verified."""
        criteria = self.workspace.load_acceptance_criteria()
        unverified = [c.id for c in criteria if not c.verified]
        if unverified:
            raise CompletionCriteriaNotMetError(
                f"Cannot COMPLETE run '{state.run_id}': unverified acceptance criteria: {', '.join(unverified)}."
            )

        evidence = self.repo.list_evidence(state.run_id)
        last_report = self.repo.get_report(state.last_report_id) if state.last_report_id else None
        has_passing_test = bool(last_report and any(t.passed for t in last_report.test_results))
        if not evidence and not has_passing_test:
            raise CompletionCriteriaNotMetError(
                f"Cannot COMPLETE run '{state.run_id}': no registered evidence or passing test results found."
            )
