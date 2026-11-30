"""Protocol parsing, extraction, and validation helpers."""

from __future__ import annotations

import json
import re
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from aios.config import SUPPORTED_PROTOCOL_VERSIONS
from aios.core.exceptions import (
    ProtocolValidationError,
    UnsupportedProtocolVersionError,
)
from aios.protocols.decision import DecisionProtocol
from aios.protocols.report import ExecutionReportProtocol
from aios.protocols.task import TaskProtocol

TModel = TypeVar("TModel", bound=BaseModel)

_CODE_FENCE_RE = re.compile(
    r"```(?:json|JSON)?\s*\n(?P<body>.*?)\n```",
    re.DOTALL,
)

_DANGEROUS_COMMAND_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("destructive_rm", re.compile(r"\brm\s+-rf\b", re.IGNORECASE)),
    ("destructive_del", re.compile(r"\bdel\s+/[sqf]+", re.IGNORECASE)),
    ("destructive_rmdir", re.compile(r"\brmdir\s+/s\b", re.IGNORECASE)),
    ("format_disk", re.compile(r"\b(?:format|mkfs)\b", re.IGNORECASE)),
    ("git_force_push", re.compile(r"\bgit\s+push\b.*(?:--force|-f\b)", re.IGNORECASE)),
    ("git_reset_hard", re.compile(r"\bgit\s+reset\s+--hard\b", re.IGNORECASE)),
    ("pipe_to_shell", re.compile(r"\b(?:curl|wget|irm)\b.*\|\s*(?:sh|bash|iex|powershell)", re.IGNORECASE)),
    ("powershell_iex", re.compile(r"\b(?:Invoke-Expression|iex)\b", re.IGNORECASE)),
)


def extract_json_payload(raw_text: str) -> dict[str, Any]:
    """Parse JSON from raw text or a Markdown code fence."""
    stripped = raw_text.strip()
    if not stripped:
        raise ProtocolValidationError("Input payload is empty.")

    candidate = stripped
    if not stripped.startswith("{"):
        match = _CODE_FENCE_RE.search(stripped)
        if match:
            candidate = match.group("body").strip()

    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise ProtocolValidationError(f"Invalid JSON payload: {exc.msg} (line {exc.lineno}, col {exc.colno}).") from exc

    if not isinstance(parsed, dict):
        raise ProtocolValidationError("Protocol payload must be a JSON object.")

    return parsed


def _check_protocol_version(payload: dict[str, Any]) -> None:
    if "protocol_version" not in payload:
        raise UnsupportedProtocolVersionError("Missing required field 'protocol_version'.")
    version = payload.get("protocol_version")
    if not isinstance(version, str) or version not in SUPPORTED_PROTOCOL_VERSIONS:
        raise UnsupportedProtocolVersionError(
            f"Unsupported protocol_version '{version}'. Supported versions: {sorted(SUPPORTED_PROTOCOL_VERSIONS)}."
        )


def _validate_model(raw_text: str, model_cls: type[TModel]) -> TModel:
    payload = extract_json_payload(raw_text)
    _check_protocol_version(payload)
    try:
        return model_cls.model_validate(payload)
    except ValidationError as exc:
        errors = "; ".join(
            f"{'.'.join(str(part) for part in err['loc']) or 'root'}: {err['msg']}"
            for err in exc.errors()
        )
        raise ProtocolValidationError(f"{model_cls.__name__} validation failed: {errors}") from exc


def validate_task(raw_text: str) -> TaskProtocol:
    """Parse and validate a TaskProtocol JSON payload."""
    return _validate_model(raw_text, TaskProtocol)


def validate_execution_report(raw_text: str) -> ExecutionReportProtocol:
    """Parse and validate an ExecutionReportProtocol JSON payload."""
    return _validate_model(raw_text, ExecutionReportProtocol)


def validate_decision(raw_text: str) -> DecisionProtocol:
    """Parse and validate a DecisionProtocol JSON payload (supports Markdown code fences)."""
    return _validate_model(raw_text, DecisionProtocol)


def detect_dangerous_directives(text: str) -> list[str]:
    """Return labels of potentially dangerous shell patterns found in text.

    Used to warn and prevent automatic execution of unsafe instructions.
    """
    if not text:
        return []
    findings: list[str] = []
    for label, pattern in _DANGEROUS_COMMAND_PATTERNS:
        if pattern.search(text):
            findings.append(label)
    return findings
