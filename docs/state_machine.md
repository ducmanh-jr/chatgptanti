# AIOS State Machine

Managed by `aios.core.state_machine.RunStateMachine`. Every transition is validated and logged to the `state_transitions` SQLite table.

## States (`RunStatus`)

- `INITIALIZED`: Workspace created, awaiting goal.
- `EXECUTING`: Executor is working on the active task.
- `AWAITING_REVIEW`: Execution Report submitted; awaiting Supervisor decision.
- `EVIDENCE_REQUESTED`: Supervisor requested additional evidence (`REQUEST_EVIDENCE`).
- `PLAN_REVISION_REQUIRED`: Supervisor requested plan revision (`REVISE_PLAN`).
- `BLOCKED`: Blocked by technical/external obstacle.
- `HUMAN_APPROVAL_REQUIRED`: Paused for explicit user approval.
- `COMPLETED`: Terminal state; only reachable via Supervisor `COMPLETE` after criteria and evidence checks pass.
- `FAILED`: Execution failed; can be recovered to `EXECUTING`.

## Decision -> State Mapping

| Supervisor Decision | Target `RunStatus` |
|---|---|
| `CONTINUE` | `EXECUTING` |
| `REQUEST_EVIDENCE` | `EVIDENCE_REQUESTED` |
| `REVISE_PLAN` | `PLAN_REVISION_REQUIRED` |
| `COMPLETE` | `COMPLETED` |
| `BLOCKED` | `BLOCKED` |
| `HUMAN_APPROVAL` | `HUMAN_APPROVAL_REQUIRED` |
