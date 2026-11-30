# Future Automation Readiness (Phase 5)

AIOS is designed so that replacing the manual copy/paste bridge with full API automation requires **zero changes** to `aios.protocols`, `aios.core.state_machine`, or `aios.storage`.

## 1. Supervisor Automation (`OpenAISupervisorAdapter`)

`src/aios/adapters/openai_supervisor.py` implements `SupervisorAdapter`:
- **`submit_review()`** will send the redacted review context to the **OpenAI Responses API** (`client.responses.parse(..., text_format=DecisionProtocol)`), guaranteeing 100% JSON Schema compliance with `DecisionProtocol` v1.0.
- **`receive_decision()`** will return the parsed `DecisionProtocol` and pass it directly into `DecisionIngestor.ingest_raw()`, preserving all `run_id`, `based_on_report_id`, `message_id`, and `COMPLETE` gate checks.

## 2. Executor Automation (`AntigravityExecutorAdapter`)

`src/aios/adapters/antigravity_executor.py` implements `ExecutorAdapter`:
- **`submit_task()`** will dispatch `TaskProtocol` payloads using the official **`google-antigravity` Python SDK** (`Agent`, `LocalAgentConfig`, `CapabilitiesConfig`) or verified **`agy` CLI** commands.
- **`receive_execution_report()`** will collect structured `ExecutionReportProtocol` outputs from the agent session.

## 3. Swapping Adapters

`Orchestrator.__init__` accepts `supervisor: SupervisorAdapter` and `executor: ExecutorAdapter` via dependency injection, allowing seamless transition from `ManualSupervisorAdapter` / `ManualExecutorAdapter` to automated adapters.
