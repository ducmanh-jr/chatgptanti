# Manual Bridge Guide (MVP Copy/Paste Workflow)

This guide explains how to operate AIOS between **Antigravity** and **ChatGPT Web** without any API keys or browser automation.

## Step 1: Initialize & Set Goal

```powershell
python -m aios init
python -m aios goal set --title "Your Goal" --description "Detailed objective" --criterion "Criterion 1"
```

## Step 2: Antigravity -> ChatGPT (Handoff)

1. Antigravity produces an Execution Report JSON file (following `schemas/execution_report.schema.json`).
2. Run:
   ```powershell
   python -m aios handoff --report path\to\execution_report.json
   ```
3. Open `workspace\current\outbox\gpt_review_packet.md`.
4. Copy the entire file content and paste it into ChatGPT Web.

## Step 3: ChatGPT -> Antigravity (Ingest Decision)

1. ChatGPT replies with a JSON block matching **Decision Protocol v1.0** (raw JSON or inside a ```` ```json ```` Markdown fence).
2. Save ChatGPT's response into `workspace\current\inbox\gpt_decision.json`.
3. Run:
   ```powershell
   python -m aios ingest-decision --file workspace\current\inbox\gpt_decision.json
   ```
4. View the validated next instruction for Antigravity:
   ```powershell
   python -m aios next
   ```

## Step 4: Handling Special Decisions

- **`REQUEST_EVIDENCE`**: Attach the requested artifact via `python -m aios evidence add --title "..." --file workspace\current\evidence\...`, generate a new Execution Report referencing it, and run `aios handoff` again.
- **`COMPLETE`**: AIOS will only accept `COMPLETE` if all criteria in `acceptance_criteria.yaml` are marked `verified: true` and evidence/passing tests exist.
- **`BLOCKED` / `HUMAN_APPROVAL`**: Execution pauses cleanly. Review `aios status` and `aios next` before taking manual action.

## Recovery After Interruption

If your terminal closes or Windows restarts mid-loop:
1. Run `python -m aios status` to see the exact `run_id`, `status`, `last_report_id`, and `last_decision_id` from SQLite.
2. Run `python -m aios verify` to confirm SQLite and `state.json` are consistent.
3. Run `python -m aios next` to retrieve the latest validated prompt and resume seamlessly.
