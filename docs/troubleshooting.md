# AIOS Troubleshooting Guide

This guide covers common operational, installation, protocol, and state recovery issues when running AIOS on Windows 11.

## 1. Installation & Environment Issues

### `pip install -e .[dev]` fails or warns about `setuptools`
- **Symptom**: `error: invalid command 'bdist_wheel'` or dependency conflicts in global Python.
- **Cause**: Global Python may lack `wheel` or have unrelated packages with conflicting upper bounds.
- **Fix**: Always use a dedicated virtual environment:
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\Activate.ps1
  python -m pip install -e .[dev]
  ```
  AIOS constrains `[build-system]` to `setuptools>=65.0,<82` in `pyproject.toml` to avoid PEP 517 build isolation conflicts.

### `aios` command is not recognized (`aios --help` fails)
- **Symptom**: PowerShell reports `aios : The term 'aios' is not recognized...`
- **Cause**: The active virtual environment's `Scripts\` folder is not on `PATH`, or the venv is not activated.
- **Fix**:
  1. Activate the virtual environment (`.\.venv\Scripts\Activate.ps1`), OR
  2. Run via module invocation: `python -m aios --help`.

---

## 2. Protocol & JSON Ingestion Errors

### `Invalid JSON payload` or `ProtocolValidationError`
- **Symptom**: `aios ingest-decision` rejects `workspace/current/inbox/gpt_decision.json`.
- **Cause**: ChatGPT included prose outside the JSON block, truncated the JSON, or omitted a required field (`protocol_version`, `message_id`, `run_id`, `based_on_report_id`, `decision`, `summary`).
- **Fix**:
  - AIOS accepts either pure JSON or a single Markdown ```` ```json ... ``` ```` code fence.
  - Ensure `protocol_version` is `"1.0"` and no extra/unknown fields are present (`extra="forbid"`).

### `Decision run_id '...' does not match active run_id '...'`
- **Cause**: The decision was copied from an older run or different workspace.
- **Fix**: Run `python -m aios status` to check the active `run_id` and `last_report_id`, and ensure ChatGPT responds against the latest `gpt_review_packet.md`.

### `Decision based_on_report_id '...' does not match the latest active report` or `already received a Supervisor decision`
- **Cause**: Attempting to ingest a decision for an old report, or applying a second decision (even with a new `message_id`) to a report that was already decided.
- **Fix**: Each report can receive at most one Supervisor decision. Submit a new Execution Report via `python -m aios handoff --report <path>` before requesting a new decision.

### `Decision message_id '...' has already been processed`
- **Cause**: Re-ingesting the same `gpt_decision.json` file twice.
- **Fix**: Generate a new `gpt_review_packet.md` via `handoff` and wait for a new Supervisor decision with a fresh `message_id`.

---

## 3. Evidence & Completion Gate Errors

### `INTEGRITY_MISMATCH` in `gpt_review_packet.md` or `SHA-256 mismatch` on `COMPLETE`
- **Symptom**: `PacketGenerator` marks `INTEGRITY_MISMATCH` and omits evidence content, or `aios ingest-decision` rejects `COMPLETE` with `SHA-256 mismatch`.
- **Cause**: An evidence file was modified or overwritten on disk after `aios evidence add` recorded its SHA-256 hash.
- **Fix**:
  - Never overwrite registered evidence files.
  - Save updated logs to a new filename, register them with `python -m aios evidence add --title "..." --file <new_path>`, and link the new `EV-...` ID using `python -m aios criteria verify <AC-ID> --evidence <EV-ID>`.

### `Cannot COMPLETE run: unverified acceptance criteria` or `no acceptance criteria defined`
- **Cause**: `COMPLETE` requires at least one acceptance criterion in `acceptance_criteria.yaml`, and every criterion must be `verified: true` with at least one valid `evidence_id` whose SHA-256 matches on disk.
- **Fix**:
  ```powershell
  python -m aios evidence list
  python -m aios criteria list
  python -m aios criteria verify AC-01 --evidence EV-XXXXXXXX
  ```

---

## 4. State Recovery (`BLOCKED`, `HUMAN_APPROVAL_REQUIRED`, Crash Recovery)

### Run is in `BLOCKED` or `HUMAN_APPROVAL_REQUIRED`
- **Symptom**: `aios ingest-decision` refuses new decisions because `state.status` is not `AWAITING_REVIEW`.
- **Fix**: Resolve the blocking issue or complete the human approval action, then explicitly resume execution:
  ```powershell
  python -m aios resume --reason "Resolved blocking issue / human approved"
  python -m aios status
  ```
  After resuming (`EXECUTING`), submit a new `READY_FOR_REVIEW` report via `aios handoff` before ingesting the next Supervisor decision.

### Verifying Consistency After an Unexpected Crash
- AIOS commits all state transitions atomically in SQLite (`workspace/current/aios.db`) before mirroring `workspace/current/state.json`.
- Run:
  ```powershell
  python -m aios verify
  python -m aios status
  python -m aios next
  ```
  If `state.json` was missing or stale, `aios verify` reports the discrepancy immediately.
