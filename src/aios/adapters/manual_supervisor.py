"""Manual Supervisor Adapter for copy/paste ChatGPT Web workflow (MVP)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from aios.adapters.base import SupervisorAdapter
from aios.config import AIOSConfig
from aios.protocols.decision import DecisionProtocol
from aios.protocols.report import ExecutionReportProtocol
from aios.services.decision_ingestor import DecisionIngestor
from aios.services.packet_generator import PacketGenerator


class ManualSupervisorAdapter(SupervisorAdapter):
    """File-based manual bridge between AIOS and ChatGPT Web."""

    def __init__(self, config: AIOSConfig) -> None:
        self.config = config
        self.packet_generator = PacketGenerator(config)
        self.decision_ingestor = DecisionIngestor(config)

    def submit_review(
        self,
        report: ExecutionReportProtocol,
        diff_text: Optional[str] = None,
    ) -> str:
        """Generate `gpt_review_packet.md` in outbox for manual copy/paste to ChatGPT."""
        packet_path = self.packet_generator.submit_report_and_generate_packet(
            report=report,
            diff_text=diff_text,
        )
        return str(packet_path)

    def receive_decision(self, source: Optional[Path] = None) -> DecisionProtocol:
        """Read and ingest `gpt_decision.json` (or specified path) from inbox."""
        target = source or self.config.default_decision_file
        result = self.decision_ingestor.ingest_file(target)
        return result.decision
