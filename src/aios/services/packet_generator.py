"""Generates ChatGPT review packets from Execution Reports and workspace context."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Optional

from aios.config import AIOSConfig, resolve_safe_path
from aios.core.exceptions import (
    DecisionRejectedError,
    ProtocolValidationError,
    StateTransitionError,
)
from aios.core.models import EvidenceRecord, RunStatus, WorkspaceState, utc_now
from aios.core.state_machine import RunStateMachine
from aios.protocols.report import ExecutionReportProtocol, ExecutionStatus
from aios.services.history_manager import HistoryManager
from aios.services.security import is_sensitive_file, redact_secrets
from aios.services.workspace import WorkspaceService
from aios.storage.database import Database
from aios.storage.repositories import AIOSRepository

_TEXT_EVIDENCE_SUFFIXES = frozenset({
    ".log", ".txt", ".md", ".json", ".yaml", ".yml", ".py", ".csv", ".diff", ".patch", ".toml", ".ini"
})
_MAX_INLINE_BYTES = 8192
_MAX_INLINE_LINES = 120


class PacketGenerator:
    """Builds Markdown review packets for the ChatGPT Supervisor."""

    def __init__(self, config: AIOSConfig) -> None:
        self.config = config
        self.repo = AIOSRepository(Database(config.db_path))
        self.workspace = WorkspaceService(config)
        self.history = HistoryManager(config)

    def submit_report_and_generate_packet(
        self,
        report: ExecutionReportProtocol,
        diff_text: Optional[str] = None,
        output_path: Optional[Path] = None,
    ) -> Path:
        """Persist an ExecutionReport, enforce lifecycle rules, and write the review packet."""
        state = self.workspace.ensure_initialized()
        if report.run_id != state.run_id:
            raise ValueError(
                f"Report run_id '{report.run_id}' does not match active run_id '{state.run_id}'."
            )

        existing = self.repo.get_report(report.report_id)
        if existing is not None:
            if existing.model_dump(exclude={"created_at"}) != report.model_dump(exclude={"created_at"}):
                raise ProtocolValidationError(
                    f"Duplicate report_id '{report.report_id}' with altered content is forbidden."
                )
            if self.repo.has_decision_for_report(report.report_id):
                raise DecisionRejectedError(
                    f"Report '{report.report_id}' has already received a Supervisor decision."
                )
        else:
            self.repo.save_report(report)

        if report.execution_status != ExecutionStatus.READY_FOR_REVIEW:
            target_map = {
                ExecutionStatus.IN_PROGRESS: RunStatus.EXECUTING,
                ExecutionStatus.BLOCKED: RunStatus.BLOCKED,
                ExecutionStatus.FAILED: RunStatus.FAILED,
            }
            target_status = target_map[report.execution_status]
            if state.status != target_status:
                transition = RunStateMachine.transition(
                    run_id=state.run_id,
                    from_status=state.status,
                    to_status=target_status,
                    reason=f"Recorded {report.execution_status.value} report {report.report_id}.",
                    triggered_by="executor",
                )
                self.repo.save_transition(transition)
                state.status = target_status
            state.last_report_id = report.report_id
            state.current_task_id = report.task_id
            state.updated_at = utc_now()
            self.repo.update_run(state)
            self.workspace.sync_state_file(state)
            raise StateTransitionError(
                f"Report '{report.report_id}' has execution_status='{report.execution_status.value}'. "
                "Only READY_FOR_REVIEW reports can transition to AWAITING_REVIEW."
            )

        if state.status != RunStatus.AWAITING_REVIEW:
            transition = RunStateMachine.transition(
                run_id=state.run_id,
                from_status=state.status,
                to_status=RunStatus.AWAITING_REVIEW,
                reason=f"Submitted report {report.report_id} for Supervisor review.",
                triggered_by="executor",
            )
            self.repo.save_transition(transition)
            state.status = RunStatus.AWAITING_REVIEW

        state.last_report_id = report.report_id
        state.current_task_id = report.task_id
        state.iteration += 1
        state.updated_at = utc_now()
        self.repo.update_run(state)
        self.workspace.sync_state_file(state)

        packet_path = output_path or self.config.default_packet_file
        packet_path = resolve_safe_path(self.config.workspace_dir, packet_path)
        packet_path.parent.mkdir(parents=True, exist_ok=True)

        content = self.render_packet(state=state, report=report, diff_text=diff_text)
        packet_path.write_text(content, encoding="utf-8")

        self.history.append_event(
            run_id=state.run_id,
            event_type="PACKET_GENERATED",
            payload={
                "report_id": report.report_id,
                "task_id": report.task_id,
                "packet_path": str(packet_path),
            },
        )
        return packet_path

    def render_packet(
        self,
        state: WorkspaceState,
        report: ExecutionReportProtocol,
        diff_text: Optional[str] = None,
    ) -> str:
        """Render the Markdown review packet with inline text evidence and redacted secrets."""
        goal_text = redact_secrets(self.workspace.load_goal_text().strip())
        criteria = self.workspace.load_acceptance_criteria()
        decisions = self.repo.list_decisions(state.run_id)
        evidence_list = self.repo.list_evidence(state.run_id)
        pending_updates = self.repo.list_pending_acceptance_updates(state.run_id)

        safe_files = []
        for fpath in report.modified_files:
            if is_sensitive_file(fpath):
                safe_files.append(f"`{fpath}` [BLOCKED: sensitive file omitted]")
            else:
                safe_files.append(f"`{fpath}`")

        lines: list[str] = [
            "# AIOS SUPERVISOR REVIEW PACKET",
            "",
            "## 1. Run Metadata",
            f"- **run_id**: `{state.run_id}`",
            f"- **state.status**: `{state.status.value}`",
            f"- **report_id**: `{report.report_id}`",
            f"- **task_id**: `{report.task_id}`",
            f"- **iteration**: `{state.iteration}`",
            f"- **execution_status**: `{report.execution_status.value}`",
            "",
            "## 2. Ultimate Goal",
            goal_text or "_No goal text set._",
            "",
            "## 3. Acceptance Criteria",
        ]

        if criteria:
            for item in criteria:
                mark = "x" if item.verified else " "
                ev = f" (evidence: {', '.join(item.evidence_ids)})" if item.evidence_ids else ""
                lines.append(f"- [{mark}] **{item.id}**: {redact_secrets(item.description)}{ev}")
        else:
            lines.append("- _No structured acceptance criteria defined._")

        if pending_updates:
            lines.extend(["", "### Pending Acceptance Criteria Updates (Awaiting Human Approval)"])
            for upd in pending_updates:
                lines.append(
                    f"- From `{upd['decision_message_id']}` [{upd['status']}]: {redact_secrets(upd['update_text'])}"
                )

        lines.extend(["", "## 4. Full Supervisor Decision History"])
        if decisions:
            for idx, dec in enumerate(decisions, start=1):
                lines.append(
                    f"- #{idx} `{dec.message_id}` ({dec.decision.value}, report `{dec.based_on_report_id}`): "
                    f"{redact_secrets(dec.summary)}"
                )
        else:
            lines.append("- _None yet (first review cycle)._")

        lines.extend(["", "## 5. Completed Items"])
        if report.completed_items:
            for item in report.completed_items:
                lines.append(f"- {redact_secrets(item)}")
        else:
            lines.append("- _None listed._")

        lines.extend(["", "## 6. Modified Files"])
        if safe_files:
            for f in safe_files:
                lines.append(f"- {f}")
        else:
            lines.append("- _None._")

        lines.extend(["", "## 7. Test Results"])
        if report.test_results:
            for tr in report.test_results:
                status_str = "PASS" if tr.passed else "FAIL"
                lines.append(
                    f"- [{status_str}] **{redact_secrets(tr.name)}**: {redact_secrets(tr.summary)}"
                )
        else:
            lines.append("- _No test results reported._")

        lines.extend(["", "## 8. Evidence & Inline Content"])
        attachment_manifest: list[str] = []
        if evidence_list:
            for ev in evidence_list:
                lines.append(
                    f"- Registered `{ev.evidence_id}`: {redact_secrets(ev.title)} "
                    f"(`{ev.file_path}`, sha256=`{ev.sha256[:12]}...`)"
                )
                inline_block, manifest_entry = self._format_evidence_content(ev)
                if inline_block:
                    lines.extend(inline_block)
                if manifest_entry:
                    attachment_manifest.append(manifest_entry)
        elif report.evidence_references:
            for ref in report.evidence_references:
                lines.append(f"- Ref: `{redact_secrets(ref)}`")
        else:
            lines.append("- _No evidence attached._")

        if attachment_manifest:
            lines.extend(["", "### Attachment Manifest (Manual Upload Required for Large/Binary Files)"])
            lines.extend(attachment_manifest)

        if report.git_diff_reference or diff_text:
            lines.extend(["", "## 9. Git Diff / Code Changes"])
            if report.git_diff_reference:
                lines.append(f"- Reference: `{redact_secrets(report.git_diff_reference)}`")
            if diff_text:
                lines.extend(["```diff", redact_secrets(diff_text.strip()), "```"])

        lines.extend(["", "## 10. Unresolved Issues, Risks, Rebuttals & Questions"])
        if report.rebuttals:
            lines.append("### Executor Technical Rebuttals")
            for reb in report.rebuttals:
                lines.append(
                    f"- Against `{reb.decision_id}`: {redact_secrets(reb.technical_argument)} | "
                    f"Alternative: {redact_secrets(reb.alternative_proposal)}"
                )
        if report.unresolved_issues:
            lines.append("### Unresolved Issues")
            for issue in report.unresolved_issues:
                lines.append(f"- {redact_secrets(issue)}")
        if report.technical_risks:
            lines.append("### Technical Risks")
            for risk in report.technical_risks:
                lines.append(f"- {redact_secrets(risk)}")
        if report.questions_for_supervisor:
            lines.append("### Questions for Supervisor")
            for q in report.questions_for_supervisor:
                lines.append(f"- {redact_secrets(q)}")
        if not (
            report.rebuttals
            or report.unresolved_issues
            or report.technical_risks
            or report.questions_for_supervisor
        ):
            lines.append("- _None._")

        lines.extend(
            [
                "",
                "---",
                "## 11. Instructions for ChatGPT (Supervisor)",
                "Evaluate the report strictly against the Goal, Acceptance Criteria, Test Results, and Evidence.",
                "Distinguish clearly between what is **proven** vs **unproven**.",
                "Respond ONLY with a valid JSON object matching **AIOS Decision Protocol v1.0**:",
                "",
                "```json",
                "{",
                '  "protocol_version": "1.0",',
                '  "message_id": "<NEW-UUID>",',
                f'  "run_id": "{state.run_id}",',
                f'  "based_on_report_id": "{report.report_id}",',
                '  "decision": "CONTINUE | REQUEST_EVIDENCE | REVISE_PLAN | COMPLETE | BLOCKED | HUMAN_APPROVAL",',
                '  "summary": "Concise independent evaluation",',
                '  "verified_findings": [],',
                '  "rejected_findings": [],',
                '  "evidence_requests": [],',
                '  "next_prompt": "Full actionable instruction for Antigravity",',
                '  "acceptance_updates": [],',
                '  "risks": [],',
                '  "human_action_required": false,',
                '  "human_action_description": null',
                "}",
                "```",
            ]
        )
        return "\n".join(lines) + "\n"

    def _format_evidence_content(self, ev: EvidenceRecord) -> tuple[list[str], Optional[str]]:
        """Stream-verify SHA-256 and embed bounded, redacted text evidence from the same file handle."""
        try:
            resolved = resolve_safe_path(self.config.root_dir, ev.file_path)
        except Exception:
            return [], f"- `{ev.evidence_id}`: `{ev.file_path}` (path outside root)"

        if not resolved.exists() or not resolved.is_file() or is_sensitive_file(resolved):
            return [], f"- `{ev.evidence_id}`: `{ev.file_path}` (missing or restricted)"

        is_text = resolved.suffix.lower() in _TEXT_EVIDENCE_SUFFIXES
        digest = hashlib.sha256()
        preview_buf = bytearray()
        total_size = 0

        with resolved.open("rb") as handle:
            while True:
                chunk = handle.read(65536)
                if not chunk:
                    break
                digest.update(chunk)
                total_size += len(chunk)
                if is_text and len(preview_buf) <= _MAX_INLINE_BYTES:
                    remaining = (_MAX_INLINE_BYTES + 1) - len(preview_buf)
                    preview_buf.extend(chunk[:remaining])

        actual_sha256 = digest.hexdigest()
        if actual_sha256 != ev.sha256:
            msg = (
                f"- **INTEGRITY_MISMATCH**: `{ev.evidence_id}` (`{ev.file_path}`) "
                f"expected sha256=`{ev.sha256[:12]}...`, actual=`{actual_sha256[:12]}...`. Content omitted."
            )
            return [msg], f"- [INTEGRITY_MISMATCH] `{ev.evidence_id}`: `{ev.file_path}`"

        if not is_text:
            return [], f"- `{ev.evidence_id}` ({ev.title}): `{ev.file_path}` ({total_size} bytes, binary, sha256=`{ev.sha256[:12]}...`)"

        decoded = bytes(preview_buf[:_MAX_INLINE_BYTES]).decode("utf-8", errors="replace")
        raw_lines = decoded.splitlines()
        truncated = total_size > _MAX_INLINE_BYTES or len(raw_lines) > _MAX_INLINE_LINES
        excerpt = "\n".join(raw_lines[:_MAX_INLINE_LINES])

        block = [
            "```text",
            redact_secrets(excerpt),
            "```",
        ]
        manifest = None
        if truncated:
            manifest = (
                f"- `{ev.evidence_id}` ({ev.title}): `{ev.file_path}` "
                f"({total_size} bytes, truncated inline — attach full file if needed)"
            )
        return block, manifest
