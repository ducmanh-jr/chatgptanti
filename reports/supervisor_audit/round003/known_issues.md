# AIOS Known Issues & Status (Round 003)

1. **Acceptance Criteria Verification**:
   - All 6 official acceptance criteria (`AC-01` to `AC-06`) have been defined on active run `RUN-20261130-052558-AF9A9C` and intentionally remain `verified: false` (`0/6 verified`) pending independent GPT Supervisor review.
2. **Global Python Environment (`pip check`)**:
   - `aios` and its runtime/dev dependencies (`pydantic`, `PyYAML`, `typer`, `rich`, `pytest`) have zero dependency conflicts.
   - Pre-existing unrelated packages in the host global Python (`roboflow 1.3.8`, `pdfplumber 0.11.10`, `paddlepaddle 2.6.2`) report version mismatches under `pip check`; left untouched per instructions not to break the global environment.
3. **Future Automation Adapters (`NOT_IMPLEMENTED` by design)**:
   - `OpenAISupervisorAdapter` and `AntigravityExecutorAdapter` remain unimplemented extension points until Round 004.
