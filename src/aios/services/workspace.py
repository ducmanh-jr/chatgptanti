"""Workspace management service for AIOS."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Optional

import yaml

from aios.config import AIOSConfig, resolve_safe_path
from aios.core.exceptions import (
    CompletionCriteriaNotMetError,
    StateTransitionError,
    WorkspaceNotInitializedError,
)
from aios.core.models import (
    AcceptanceCriterion,
    RunStatus,
    WorkspaceState,
    utc_now,
)
from aios.core.state_machine import RunStateMachine
from aios.protocols.task import Priority, TaskProtocol
from aios.services.evidence_manager import compute_sha256
from aios.storage.database import Database
from aios.storage.repositories import AIOSRepository


def generate_run_id() -> str:
    """Generate a unique run identifier."""
    stamp = utc_now().strftime("%Y%m%d-%H%M%S")
    suffix = uuid.uuid4().hex[:6].upper()
    return f"RUN-{stamp}-{suffix}"


class WorkspaceService:
    """Manages workspace initialization, goals, acceptance criteria, and state mirroring."""

    def __init__(self, config: AIOSConfig) -> None:
        self.config = config
        self.db = Database(config.db_path)
        self.repo = AIOSRepository(self.db)

    def ensure_initialized(self) -> WorkspaceState:
        """Return active WorkspaceState or raise WorkspaceNotInitializedError."""
        if not self.config.db_path.exists():
            raise WorkspaceNotInitializedError(
                f"AIOS workspace is not initialized at '{self.config.workspace_dir}'. Run 'aios init' first."
            )
        self.db.initialize()
        state = self.repo.get_latest_run()
        if state is None:
            raise WorkspaceNotInitializedError(
                "AIOS database exists but contains no active run. Run 'aios init' to create one."
            )
        return state

    def init_workspace(self, force_new_run: bool = False) -> WorkspaceState:
        """Create workspace directory structure, SQLite schema, and initial run."""
        for directory in (
            self.config.workspace_dir,
            self.config.inbox_dir,
            self.config.outbox_dir,
            self.config.evidence_dir,
            self.config.history_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)

        self.db.initialize()
        existing = self.repo.get_latest_run()
        if existing is not None and not force_new_run:
            self.sync_state_file(existing)
            return existing

        run_id = generate_run_id()
        state = WorkspaceState(run_id=run_id, status=RunStatus.INITIALIZED)
        self.repo.create_run(state)

        if not self.config.goal_file.exists():
            self.config.goal_file.write_text(
                "# AIOS Ultimate Goal\n\n_No goal set yet. Run `aios goal set` to define the objective._\n",
                encoding="utf-8",
            )

        if not self.config.acceptance_file.exists():
            self.save_acceptance_criteria([])

        self.sync_state_file(state)
        return state

    def set_goal(
        self,
        title: str,
        description: str,
        criteria: Optional[list[str]] = None,
    ) -> WorkspaceState:
        """Set or update the ultimate goal and acceptance criteria for the active run."""
        state = self.ensure_initialized()
        goal_md = f"# {title}\n\n{description.strip()}\n"
        self.config.goal_file.write_text(goal_md, encoding="utf-8")
        self.repo.save_goal(state.run_id, title, description.strip())

        criteria_items: list[AcceptanceCriterion] = []
        if criteria:
            for idx, item in enumerate(criteria, start=1):
                criteria_items.append(
                    AcceptanceCriterion(id=f"AC-{idx:02d}", description=item.strip())
                )
            self.save_acceptance_criteria(criteria_items)
        else:
            criteria_items = self.load_acceptance_criteria()

        if state.current_task_id is None:
            task_id = f"TASK-{state.run_id}-001"
            task = TaskProtocol(
                task_id=task_id,
                run_id=state.run_id,
                objective=title,
                task_description=description.strip(),
                priority=Priority.HIGH,
                acceptance_criteria=[c.description for c in criteria_items],
            )
            self.repo.save_task(task)
            state.current_task_id = task_id

        if state.status == RunStatus.INITIALIZED:
            transition = RunStateMachine.transition(
                run_id=state.run_id,
                from_status=state.status,
                to_status=RunStatus.EXECUTING,
                reason="Goal and initial task configured.",
                triggered_by="user",
            )
            self.repo.save_transition(transition)
            state.status = RunStatus.EXECUTING

        state.goal_title = title
        state.next_prompt = description.strip()
        state.updated_at = utc_now()
        self.repo.update_run(state)
        self.sync_state_file(state)
        return state

    def load_goal_text(self) -> str:
        """Read goal.md content."""
        if not self.config.goal_file.exists():
            return ""
        return self.config.goal_file.read_text(encoding="utf-8")

    def load_acceptance_criteria(self) -> list[AcceptanceCriterion]:
        """Load acceptance criteria from workspace/current/acceptance_criteria.yaml."""
        if not self.config.acceptance_file.exists():
            return []
        raw = yaml.safe_load(self.config.acceptance_file.read_text(encoding="utf-8")) or {}
        items = raw.get("criteria", []) if isinstance(raw, dict) else []
        return [AcceptanceCriterion.model_validate(item) for item in items]

    def save_acceptance_criteria(self, criteria: list[AcceptanceCriterion]) -> None:
        """Persist acceptance criteria to workspace/current/acceptance_criteria.yaml."""
        payload = {"criteria": [c.model_dump() for c in criteria]}
        self.config.acceptance_file.write_text(
            yaml.safe_dump(payload, sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )

    def mark_criterion_verified(
        self,
        criterion_id: str,
        evidence_id: str,
        notes: Optional[str] = None,
    ) -> list[AcceptanceCriterion]:
        """Mark an acceptance criterion as verified after validating its evidence."""
        state = self.ensure_initialized()
        ev = self.repo.get_evidence(evidence_id)
        if ev is None:
            raise CompletionCriteriaNotMetError(f"Evidence '{evidence_id}' not found.")
        if ev.run_id != state.run_id:
            raise CompletionCriteriaNotMetError(
                f"Evidence '{evidence_id}' belongs to run '{ev.run_id}', not active run '{state.run_id}'."
            )
        ev_path = resolve_safe_path(self.config.root_dir, ev.file_path)
        if not ev_path.exists() or not ev_path.is_file():
            raise CompletionCriteriaNotMetError(f"Evidence file missing on disk: '{ev.file_path}'.")
        if compute_sha256(ev_path) != ev.sha256:
            raise CompletionCriteriaNotMetError(
                f"Evidence '{evidence_id}' SHA-256 mismatch: file '{ev.file_path}' was modified after registration."
            )

        criteria = self.load_acceptance_criteria()
        found = False
        for item in criteria:
            if item.id == criterion_id:
                item.verified = True
                if evidence_id not in item.evidence_ids:
                    item.evidence_ids.append(evidence_id)
                if notes:
                    item.notes = notes
                found = True
                break
        if not found:
            raise ValueError(f"Acceptance criterion '{criterion_id}' not found.")
        self.save_acceptance_criteria(criteria)
        return criteria

    def resume_run(self, reason: str) -> WorkspaceState:
        """Explicitly resume a run from BLOCKED or HUMAN_APPROVAL_REQUIRED to EXECUTING."""
        state = self.ensure_initialized()
        if state.status not in {RunStatus.BLOCKED, RunStatus.HUMAN_APPROVAL_REQUIRED}:
            raise StateTransitionError(
                f"Cannot resume run '{state.run_id}' from status '{state.status.value}'. "
                "Resume is only allowed from BLOCKED or HUMAN_APPROVAL_REQUIRED."
            )
        transition = RunStateMachine.transition(
            run_id=state.run_id,
            from_status=state.status,
            to_status=RunStatus.EXECUTING,
            reason=reason,
            triggered_by="user",
        )
        self.repo.save_transition(transition)
        state.status = RunStatus.EXECUTING
        state.updated_at = utc_now()
        self.repo.update_run(state)
        self.sync_state_file(state)
        return state

    def sync_state_file(self, state: WorkspaceState) -> None:
        """Mirror SQLite state to workspace/current/state.json."""
        self.config.state_file.write_text(
            state.model_dump_json(indent=2),
            encoding="utf-8",
        )
