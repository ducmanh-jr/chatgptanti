"""Generates ChatGPT review packets from Execution Reports and workspace context."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from aios.config import AIOSConfig, resolve_safe_path
from aios.core.exceptions import SecurityViolationError
from aios.core.models import RunStatus, WorkspaceState, utc_now
from aios.core.state_machine import RunStateMachine
from aios.protocols.report import ExecutionReportProtocol
from aios.services.history_manager import HistoryManager
from aios.services.security import is_sensitive_file, redact_secrets
from aios.services.workspace import WorkspaceService
from aios.storage.database import Database
from aios.storage.repositories import AIOSRepository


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
        """Persist an ExecutionReport, transition state to AWAITING_REVIEW, and write the packet."""
        state = self.workspace.ensure_initialized()
        if report.run_id != state.run_id:
            raise ValueError(
                f"Report run_id '{report.run_id}' does not match active run_id '{state.run_id}'."
            )

        if self.repo.get_report(report.report_id) is None:
            self.repo.save_report(report)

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
        """Render the Markdown review packet with all secrets redacted."""
        goal_text = redact_secrets(self.workspace.load_goal_text().strip())
        criteria = self.workspace.load_acceptance_criteria()
        decisions = self.repo.list_decisions(state.run_id)
        evidence_list = self.repo.list_evidence(state.run_id)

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

        lines.extend(["", "## 4. Recent Supervisor Decisions"])
        if decisions:
            for dec in decisions[-3:]:
                lines.append(
                    f"- `{dec.message_id}` ({dec.decision.value}, report `{dec.based_on_report_id}`): "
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

        lines.extend(["", "## 8. Evidence References"])
        if report.evidence_references or evidence_list:
            for ref in report.evidence_references:
                lines.append(f"- Ref: `{redact_secrets(ref)}`")
            for ev in evidence_list:
                lines.append(f"- Registered `{ev.evidence_id}`: {redact_secrets(ev.title)} (`{ev.file_path}`, sha256=`{ev.sha256[:12]}...`)")
        else:
            lines.append("- _No evidence attached._")

        if report.git_diff_reference or diff_text:
            lines.extend(["", "## 9. Git Diff / Code Changes"])
            if report.git_diff_reference:
                lines.append(f"- Reference: `{redact_secrets(report.git_diff_reference)}`")
            if diff_text:
                lines.extend(["```diff", redact_secrets(diff_text.strip()), "```"])

        lines.extend(["", "## 10. Unresolved Issues, Risks & Questions"])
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
        if not (report.unresolved_issues or report.technical_risks or report.questions_for_supervisor):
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
