# AIOS Known Issues & Limitations (Round 001)

1. **Missing CLI command to verify acceptance criteria**:
   - `WorkspaceService.mark_criterion_verified()` exists in Python, but there is no `aios criteria verify <AC-ID>` CLI command yet. Users/executors must either call the Python service or update `acceptance_criteria.yaml` before `COMPLETE` can pass the completion gate.
2. **Zero-criteria edge case in `_enforce_completion_gate()`**:
   - If a run is created with zero acceptance criteria (`--criterion` omitted), `_enforce_completion_gate()` allows `COMPLETE` as long as at least one evidence record or passing test result exists.
3. **Packet decision history truncation**:
   - `PacketGenerator.render_packet()` includes only the last 3 decisions (`decisions[-3:]`), and Section 1 prints `report.execution_status` rather than `state.status`.
4. **No dedicated rebuttal field in `ExecutionReportProtocol`**:
   - Antigravity can challenge GPT's decision using `technical_risks`, `unresolved_issues`, and `questions_for_supervisor`, but there is no dedicated `objections` / `rebuttal` field.
5. **Pytest `PytestCollectionWarning` on `TestResult`**:
   - `aios.protocols.report.TestResult` starts with `Test`, causing pytest to emit a harmless `PytestCollectionWarning` when imported in test files.
6. **Future automation adapters**:
   - `OpenAISupervisorAdapter` and `AntigravityExecutorAdapter` are intentional extension points (`NotImplementedError`) and are not implemented in MVP by design.
