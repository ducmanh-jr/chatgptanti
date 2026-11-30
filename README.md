# AIOS – Autonomous Intelligence Orchestration System

**AIOS** is a local-first orchestration system for Windows 11 that coordinates **Antigravity 2.0 (Executor)** and **ChatGPT (Supervisor)** through versioned, validated communication protocols, a deterministic state machine, and a shared SQLite + filesystem workspace.

## Key Features (MVP)

- **Local-First**: Runs on Windows 11 with Python 3.10+, SQLite, and Git — no Docker, Redis, or cloud server required.
- **Strict Versioned Protocols (v1.0)**:
  - `TaskProtocol` (`schemas/task.schema.json`)
  - `ExecutionReportProtocol` (`schemas/execution_report.schema.json`)
  - `DecisionProtocol` (`schemas/decision.schema.json`)
- **Manual Bridge for ChatGPT Web**: Generates copy-paste-ready `workspace/current/outbox/gpt_review_packet.md` and ingests `workspace/current/inbox/gpt_decision.json` (supporting both raw JSON and Markdown code fences).
- **Guardrails & Traceability**:
  - Rejects decisions from mismatched `run_id`, stale `based_on_report_id`, or duplicate `message_id`.
  - Blocks `COMPLETE` unless acceptance criteria and evidence are verified.
  - Redacts API keys, tokens, and private keys from review packets; blocks path traversal and never auto-executes shell commands from Supervisor responses.
- **Automation-Ready**: Clean `SupervisorAdapter`, `ExecutorAdapter`, and `MessageTransport` interfaces allow upgrading to OpenAI Responses API and Antigravity SDK/CLI without rewriting core logic.

## Windows 11 Installation

```powershell
# 1. Clone or open the AIOS directory
cd C:\Users\Admin\Downloads\chatgptanti

# 2. (Recommended) Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install AIOS in editable mode with dev dependencies
python -m pip install -e .[dev]
```

Once installed, run the CLI directly using `python -m aios` or `aios` (no `PYTHONPATH` required):

```powershell
python -m aios --help
aios --help
```

## Quickstart

```powershell
# 1. Initialize workspace
python -m aios init

# 2. Set the ultimate goal and acceptance criteria
python -m aios goal set `
  --title "Stabilize Multi-Agent RAG" `
  --description "Fix chunking bugs, add tests, and verify zero regressions." `
  --criterion "Unit and integration tests pass"

# 3. Generate review packet from an Execution Report
python -m aios handoff --report examples/sample_execution_report.json

# 4. Copy workspace/current/outbox/gpt_review_packet.md to ChatGPT Web,
#    then save ChatGPT's JSON reply to workspace/current/inbox/gpt_decision.json.

# 5. Ingest and validate ChatGPT's decision
python -m aios ingest-decision --file workspace/current/inbox/gpt_decision.json

# 6. View next instruction for Antigravity
python -m aios next

# 7. Check status, history, evidence, and consistency
python -m aios status
python -m aios history
python -m aios evidence list
python -m aios verify
```

## Documentation

- [Architecture](docs/architecture.md)
- [Communication Protocol](docs/communication_protocol.md)
- [Manual Bridge Guide (Copy/Paste & Recovery)](docs/manual_bridge_guide.md)
- [State Machine](docs/state_machine.md)
- [Troubleshooting Guide](docs/troubleshooting.md)
- [Future Automation](docs/future_automation.md)

## Running Tests

```powershell
pytest -v
```
