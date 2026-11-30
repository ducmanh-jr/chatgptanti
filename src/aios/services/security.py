"""Security utilities: secret redaction and sensitive file filtering."""

from __future__ import annotations

import re
from pathlib import Path

SENSITIVE_FILENAME_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^\.env(?:\..+)?$", re.IGNORECASE),
    re.compile(r"\.(?:pem|key|p12|pfx|jks|keystore)$", re.IGNORECASE),
    re.compile(r"^(?:id_rsa|id_ed25519|id_ecdsa|credentials\.json|secrets?\.(?:ya?ml|json))$", re.IGNORECASE),
)

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Private key blocks
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
            re.DOTALL,
        ),
        "[REDACTED:PRIVATE_KEY]",
    ),
    # OpenAI / Anthropic / Stripe-like sk- keys
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "[REDACTED:API_KEY]"),
    # Google API keys
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), "[REDACTED:GOOGLE_API_KEY]"),
    # GitHub tokens
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"), "[REDACTED:GITHUB_TOKEN]"),
    # AWS Access Key ID
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED:AWS_ACCESS_KEY]"),
    # Bearer tokens
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._-]{16,}"), "Bearer [REDACTED:TOKEN]"),
    # Generic key=value or token: value secrets
    (
        re.compile(
            r"(?im)^(\s*(?:api[_-]?key|secret[_-]?key|password|passwd|token|auth[_-]?token|access[_-]?token|private[_-]?key)\s*[:=]\s*)([^\s\"'#]+|\"[^\"]*\"|'[^']*')"
        ),
        r"\1[REDACTED:SECRET]",
    ),
)


def is_sensitive_file(path: str | Path) -> bool:
    """Return True if the file name matches known secret/credential patterns."""
    name = Path(path).name
    return any(pattern.search(name) for pattern in SENSITIVE_FILENAME_PATTERNS)


def redact_secrets(text: str) -> str:
    """Redact API keys, tokens, passwords, and private keys from text."""
    if not text:
        return text
    redacted = text
    for pattern, replacement in _SECRET_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted
