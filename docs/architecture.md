# AIOS Architecture

## Overview

AIOS follows the model:

`USER -> ORCHESTRATOR -> EXECUTOR <-> SUPERVISOR`

- **Orchestrator (`aios.core.orchestrator.Orchestrator`)**: Central coordinator managing run lifecycle, protocol validation, state transitions, history, and consistency checks.
- **Executor Adapter (`aios.adapters.base.ExecutorAdapter`)**: Interface for Antigravity 2.0. MVP uses `ManualExecutorAdapter`.
- **Supervisor Adapter (`aios.adapters.base.SupervisorAdapter`)**: Interface for ChatGPT. MVP uses `ManualSupervisorAdapter`.
- **Storage (`aios.storage`)**: SQLite (`workspace/current/aios.db`) is the authoritative structured state store; `workspace/current/state.json` is a human-readable mirror.
- **Shared Workspace (`workspace/current/`)**:
  - `goal.md`: Ultimate goal.
  - `acceptance_criteria.yaml`: Verifiable acceptance criteria.
  - `state.json`: Mirrored run state.
  - `outbox/gpt_review_packet.md`: Generated Markdown packet for ChatGPT.
  - `inbox/gpt_decision.json`: Saved Decision JSON from ChatGPT.
  - `evidence/`: Registered technical artifacts with SHA-256 hashes.
  - `history/events.jsonl`: Append-only event log.

## Library Choices

- **Pydantic v2**: Strict schema validation (`extra="forbid"`), custom semantic validators, and JSON Schema export (`schemas/*.schema.json`).
- **PyYAML**: Human-editable `acceptance_criteria.yaml`.
- **Typer + Rich**: Ergonomic Windows CLI with clear error messages and status tables.
- **SQLite (`sqlite3`)**: Zero-dependency transactional state and full traceability.
