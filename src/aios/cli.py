"""CLI interface for AIOS (Autonomous Intelligence Orchestration System)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from aios.config import AIOSConfig, resolve_safe_path
from aios.core.exceptions import AIOSError
from aios.core.orchestrator import Orchestrator
from aios.protocols.validator import validate_execution_report

app = typer.Typer(
    name="aios",
    help="AIOS - Autonomous Intelligence Orchestration System (Local-first MVP).",
    no_args_is_help=True,
)
goal_app = typer.Typer(help="Manage the ultimate goal and acceptance criteria.")
evidence_app = typer.Typer(help="Manage technical evidence artifacts.")
criteria_app = typer.Typer(help="List and verify acceptance criteria.")
app.add_typer(goal_app, name="goal")
app.add_typer(evidence_app, name="evidence")
app.add_typer(criteria_app, name="criteria")

console = Console()


def _orchestrator(root: Optional[Path] = None) -> Orchestrator:
    return Orchestrator(AIOSConfig.from_root(root))


def _fail(message: str) -> None:
    console.print(f"[bold red]Error:[/bold red] {message}")
    raise typer.Exit(code=1)


@app.command()
def init(
    new_run: bool = typer.Option(False, "--new-run", help="Start a fresh run_id even if workspace exists."),
    root: Optional[Path] = typer.Option(None, "--root", hidden=True),
) -> None:
    """Initialize the local AIOS workspace and SQLite database."""
    try:
        orch = _orchestrator(root)
        state = orch.init(force_new_run=new_run)
        console.print(
            Panel(
                f"Run ID: [bold]{state.run_id}[/bold]\n"
                f"Status: [cyan]{state.status.value}[/cyan]\n"
                f"Workspace: {orch.config.workspace_dir}",
                title="AIOS Workspace Initialized",
            )
        )
    except AIOSError as exc:
        _fail(str(exc))


@goal_app.command("set")
def goal_set(
    title: str = typer.Option(..., "--title", "-t", help="Short title for the ultimate goal."),
    description: str = typer.Option(..., "--description", "-d", help="Detailed goal description."),
    criterion: list[str] = typer.Option([], "--criterion", "-c", help="Acceptance criterion (repeatable)."),
    root: Optional[Path] = typer.Option(None, "--root", hidden=True),
) -> None:
    """Set the ultimate goal and acceptance criteria for the active run."""
    try:
        orch = _orchestrator(root)
        state = orch.set_goal(title=title, description=description, criteria=criterion or None)
        console.print(
            f"[green]Goal set[/green] for run [bold]{state.run_id}[/bold] "
            f"(status: [cyan]{state.status.value}[/cyan], task: {state.current_task_id})."
        )
    except AIOSError as exc:
        _fail(str(exc))


@app.command()
def status(
    root: Optional[Path] = typer.Option(None, "--root", hidden=True),
) -> None:
    """Display current run progress, state, and acceptance criteria."""
    try:
        orch = _orchestrator(root)
        state = orch.get_status()
        criteria = orch.workspace.load_acceptance_criteria()
        verified_count = sum(1 for c in criteria if c.verified)

        table = Table(title=f"AIOS Status - {state.run_id}")
        table.add_column("Field", style="bold")
        table.add_column("Value")
        table.add_row("Status", state.status.value)
        table.add_row("Iteration", str(state.iteration))
        table.add_row("Goal", state.goal_title or "(not set)")
        table.add_row("Current Task", state.current_task_id or "-")
        table.add_row("Last Report", state.last_report_id or "-")
        table.add_row("Last Decision", state.last_decision_id or "-")
        table.add_row("Acceptance Criteria", f"{verified_count}/{len(criteria)} verified")
        console.print(table)
    except AIOSError as exc:
        _fail(str(exc))


@app.command()
def handoff(
    report_file: Path = typer.Option(
        ...,
        "--report",
        "-r",
        help="Path to Execution Report JSON file inside the workspace.",
    ),
    diff_file: Optional[Path] = typer.Option(
        None,
        "--diff",
        "-d",
        help="Optional path to a git diff file inside the workspace.",
    ),
    root: Optional[Path] = typer.Option(None, "--root", hidden=True),
) -> None:
    """Validate an Execution Report and generate gpt_review_packet.md for ChatGPT."""
    try:
        orch = _orchestrator(root)
        orch.workspace.ensure_initialized()
        safe_report_path = resolve_safe_path(orch.config.root_dir, report_file)
        if not safe_report_path.exists():
            _fail(f"Report file not found: {safe_report_path}")
        report = validate_execution_report(safe_report_path.read_text(encoding="utf-8"))

        diff_text: Optional[str] = None
        if diff_file is not None:
            safe_diff_path = resolve_safe_path(orch.config.root_dir, diff_file)
            if not safe_diff_path.exists():
                _fail(f"Diff file not found: {safe_diff_path}")
            diff_text = safe_diff_path.read_text(encoding="utf-8")

        packet_path = orch.handoff(report=report, diff_text=diff_text)
        console.print(
            Panel(
                f"Review packet created at:\n[bold]{packet_path}[/bold]\n\n"
                "Next step: Copy the contents of this file into ChatGPT Web, "
                "then save ChatGPT's JSON response to:\n"
                f"[cyan]{orch.config.default_decision_file}[/cyan]",
                title="Handoff Ready",
            )
        )
    except (AIOSError, ValueError) as exc:
        _fail(str(exc))


@app.command("ingest-decision")
def ingest_decision(
    file: Optional[Path] = typer.Option(
        None,
        "--file",
        "-f",
        help="Path to ChatGPT Decision JSON file (defaults to workspace/current/inbox/gpt_decision.json).",
    ),
    root: Optional[Path] = typer.Option(None, "--root", hidden=True),
) -> None:
    """Ingest and validate a Supervisor Decision JSON payload."""
    try:
        orch = _orchestrator(root)
        target = file or orch.config.default_decision_file
        result = orch.ingest_decision_file(target)

        if result.security_warnings:
            console.print(
                f"[bold yellow]Security Warning:[/bold yellow] Potentially dangerous directives detected "
                f"({', '.join(result.security_warnings)}). AIOS will NOT auto-execute them."
            )

        console.print(
            Panel(
                f"Decision: [bold]{result.decision.decision.value}[/bold]\n"
                f"New Status: [cyan]{result.state.status.value}[/cyan]\n"
                f"Summary: {result.decision.summary}\n"
                f"Next Task: {result.state.current_task_id or '-'}",
                title="Decision Ingested",
            )
        )
    except (AIOSError, FileNotFoundError) as exc:
        _fail(str(exc))


@app.command("next")
def show_next(
    root: Optional[Path] = typer.Option(None, "--root", hidden=True),
) -> None:
    """Display the next actionable instruction for Antigravity (Executor)."""
    try:
        orch = _orchestrator(root)
        state = orch.get_status()
        console.print(
            Panel(
                f"Run ID: [bold]{state.run_id}[/bold]\n"
                f"Status: [cyan]{state.status.value}[/cyan]\n"
                f"Task ID: {state.current_task_id or '-'}\n\n"
                f"{state.next_prompt or '_No pending prompt._'}",
                title="Next Instruction for Antigravity",
            )
        )
    except AIOSError as exc:
        _fail(str(exc))


@app.command()
def history(
    root: Optional[Path] = typer.Option(None, "--root", hidden=True),
) -> None:
    """Show exchange history (reports, decisions, state transitions) for the active run."""
    try:
        orch = _orchestrator(root)
        state = orch.get_status()
        timeline = orch.history_manager.get_run_timeline(state.run_id)

        table = Table(title=f"AIOS History - {state.run_id}")
        table.add_column("Type", style="bold")
        table.add_column("ID")
        table.add_column("Summary / Status")
        table.add_column("Timestamp")

        for rep in timeline["reports"]:
            table.add_row("REPORT", rep.report_id, rep.execution_status.value, rep.created_at.isoformat())
        for dec in timeline["decisions"]:
            table.add_row(
                "DECISION",
                dec.message_id,
                f"{dec.decision.value} (on {dec.based_on_report_id})",
                dec.created_at.isoformat(),
            )
        for tr in timeline["transitions"]:
            table.add_row(
                "TRANSITION",
                f"{tr.from_status.value}->{tr.to_status.value}",
                tr.reason,
                tr.created_at.isoformat(),
            )
        console.print(table)
    except AIOSError as exc:
        _fail(str(exc))


@evidence_app.command("list")
def evidence_list(
    root: Optional[Path] = typer.Option(None, "--root", hidden=True),
) -> None:
    """List all registered evidence artifacts for the active run."""
    try:
        orch = _orchestrator(root)
        state = orch.get_status()
        records = orch.evidence_manager.list_evidence(state.run_id)
        table = Table(title=f"Evidence - {state.run_id}")
        table.add_column("Evidence ID", style="bold")
        table.add_column("Title")
        table.add_column("File")
        table.add_column("SHA-256")
        for rec in records:
            table.add_row(rec.evidence_id, rec.title, rec.file_path, rec.sha256[:12])
        console.print(table)
    except AIOSError as exc:
        _fail(str(exc))


@evidence_app.command("add")
def evidence_add(
    title: str = typer.Option(..., "--title", "-t", help="Short title for the evidence."),
    file: Path = typer.Option(..., "--file", "-f", help="Path to evidence file inside workspace."),
    report_id: Optional[str] = typer.Option(None, "--report-id", help="Associated report ID."),
    root: Optional[Path] = typer.Option(None, "--root", hidden=True),
) -> None:
    """Register an evidence artifact in the active run."""
    try:
        orch = _orchestrator(root)
        state = orch.get_status()
        rec = orch.evidence_manager.register_evidence(
            run_id=state.run_id,
            title=title,
            file_path=file,
            task_id=state.current_task_id,
            report_id=report_id or state.last_report_id,
        )
        console.print(f"[green]Evidence registered:[/green] {rec.evidence_id} ({rec.file_path})")
    except (AIOSError, FileNotFoundError) as exc:
        _fail(str(exc))


@criteria_app.command("list")
def criteria_list(
    root: Optional[Path] = typer.Option(None, "--root", hidden=True),
) -> None:
    """List acceptance criteria and their verification status."""
    try:
        orch = _orchestrator(root)
        state = orch.get_status()
        criteria = orch.workspace.load_acceptance_criteria()
        table = Table(title=f"Acceptance Criteria - {state.run_id}")
        table.add_column("ID", style="bold")
        table.add_column("Verified")
        table.add_column("Evidence IDs")
        table.add_column("Description")
        for item in criteria:
            table.add_row(
                item.id,
                "YES" if item.verified else "NO",
                ", ".join(item.evidence_ids) or "-",
                item.description,
            )
        console.print(table)
    except AIOSError as exc:
        _fail(str(exc))


@criteria_app.command("verify")
def criteria_verify(
    criterion_id: str = typer.Argument(..., help="Acceptance criterion ID (e.g. AC-01)."),
    evidence: str = typer.Option(..., "--evidence", "-e", help="Registered evidence ID (e.g. EV-1234ABCD)."),
    notes: Optional[str] = typer.Option(None, "--notes", "-n", help="Optional verification notes."),
    root: Optional[Path] = typer.Option(None, "--root", hidden=True),
) -> None:
    """Verify an acceptance criterion and link a validated evidence artifact."""
    try:
        orch = _orchestrator(root)
        orch.workspace.mark_criterion_verified(criterion_id, evidence_id=evidence, notes=notes)
        console.print(f"[green]Verified[/green] {criterion_id} with evidence {evidence}.")
    except (AIOSError, ValueError) as exc:
        _fail(str(exc))


@app.command()
def resume(
    reason: str = typer.Option("Manual operator resume", "--reason", "-r", help="Reason for resuming."),
    root: Optional[Path] = typer.Option(None, "--root", hidden=True),
) -> None:
    """Resume a run from BLOCKED or HUMAN_APPROVAL_REQUIRED back to EXECUTING."""
    try:
        orch = _orchestrator(root)
        state = orch.workspace.resume_run(reason=reason)
        console.print(
            f"[green]Run resumed[/green]: {state.run_id} is now [cyan]{state.status.value}[/cyan]."
        )
    except AIOSError as exc:
        _fail(str(exc))


@app.command()
def verify(
    root: Optional[Path] = typer.Option(None, "--root", hidden=True),
) -> None:
    """Verify consistency of SQLite state, state.json, reports, and decisions."""
    try:
        orch = _orchestrator(root)
        summary = orch.verify_consistency()
        if not summary.ok:
            for issue in summary.issues:
                console.print(f"[red]- {issue}[/red]")
            raise typer.Exit(code=1)
        console.print(
            f"[green]Verification passed[/green] for run [bold]{summary.run_id}[/bold] "
            f"(tasks={summary.tasks_count}, reports={summary.reports_count}, "
            f"decisions={summary.decisions_count}, evidence={summary.evidence_count})."
        )
    except AIOSError as exc:
        _fail(str(exc))


if __name__ == "__main__":
    app()
