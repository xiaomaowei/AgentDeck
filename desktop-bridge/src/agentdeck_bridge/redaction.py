"""Redaction helper to redact sensitive values from command previews."""

from __future__ import annotations

import re
from typing import Any

REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # 1. PowerShell $env:*KEY / *TOKEN / *SECRET / *PASSWORD / *PASSWD /
    #    *APIKEY / *API_KEY assignment
    (
        re.compile(
            r"(\$env:[\w]*(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD|APIKEY|API_KEY)[\w]*\s*=\s*)"
            r'(?:"[^"]*"|\'[^\']*\'|[^\s;&|]+)',
            re.IGNORECASE,
        ),
        r"\1<redacted>",
    ),
    # 2. CLI options: --token, --api-key, --api_key, --apikey, --password,
    #    --passwd, --secret, --authorization
    (
        re.compile(
            r"(--(?:token|api-key|api_key|apikey|password|passwd|secret|authorization))"
            r'\s*(=|\s+)\s*(?:"[^"]*"|\'[^\']*\'|[^\s;&|]+)',
            re.IGNORECASE,
        ),
        r"\1\2<redacted>",
    ),
    # 3. Bearer header/token: Bearer <token>
    #    Stop at quote chars so trailing shell-argument quotes are preserved.
    (
        re.compile(
            r'\b(Bearer\s+)(?:"[^"]*"|\'[^\']*\'|[^\s;&|"\' ]+)',
            re.IGNORECASE,
        ),
        r"\1<redacted>",
    ),
    # 4. Common Key-Value / Header assignments: password=val, api_key: "val",
    #    token=val, authorization: val
    #    Negative lookahead (?!Bearer\b) prevents double-redacting "Authorization: Bearer <token>"
    #    which is already handled by pattern 3 above.
    (
        re.compile(
            r"\b((?:password|passwd|api_key|api-key|apikey|token|secret|authorization))\b"
            r'(\s*[:=]\s*)(?:"[^"]*"|\'[^\']*\'|(?!Bearer\b)[^\s;&|"\']+)',
            re.IGNORECASE,
        ),
        r"\1\2<redacted>",
    ),
)


def redact_command(command: Any) -> str:
    """Extract, flatten, and redact sensitive tokens from command input."""
    if command is None:
        return ""

    if isinstance(command, list):
        text = " ".join(str(item) for item in command)
    elif isinstance(command, str):
        text = command
    else:
        text = str(command)

    flattened = " ".join(text.split())
    if not flattened:
        return ""

    redacted = flattened
    for pattern, replacement in REDACTION_PATTERNS:
        redacted = pattern.sub(replacement, redacted)

    return redacted
