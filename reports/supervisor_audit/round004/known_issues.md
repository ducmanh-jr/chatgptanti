# AIOS Known Issues & Provenance Notes (Round 004)

1. **Historical `INTEGRITY_MISMATCH` on Round 003 `EV-A9B84D6E` (`round003/verify.log`)**:
   - Preserved intentionally for audit provenance. In Round 003, `round003/verify.log` was registered before `handoff` (`reports=2, evidence=4`) and overwritten after `handoff` (`reports=3, evidence=8`).
   - **Resolution in Round 004**: All Round 004 evidence logs were finalized before `aios evidence add` and never overwritten; `verify_final_round4.log` was created as a separate immutable file and is NOT used to verify `AC-01`..`AC-06` via `EV-A9B84D6E`.
2. **Global Python `pip check` conflicts**:
   - Host global Python has 4 pre-existing unrelated package conflicts (`roboflow`, `pdfplumber`, `paddlepaddle`).
   - Verified in a clean virtual environment (`ac01_clean_venv_cli.log`) that `python -m pip install -e .[dev]` and `python -m pip check` both exit with code `0`.
3. **Typer / Click DeprecationWarnings**:
   - `pytest` emits 2 upstream `DeprecationWarning`s from `typer/__init__.py` (`click.utils.get_binary_stream` / `get_text_stream`); 0 test failures.
4. **Future Automation Adapters (`NOT_IMPLEMENTED` by design)**:
   - `OpenAISupervisorAdapter` and `AntigravityExecutorAdapter` remain extension points for post-MVP automation.
