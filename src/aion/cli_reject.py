"""Shared device-CLI reject phrases for collect vs session paging disable.

Collect treats a short body matching these phrases as command failure (ok=false).
Paging disable uses a *superset* of tokens: a harmless ``invalid`` from the
wrong vendor's ``screen-length`` command must only skip that attempt, never
abort the SSH session.
"""

from __future__ import annotations

import re

# Conservative: do not use generic "error" (appears in running-config).
# Bare "invalid" is *not* here — too broad for collect (see paging extras).
CLI_REJECT_PHRASES: tuple[str, ...] = (
    "unrecognized command",
    "unknown command",
    "wrong parameter",
    "incomplete command found",
    "ambiguous command",
    "invalid input",
    "invalid command",
    "too many parameters",
)

CLI_REJECTED_RE = re.compile(
    "|".join(re.escape(p) for p in CLI_REJECT_PHRASES),
    re.IGNORECASE,
)

# Session-local paging disable only. Broader than collect so Huawei/H3C
# variants can each fail and fall through; More handling remains the backup.
PAGING_DISABLE_EXTRA_TOKENS: tuple[str, ...] = (
    "unrecognized",
    "unknown command",
    "incomplete",
    "invalid",
    "wrong parameter",
    "ambiguous",
    "% error",
    "未知命令",
    "不完整",
    "错误",
)

# Real show/display dumps can mention reject phrases in descriptions.
CLI_REJECT_BODY_MAX = 800


def cli_rejected_message(output: str) -> str | None:
    """Return a short error if output is a CLI reject, else None."""
    if not output:
        return None
    sample = output.strip()
    if len(sample) > CLI_REJECT_BODY_MAX:
        return None
    if CLI_REJECTED_RE.search(sample):
        for ln in sample.splitlines():
            text = ln.strip()
            if CLI_REJECTED_RE.search(text):
                return text[:200]
        return "CLI rejected command"
    return None


def paging_disable_rejected(output: str) -> bool:
    """True when a paging-disable attempt was refused; caller tries the next.

    Must not be treated as a session-killing error. Includes bare ``invalid``.
    """
    lower = (output or "").lower()
    if not lower.strip():
        return False
    if any(phrase in lower for phrase in CLI_REJECT_PHRASES):
        return True
    return any(token in lower for token in PAGING_DISABLE_EXTRA_TOKENS)
