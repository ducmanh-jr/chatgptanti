"""Abstract interfaces for Executor, Supervisor, and MessageTransport."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Optional

from aios.core.models import RunStatus
from aios.protocols.decision import DecisionProtocol
from aios.protocols.report import ExecutionReportProtocol
from aios.protocols.task import TaskProtocol


class SupervisorAdapter(ABC):
    """Abstract interface for communicating with the Supervisor AI (e.g. ChatGPT)."""

    @abstractmethod
    def submit_review(
        self,
        report: ExecutionReportProtocol,
        diff_text: Optional[str] = None,
    ) -> str:
        """Send an execution report for review and return a reference/packet location."""

    @abstractmethod
    def receive_decision(self, source: Optional[Path] = None) -> DecisionProtocol:
        """Receive and validate a structured DecisionProtocol from the Supervisor."""


class ExecutorAdapter(ABC):
    """Abstract interface for communicating with the Executor AI (e.g. Antigravity)."""

    @abstractmethod
    def submit_task(self, task: TaskProtocol) -> str:
        """Dispatch a TaskProtocol to the Executor and return a task/session handle."""

    @abstractmethod
    def get_execution_status(self, task_id: str) -> RunStatus:
        """Query the current execution status for a task."""

    @abstractmethod
    def receive_execution_report(self, source: Optional[Path] = None) -> ExecutionReportProtocol:
        """Collect and validate an ExecutionReportProtocol from the Executor."""

    @abstractmethod
    def stop_execution(self, task_id: str, reason: str) -> None:
        """Request graceful termination of an active task."""


class MessageTransport(ABC):
    """Abstract transport layer for exchanging protocol messages between agents."""

    @abstractmethod
    def send(self, channel: str, payload: str) -> str:
        """Send a payload on a channel and return a message/delivery identifier."""

    @abstractmethod
    def receive(self, channel: str) -> Optional[str]:
        """Receive the next available payload from a channel, if any."""

    @abstractmethod
    def acknowledge(self, channel: str, message_id: str) -> None:
        """Acknowledge processing of a message_id."""
