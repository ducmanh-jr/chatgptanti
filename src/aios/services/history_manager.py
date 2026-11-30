"""Append-only history and traceability manager for AIOS."""

from __future__ import annotations

import json
from typing import Any

from aios.config import AIOSConfig
from aios.core.models import utc_now
from aios.storage.database import Database
from aios.storage.repositories import AIOSRepository


class HistoryManager:
    """Records append-only event logs and builds traceability summaries."""

    def __init__(self, config: AIOSConfig) -> None:
        self.config = config
        self.repo = AIOSRepository(Database(config.db_path))

    def append_event(self, run_id: str, event_type: str, payload: dict[str, Any]) -> None:
        """Append an immutable event entry to workspace/current/history/events.jsonl."""
        self.config.history_dir.mkdir(parents=True, exist_ok=True)
        history_file = self.config.history_dir / "events.jsonl"
        entry = {
            "timestamp": utc_now().isoformat(),
            "run_id": run_id,
            "event_type": event_type,
            "payload": payload,
        }
        with history_file.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def get_run_timeline(self, run_id: str) -> dict[str, Any]:
        """Return full traceable history for a run from SQLite."""
        return {
            "run": self.repo.get_run(run_id),
            "tasks": self.repo.list_tasks(run_id),
            "reports": self.repo.list_reports(run_id),
            "decisions": self.repo.list_decisions(run_id),
            "evidence": self.repo.list_evidence(run_id),
            "transitions": self.repo.list_transitions(run_id),
        }
