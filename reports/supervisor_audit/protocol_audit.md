# AIOS Protocol Audit (Round 001)

## Audited Source Files
- `src/aios/core/models.py`
- `src/aios/core/state_machine.py`
- `src/aios/core/orchestrator.py`
- `src/aios/protocols/task.py`
- `src/aios/protocols/report.py`
- `src/aios/protocols/decision.py`
- `src/aios/protocols/validator.py`
- `src/aios/services/packet_generator.py`
- `src/aios/services/decision_ingestor.py`

## Audit Questions & Findings

### 1. Does ChatGPT receive sufficient initial goal and current state?
- **Status**: `VERIFIED` (with minor limitation)
- **Evidence**: `PacketGenerator.render_packet()` (`src/aios/services/packet_generator.py`) renders:
  - Section 1: `run_id`, `report_id`, `task_id`, `iteration`, `execution_status`.
  - Section 2: `goal.md` content (redacted).
  - Section 3: `acceptance_criteria.yaml` items with `[x]` / `[ ]` verification status and `evidence_ids`.
  - Section 4: Recent decisions (`decisions[-3:]`).
  - Sections 5-10: Completed items, modified files (sensitive files blocked), test results, evidence references, git diff (redacted), unresolved issues, risks, and questions.
- **Limitation**: `state.status` (e.g., `EVIDENCE_REQUESTED` vs `EXECUTING`) is not printed in Section 1 (only `report.execution_status` is printed), and only the last 3 decisions are included (`decisions[-3:]`).

### 2. Can GPT request Antigravity to add a specific file or evidence?
- **Status**: `VERIFIED`
- **Evidence**: `DecisionProtocol` (`src/aios/protocols/decision.py`) defines `DecisionType.REQUEST_EVIDENCE` and `evidence_requests: list[str]`. `validate_decision_semantics()` raises `ValueError` if `decision == REQUEST_EVIDENCE` and `evidence_requests` is empty. `DecisionIngestor.ingest_raw()` transitions state to `RunStatus.EVIDENCE_REQUESTED` and creates a new `TaskProtocol` with `decision.next_prompt`.
- **Test Evidence**: `tests/test_manual_bridge.py::test_end_to_end_manual_bridge_loop` and `cli_smoke_test.log` (`MSG-SIM-2`).

### 3. Can GPT reject Antigravity's result and request revisions?
- **Status**: `VERIFIED`
- **Evidence**: `DecisionProtocol` includes `rejected_findings: list[str]` and `DecisionType.REVISE_PLAN` (which requires a non-empty `next_prompt`). `DecisionIngestor.ingest_raw()` transitions state to `RunStatus.PLAN_REVISION_REQUIRED` and creates a `TaskProtocol` with `Priority.HIGH`.
- **Test Evidence**: `cli_smoke_test.log` (`MSG-SIM-3`).

### 4. Can Antigravity challenge/rebut an unreasonable technical decision from GPT?
- **Status**: `NOT_VERIFIED` / `PARTIAL`
- **Evidence**: `ExecutionReportProtocol` (`src/aios/protocols/report.py`) provides `assumptions`, `unresolved_issues`, `technical_risks`, `questions_for_supervisor`, and `suggested_next_steps`, which are forwarded to GPT in Section 10 of `gpt_review_packet.md`. However, there is no dedicated `rebuttal` / `objections` field or explicit `DISPUTE` status in `ExecutionStatus`.

### 5. Is each decision guaranteed to be processed at most once?
- **Status**: `VERIFIED`
- **Evidence**: `AIOSRepository.is_message_processed()` queries `processed_messages (message_id TEXT PRIMARY KEY)` in SQLite. `DecisionIngestor.ingest_raw()` raises `DuplicateMessageError` if `is_message_processed(decision.message_id)` is True. `save_decision()` writes to both `decisions` and `processed_messages` atomically within one SQLite transaction.
- **Test Evidence**: `tests/test_duplicate_messages.py::test_duplicate_message_id_rejected` (PASSED).

### 6. Are run_id and based_on_report_id strictly verified?
- **Status**: `VERIFIED`
- **Evidence**: `DecisionIngestor.ingest_raw()` checks `decision.run_id == state.run_id`, `state.last_report_id is not None`, and `decision.based_on_report_id == state.last_report_id`, raising `DecisionRejectedError` otherwise.
- **Test Evidence**: `tests/test_decision_validation.py::test_reject_decision_from_different_run` and `test_reject_decision_for_old_or_unknown_report` (PASSED).

### 7. Could AIOS accept COMPLETE when criteria are not met?
- **Status**: `VERIFIED` (with documented edge case)
- **Evidence**: `DecisionIngestor._enforce_completion_gate()` raises `CompletionCriteriaNotMetError` if any criterion in `acceptance_criteria.yaml` has `verified == False`, or if both `evidence` is empty and `last_report.test_results` has no passing test.
- **Test Evidence**: `tests/test_decision_validation.py::test_reject_complete_when_acceptance_criteria_unverified` (PASSED).
- **Limitation**: If a user initializes a goal with zero acceptance criteria (`criteria == []`), the gate only checks that at least one evidence record or passing test exists. Additionally, marking a criterion `verified=True` currently requires calling `WorkspaceService.mark_criterion_verified()` (no dedicated `aios criteria verify` CLI command yet).

### 8. Can state be recovered after an unexpected process termination?
- **Status**: `VERIFIED`
- **Evidence**: All state mutations (`runs`, `goals`, `tasks`, `reports`, `decisions`, `processed_messages`, `evidence`, `state_transitions`) are committed to SQLite (`workspace/current/aios.db`) and mirrored to `workspace/current/state.json`. `aios status`, `aios next`, `aios history`, and `aios verify` reconstruct full state from SQLite on restart.

### 9. Does the handoff packet provide enough context for GPT in a brand-new conversation?
- **Status**: `VERIFIED` (with minor limitation)
- **Evidence**: `gpt_review_packet.md` is self-contained with Goal, Acceptance Criteria, recent Decisions, Completed Items, Modified Files, Test Results, Evidence References, Git Diff, Issues/Risks/Questions, and a pre-filled `DecisionProtocol` v1.0 JSON template containing the exact `run_id` and `based_on_report_id`.
- **Limitation**: Only the last 3 decisions (`decisions[-3:]`) are included; runs with >3 rounds omit older decisions from the packet.
