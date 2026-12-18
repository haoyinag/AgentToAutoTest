"""Simple regex-based secret redaction for execution logs and evidence."""

from __future__ import annotations

import re

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9\-._~+/]+=*"), r"\1[REDACTED]"),
    (
        re.compile(r'(?i)((?:api[_-]?key|secret|token|password|passwd|pwd)\s*[:=]\s*["\']?)([^\s"\',;]+)'),
        r"\1[REDACTED]",
    ),
    (re.compile(r"\b(sk-[A-Za-z0-9]{16,})\b"), "[REDACTED_API_KEY]"),
]


def redact_secrets(text: str) -> str:
    """Redact common credential patterns from text before persisting evidence."""
    result = text
    for pattern, replacement in _PATTERNS:
        result = pattern.sub(replacement, result)
    return result
