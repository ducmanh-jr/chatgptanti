# AIOS Communication Protocol (v1.0)

All communication between Orchestrator, Executor (Antigravity), and Supervisor (ChatGPT) uses strict, versioned JSON schemas stored in `schemas/`.

## 1. Task Protocol (`schemas/task.schema.json`)

Assigned by Orchestrator/Supervisor to the Executor.
- Required: `protocol_version` (`"1.0"`), `task_id`, `run_id`, `objective`, `task_description`.
- Optional: `parent_task_id`, `priority` (`LOW|MEDIUM|HIGH|CRITICAL`), `constraints`, `acceptance_criteria`, `expected_outputs`, `dependencies`.

## 2. Execution Report Protocol (`schemas/execution_report.schema.json`)

Produced by the Executor when requesting review or reporting progress.
- Required: `protocol_version` (`"1.0"`), `report_id`, `run_id`, `task_id`, `execution_status` (`IN_PROGRESS|READY_FOR_REVIEW|BLOCKED|FAILED`).
- **Rule**: `READY_FOR_REVIEW` requires at least one entry in `evidence_references` or `test_results`. The Executor cannot self-declare `COMPLETE`.

## 3. Decision Protocol (`schemas/decision.schema.json`)

Produced by the Supervisor (ChatGPT). Supports raw JSON or JSON inside a Markdown ```` ```json ```` code fence.
- Required: `protocol_version` (`"1.0"`), `message_id`, `run_id`, `based_on_report_id`, `decision`, `summary`.
- Valid decisions: `CONTINUE`, `REQUEST_EVIDENCE`, `REVISE_PLAN`, `COMPLETE`, `BLOCKED`, `HUMAN_APPROVAL`.
- **Validation Rules**:
  1. `run_id` must match the active run.
  2. `based_on_report_id` must match `state.last_report_id`.
  3. `message_id` must not have been processed previously (`processed_messages` table).
  4. `COMPLETE` is rejected unless all acceptance criteria are verified and evidence/passing tests exist.
