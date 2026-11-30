"""Evidence management service for AIOS."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path
from typing import Optional

from aios.config import AIOSConfig, resolve_safe_path
from aios.core.exceptions import SecurityViolationError
from aios.core.models import EvidenceRecord
from aios.services.security import is_sensitive_file
from aios.storage.database import Database
from aios.storage.repositories import AIOSRepository


def compute_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


class EvidenceManager:
    """Registers and lists verifiable technical evidence inside the workspace."""

    def __init__(self, config: AIOSConfig) -> None:
        self.config = config
        self.repo = AIOSRepository(Database(config.db_path))

    def register_evidence(
        self,
        run_id: str,
        title: str,
        file_path: str | Path,
        task_id: Optional[str] = None,
        report_id: Optional[str] = None,
        description: Optional[str] = None,
        evidence_id: Optional[str] = None,
    ) -> EvidenceRecord:
        """Validate, hash, and record an evidence artifact within the authorized root."""
        resolved = resolve_safe_path(self.config.root_dir, file_path)
        if is_sensitive_file(resolved):
            raise SecurityViolationError(
                f"Refusing to register sensitive file '{resolved.name}' as evidence."
            )
        if not resolved.exists() or not resolved.is_file():
            raise FileNotFoundError(f"Evidence file not found: '{resolved}'.")

        rel_path = resolved.relative_to(self.config.root_dir).as_posix()
        record = EvidenceRecord(
            evidence_id=evidence_id or f"EV-{uuid.uuid4().hex[:8].upper()}",
            run_id=run_id,
            task_id=task_id,
            report_id=report_id,
            title=title,
            file_path=rel_path,
            sha256=compute_sha256(resolved),
            description=description,
        )
        self.repo.save_evidence(record)
        return record

    def list_evidence(self, run_id: str) -> list[EvidenceRecord]:
        """List all registered evidence for a run."""
        return self.repo.list_evidence(run_id)
