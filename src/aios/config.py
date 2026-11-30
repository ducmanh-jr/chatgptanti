"""Configuration and path utilities for AIOS."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from aios.core.exceptions import SecurityViolationError

SUPPORTED_PROTOCOL_VERSIONS = frozenset({"1.0"})
DEFAULT_PROTOCOL_VERSION = "1.0"


@dataclass(frozen=True)
class AIOSConfig:
    """Resolved paths and runtime settings for an AIOS workspace."""

    root_dir: Path
    workspace_dir: Path
    db_path: Path
    goal_file: Path
    acceptance_file: Path
    state_file: Path
    inbox_dir: Path
    outbox_dir: Path
    evidence_dir: Path
    history_dir: Path
    default_packet_file: Path
    default_decision_file: Path

    @classmethod
    def from_root(cls, root: str | Path | None = None) -> "AIOSConfig":
        """Build configuration anchored at a project root directory."""
        root_dir = Path(root).resolve() if root else Path.cwd().resolve()
        workspace_dir = root_dir / "workspace" / "current"
        inbox_dir = workspace_dir / "inbox"
        outbox_dir = workspace_dir / "outbox"
        return cls(
            root_dir=root_dir,
            workspace_dir=workspace_dir,
            db_path=workspace_dir / "aios.db",
            goal_file=workspace_dir / "goal.md",
            acceptance_file=workspace_dir / "acceptance_criteria.yaml",
            state_file=workspace_dir / "state.json",
            inbox_dir=inbox_dir,
            outbox_dir=outbox_dir,
            evidence_dir=workspace_dir / "evidence",
            history_dir=workspace_dir / "history",
            default_packet_file=outbox_dir / "gpt_review_packet.md",
            default_decision_file=inbox_dir / "gpt_decision.json",
        )


def resolve_safe_path(base_dir: Path, target: str | Path) -> Path:
    """Resolve `target` and guarantee it stays within `base_dir`.

    Prevents path traversal attacks (e.g. `../../etc/passwd` or absolute paths
    pointing outside the authorized workspace).
    """
    base_resolved = base_dir.resolve()
    candidate = Path(target)
    if not candidate.is_absolute():
        resolved = (base_resolved / candidate).resolve()
    else:
        resolved = candidate.resolve()

    try:
        resolved.relative_to(base_resolved)
    except ValueError as exc:
        raise SecurityViolationError(
            f"Path traversal blocked: '{target}' resolves outside authorized directory '{base_resolved}'."
        ) from exc
    return resolved
