"""Repository layer for persisting AIOS runs, goals, tasks, reports, decisions, and evidence."""

from __future__ import annotations

from datetime import datetime
import json
from typing import Callable, Optional

from aios.core.models import (
    EvidenceRecord,
    RunStatus,
    StateTransition,
    WorkspaceState,
    utc_now,
)
from aios.protocols.decision import DecisionProtocol
from aios.protocols.report import ExecutionReportProtocol
from aios.protocols.task import TaskProtocol
from aios.storage.database import Database


class AIOSRepository:
    """Data access layer backed by SQLite."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def create_run(self, state: WorkspaceState) -> None:
        """Persist a newly initialized run."""
        now_iso = utc_now().isoformat()
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO runs (
                    run_id, status, iteration, current_task_id, last_report_id,
                    last_decision_id, last_message_id, next_prompt, goal_title,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    state.run_id,
                    state.status.value,
                    state.iteration,
                    state.current_task_id,
                    state.last_report_id,
                    state.last_decision_id,
                    state.last_message_id,
                    state.next_prompt,
                    state.goal_title,
                    now_iso,
                    state.updated_at.isoformat(),
                ),
            )

    def get_latest_run(self) -> Optional[WorkspaceState]:
        """Return the most recently updated run, or None if none exist."""
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM runs ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
        if row is None:
            return None
        return self._row_to_workspace_state(row)

    def get_run(self, run_id: str) -> Optional[WorkspaceState]:
        """Return a specific run by run_id."""
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
        if row is None:
            return None
        return self._row_to_workspace_state(row)

    def update_run(self, state: WorkspaceState) -> None:
        """Update mutable fields of an existing run."""
        with self.db.connect() as conn:
            conn.execute(
                """
                UPDATE runs
                SET status = ?,
                    iteration = ?,
                    current_task_id = ?,
                    last_report_id = ?,
                    last_decision_id = ?,
                    last_message_id = ?,
                    next_prompt = ?,
                    goal_title = ?,
                    updated_at = ?
                WHERE run_id = ?
                """,
                (
                    state.status.value,
                    state.iteration,
                    state.current_task_id,
                    state.last_report_id,
                    state.last_decision_id,
                    state.last_message_id,
                    state.next_prompt,
                    state.goal_title,
                    state.updated_at.isoformat(),
                    state.run_id,
                ),
            )

    def save_goal(self, run_id: str, title: str, content: str) -> None:
        """Append a goal record for the run."""
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO goals (run_id, title, content, created_at) VALUES (?, ?, ?, ?)",
                (run_id, title, content, utc_now().isoformat()),
            )

    def get_latest_goal(self, run_id: str) -> Optional[tuple[str, str, str]]:
        """Return (title, content, created_at) for the latest goal of a run."""
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT title, content, created_at FROM goals WHERE run_id = ? ORDER BY id DESC LIMIT 1",
                (run_id,),
            ).fetchone()
        if row is None:
            return None
        return (row["title"], row["content"], row["created_at"])

    def save_task(self, task: TaskProtocol) -> None:
        """Persist a TaskProtocol record."""
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO tasks (
                    task_id, run_id, parent_task_id, protocol_version,
                    objective, task_description, priority, payload_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task.task_id,
                    task.run_id,
                    task.parent_task_id,
                    task.protocol_version,
                    task.objective,
                    task.task_description,
                    task.priority.value,
                    task.model_dump_json(),
                    task.created_at.isoformat(),
                ),
            )

    def get_task(self, task_id: str) -> Optional[TaskProtocol]:
        """Fetch a TaskProtocol by task_id."""
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM tasks WHERE task_id = ?",
                (task_id,),
            ).fetchone()
        if row is None:
            return None
        return TaskProtocol.model_validate_json(row["payload_json"])

    def list_tasks(self, run_id: str) -> list[TaskProtocol]:
        """List all tasks for a run in chronological order."""
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM tasks WHERE run_id = ? ORDER BY created_at ASC",
                (run_id,),
            ).fetchall()
        return [TaskProtocol.model_validate_json(row["payload_json"]) for row in rows]

    def save_report(self, report: ExecutionReportProtocol) -> None:
        """Persist an ExecutionReportProtocol record."""
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO reports (
                    report_id, run_id, task_id, protocol_version,
                    execution_status, payload_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.report_id,
                    report.run_id,
                    report.task_id,
                    report.protocol_version,
                    report.execution_status.value,
                    report.model_dump_json(),
                    report.created_at.isoformat(),
                ),
            )

    def get_report(self, report_id: str) -> Optional[ExecutionReportProtocol]:
        """Fetch an ExecutionReportProtocol by report_id."""
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM reports WHERE report_id = ?",
                (report_id,),
            ).fetchone()
        if row is None:
            return None
        return ExecutionReportProtocol.model_validate_json(row["payload_json"])

    def list_reports(self, run_id: str) -> list[ExecutionReportProtocol]:
        """List all reports for a run in chronological order."""
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM reports WHERE run_id = ? ORDER BY created_at ASC",
                (run_id,),
            ).fetchall()
        return [ExecutionReportProtocol.model_validate_json(row["payload_json"]) for row in rows]

    def is_message_processed(self, message_id: str) -> bool:
        """Return True if a Supervisor decision message_id has already been processed."""
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM processed_messages WHERE message_id = ?",
                (message_id,),
            ).fetchone()
        return row is not None

    def has_decision_for_report(self, report_id: str) -> bool:
        """Return True if a Supervisor decision already exists for `report_id`."""
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM decisions WHERE based_on_report_id = ?",
                (report_id,),
            ).fetchone()
        return row is not None

    def apply_decision_atomic(
        self,
        decision: DecisionProtocol,
        transition: StateTransition,
        updated_state: WorkspaceState,
        next_task: Optional[TaskProtocol] = None,
        fault_hook: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Atomically persist decision, processed_message, transition, optional task, and run state.

        Rolls back the entire SQLite transaction if any step fails.
        """
        now_iso = utc_now().isoformat()
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO decisions (
                    message_id, run_id, based_on_report_id, protocol_version,
                    decision, summary, next_prompt, payload_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    decision.message_id,
                    decision.run_id,
                    decision.based_on_report_id,
                    decision.protocol_version,
                    decision.decision.value,
                    decision.summary,
                    decision.next_prompt,
                    decision.model_dump_json(),
                    decision.created_at.isoformat(),
                ),
            )
            if fault_hook:
                fault_hook("after_decision_insert")

            conn.execute(
                "INSERT INTO processed_messages (message_id, run_id, processed_at) VALUES (?, ?, ?)",
                (decision.message_id, decision.run_id, now_iso),
            )
            if fault_hook:
                fault_hook("after_processed_message_insert")

            conn.execute(
                """
                INSERT INTO state_transitions (
                    run_id, from_status, to_status, reason, triggered_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    transition.run_id,
                    transition.from_status.value,
                    transition.to_status.value,
                    transition.reason,
                    transition.triggered_by,
                    transition.created_at.isoformat(),
                ),
            )
            if fault_hook:
                fault_hook("after_transition_insert")

            if next_task is not None:
                conn.execute(
                    """
                    INSERT INTO tasks (
                        task_id, run_id, parent_task_id, protocol_version,
                        objective, task_description, priority, payload_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        next_task.task_id,
                        next_task.run_id,
                        next_task.parent_task_id,
                        next_task.protocol_version,
                        next_task.objective,
                        next_task.task_description,
                        next_task.priority.value,
                        next_task.model_dump_json(),
                        next_task.created_at.isoformat(),
                    ),
                )
            if fault_hook:
                fault_hook("after_task_insert")

            for upd in decision.acceptance_updates:
                upd_text = upd if isinstance(upd, str) else json.dumps(upd, ensure_ascii=False)
                conn.execute(
                    """
                    INSERT INTO pending_acceptance_updates (
                        run_id, decision_message_id, update_text, status, created_at
                    ) VALUES (?, ?, ?, 'PENDING_HUMAN_APPROVAL', ?)
                    """,
                    (decision.run_id, decision.message_id, upd_text, now_iso),
                )

            conn.execute(
                """
                UPDATE runs
                SET status = ?,
                    iteration = ?,
                    current_task_id = ?,
                    last_report_id = ?,
                    last_decision_id = ?,
                    last_message_id = ?,
                    next_prompt = ?,
                    goal_title = ?,
                    updated_at = ?
                WHERE run_id = ?
                """,
                (
                    updated_state.status.value,
                    updated_state.iteration,
                    updated_state.current_task_id,
                    updated_state.last_report_id,
                    updated_state.last_decision_id,
                    updated_state.last_message_id,
                    updated_state.next_prompt,
                    updated_state.goal_title,
                    updated_state.updated_at.isoformat(),
                    updated_state.run_id,
                ),
            )

    def list_pending_acceptance_updates(self, run_id: str) -> list[dict[str, str]]:
        """List proposed acceptance criteria updates awaiting human approval."""
        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT decision_message_id, update_text, status, created_at
                FROM pending_acceptance_updates
                WHERE run_id = ?
                ORDER BY id ASC
                """,
                (run_id,),
            ).fetchall()
        return [
            {
                "decision_message_id": row["decision_message_id"],
                "update_text": row["update_text"],
                "status": row["status"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def save_decision(self, decision: DecisionProtocol) -> None:
        """Persist a DecisionProtocol and mark its message_id as processed."""
        now_iso = utc_now().isoformat()
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO decisions (
                    message_id, run_id, based_on_report_id, protocol_version,
                    decision, summary, next_prompt, payload_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    decision.message_id,
                    decision.run_id,
                    decision.based_on_report_id,
                    decision.protocol_version,
                    decision.decision.value,
                    decision.summary,
                    decision.next_prompt,
                    decision.model_dump_json(),
                    decision.created_at.isoformat(),
                ),
            )
            conn.execute(
                "INSERT INTO processed_messages (message_id, run_id, processed_at) VALUES (?, ?, ?)",
                (decision.message_id, decision.run_id, now_iso),
            )

    def list_decisions(self, run_id: str) -> list[DecisionProtocol]:
        """List all decisions for a run in chronological order."""
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM decisions WHERE run_id = ? ORDER BY created_at ASC",
                (run_id,),
            ).fetchall()
        return [DecisionProtocol.model_validate_json(row["payload_json"]) for row in rows]

    def save_evidence(self, record: EvidenceRecord) -> None:
        """Persist evidence metadata."""
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO evidence (
                    evidence_id, run_id, task_id, report_id,
                    title, file_path, sha256, description, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.evidence_id,
                    record.run_id,
                    record.task_id,
                    record.report_id,
                    record.title,
                    record.file_path,
                    record.sha256,
                    record.description,
                    record.created_at.isoformat(),
                ),
            )

    def get_evidence(self, evidence_id: str) -> Optional[EvidenceRecord]:
        """Fetch an EvidenceRecord by evidence_id."""
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM evidence WHERE evidence_id = ?",
                (evidence_id,),
            ).fetchone()
        if row is None:
            return None
        return EvidenceRecord(
            evidence_id=row["evidence_id"],
            run_id=row["run_id"],
            task_id=row["task_id"],
            report_id=row["report_id"],
            title=row["title"],
            file_path=row["file_path"],
            sha256=row["sha256"],
            description=row["description"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def list_evidence(self, run_id: str) -> list[EvidenceRecord]:
        """List all evidence records for a run."""
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM evidence WHERE run_id = ? ORDER BY created_at ASC",
                (run_id,),
            ).fetchall()
        return [
            EvidenceRecord(
                evidence_id=row["evidence_id"],
                run_id=row["run_id"],
                task_id=row["task_id"],
                report_id=row["report_id"],
                title=row["title"],
                file_path=row["file_path"],
                sha256=row["sha256"],
                description=row["description"],
                created_at=datetime.fromisoformat(row["created_at"]),
            )
            for row in rows
        ]

    def save_transition(self, transition: StateTransition) -> None:
        """Append a state transition audit record."""
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO state_transitions (
                    run_id, from_status, to_status, reason, triggered_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    transition.run_id,
                    transition.from_status.value,
                    transition.to_status.value,
                    transition.reason,
                    transition.triggered_by,
                    transition.created_at.isoformat(),
                ),
            )

    def list_transitions(self, run_id: str) -> list[StateTransition]:
        """List all state transitions for a run in chronological order."""
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM state_transitions WHERE run_id = ? ORDER BY id ASC",
                (run_id,),
            ).fetchall()
        return [
            StateTransition(
                run_id=row["run_id"],
                from_status=RunStatus(row["from_status"]),
                to_status=RunStatus(row["to_status"]),
                reason=row["reason"],
                triggered_by=row["triggered_by"],
                created_at=datetime.fromisoformat(row["created_at"]),
            )
            for row in rows
        ]

    @staticmethod
    def _row_to_workspace_state(row) -> WorkspaceState:
        return WorkspaceState(
            run_id=row["run_id"],
            status=RunStatus(row["status"]),
            iteration=row["iteration"],
            current_task_id=row["current_task_id"],
            last_report_id=row["last_report_id"],
            last_decision_id=row["last_decision_id"],
            last_message_id=row["last_message_id"],
            next_prompt=row["next_prompt"],
            goal_title=row["goal_title"],
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )
