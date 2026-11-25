"""Compare today's device .cfg with the previous backup day.

Statuses: 有备份 / 缺当日 / 与上次相同 / 有变更.
Short summaries only — never store a full unified diff.
Does not change backup-missing risk scores.

Comparison ignores dump noise: inline timestamps, standalone ``!`` / blank
lines, and obvious banner / ciphertext re-encoding. Semantic command
add/remove still counts as changed.
"""

from __future__ import annotations

import difflib
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from aion.paths import backups_device_file

STATUS_MISSING = "missing_today"
STATUS_PRESENT = "present"
STATUS_UNCHANGED = "unchanged"
STATUS_CHANGED = "changed"
STATUS_NA = "not_applicable"

STATUS_LABELS = {
    STATUS_MISSING: "缺当日",
    STATUS_PRESENT: "有备份",
    STATUS_UNCHANGED: "与上次相同",
    STATUS_CHANGED: "有变更",
    STATUS_NA: "—",
}

_SUMMARY_MAX = 80
_SNIPPET_MAX = 40

# Snippet text placed in analysis.json, the daily report, registration.xlsx and the
# cockpit. A line that may carry a credential is replaced whole. Counts and the
# changed/unchanged decision are untouched (``normalize_backup_text`` is separate).
SENSITIVE_SNIPPET_PLACEHOLDER = "敏感配置行已隐藏"
_SENSITIVE_LINE_RE = re.compile(
    r"(?i)(?:community|password|passwd|secret|pre-shared|\bkey\b|-key\b|\bsimple\b)"
)
_SUMMARY_SNIPPET_RE = re.compile(
    r"(较 \d{4}-\d{2}-\d{2}：\+\d+/-\d+ 行；)([^<\"\n]*)"
)

_MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
_WEEKDAY = r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)(?![a-zA-Z])"

# Wall-clock tokens only. Do not match MAC-style colon groups (lookahead).
_TIMESTAMP_RE = re.compile(
    rf"""
    (?:
        \d{{4}}-\d{{2}}-\d{{2}}[ T]\d{{2}}:\d{{2}}:\d{{2}}(?:\.\d+)?(?:Z|[+-]\d{{2}}:?\d{{2}})?
      | \d{{4}}/\d{{2}}/\d{{2}}[ T]\d{{2}}:\d{{2}}:\d{{2}}(?:\.\d+)?
      | \d{{4}}-\d{{2}}-\d{{2}}
      | \d{{4}}/\d{{2}}/\d{{2}}
      | {_MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}(?:\s+\d{{2}}:\d{{2}}:\d{{2}})?
      | \d{{1,2}}\s+{_MONTH}\s+\d{{4}}(?:\s+\d{{2}}:\d{{2}}:\d{{2}})?
      | {_WEEKDAY}
      | \b(?:CST|UTC|GMT|HKT)\b
      | (?<![0-9A-Fa-f:])(?:[01]?\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?(?![0-9A-Fa-f:])
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)

_HUAWEI_CIPHER_RE = re.compile(r"%\^%#.*?%\^%#")
# DPtech re-encrypts one %@%@ token. The token may contain $1$ / $8$ slices.
# Mask it whole, before the dollar rule, or only the inner slice is replaced.
_DPTECH_CIPHER_RE = re.compile(r"%@%@\S+")
_DOLLAR_CIPHER_RE = re.compile(r"\$(?:c|h|[0-9])\$\S+")
_KEYWORD_CIPHER_RE = re.compile(
    r"(?i)(\b(?:irreversible-)?cipher\b|\bencrypted(?:-password)?\b)(\s+)(\S+)"
)
_PASSWORD_TYPE_RE = re.compile(r"(?i)(\bpassword\s+[0-9]\s+)(\S+)")
_BANNER_CMD_RE = re.compile(
    r"(?i)^\s*(?:header\s+(?:login|shell|information|motd)\b|banner\s+\S+|motd\s+\S+)"
)
_PREAMBLE_RE = re.compile(
    r"(?i)^\s*(?:Building configuration\.\.\.|Current configuration:)\s*$"
)
_BANG_ONLY_RE = re.compile(r"^!+$")
_WS_RE = re.compile(r"[ \t]{2,}")


def _strip_timestamps(line: str) -> str:
    lead_m = re.match(r"[ \t]*", line)
    indent = lead_m.group(0) if lead_m else ""
    body = _TIMESTAMP_RE.sub(" ", line[len(indent) :])
    body = _WS_RE.sub(" ", body).strip()
    if not body:
        return ""
    return indent + body


def _normalize_cipher(line: str) -> str:
    line = _DPTECH_CIPHER_RE.sub("<CIPHER>", line)
    line = _HUAWEI_CIPHER_RE.sub("<CIPHER>", line)
    line = _DOLLAR_CIPHER_RE.sub("<CIPHER>", line)
    line = _KEYWORD_CIPHER_RE.sub(r"\1\2<CIPHER>", line)
    line = _PASSWORD_TYPE_RE.sub(r"\1<CIPHER>", line)
    return line


def normalize_backup_text(text: str) -> str:
    """Canonical form for equality: drop clock/banner/cipher dump noise."""
    kept: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").splitlines():
        line = raw.rstrip(" \t")
        if _BANNER_CMD_RE.match(line) or _PREAMBLE_RE.match(line):
            continue
        # Mask ciphertext before timestamp stripping. A DPtech %@%@ blob can
        # contain a weekday or a clock token; stripping first splits the blob
        # and the two encodings no longer compare equal.
        line = _normalize_cipher(line)
        line = _strip_timestamps(line)
        stripped = line.strip()
        if not stripped or _BANG_ONLY_RE.match(stripped):
            continue
        kept.append(line)
    if not kept:
        return ""
    return "\n".join(kept) + "\n"


def _parse_day_dir(name: str) -> date | None:
    try:
        return datetime.strptime(name, "%Y-%m-%d").date()
    except ValueError:
        return None


def list_backup_dates_before(root: Path, before: date) -> list[date]:
    """ISO date dirs under backups/ strictly older than ``before``, newest first."""
    base = root / "backups"
    if not base.is_dir():
        return []
    found: list[date] = []
    try:
        names = [p.name for p in base.iterdir() if p.is_dir()]
    except OSError:
        return []
    for name in names:
        parsed = _parse_day_dir(name)
        if parsed is not None and parsed < before:
            found.append(parsed)
    found.sort(reverse=True)
    return found


def _cfg_nonempty(path: Path) -> bool:
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def _read_cfg_text(path: Path) -> str | None:
    if not _cfg_nonempty(path):
        return None
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    text = raw.decode("utf-8", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def find_previous_cfg(
    device_id: str,
    *,
    root: Path,
    dated_dirs: list[date],
) -> tuple[date, Path] | None:
    """First older backup day that has a non-empty ``<id>.cfg``."""
    for prev in dated_dirs:
        path = backups_device_file(device_id, prev, root)
        if _cfg_nonempty(path):
            return prev, path
    return None


def _clip(text: str, limit: int) -> str:
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1] + "…"


def redact_snippet(line: str) -> str:
    """Return ``line``, or a neutral placeholder if it may carry a secret."""
    if _SENSITIVE_LINE_RE.search(line):
        return SENSITIVE_SNIPPET_PLACEHOLDER
    return line


def redact_change_summary(text: str) -> str:
    """Redact the snippet part of every ``较 …：+a/-r 行；<snippet>`` in ``text``.

    Used on stored summaries (and rendered HTML) produced before snippet redaction.
    """
    if not text or "较 " not in text:
        return text
    return _SUMMARY_SNIPPET_RE.sub(
        lambda m: m.group(1)
        + (
            SENSITIVE_SNIPPET_PLACEHOLDER
            if _SENSITIVE_LINE_RE.search(m.group(2))
            else m.group(2)
        ),
        text,
    )


def short_change_summary(prev_text: str, curr_text: str, prev_day: date) -> str:
    prev_lines = prev_text.splitlines()
    curr_lines = curr_text.splitlines()
    added = 0
    removed = 0
    snippet = ""
    matcher = difflib.SequenceMatcher(a=prev_lines, b=curr_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag in ("replace", "delete"):
            removed += i2 - i1
        if tag in ("replace", "insert"):
            added += j2 - j1
        if snippet:
            # Keep the first changed block; later blocks must not overwrite it.
            continue
        if tag in ("replace", "insert") and j1 < len(curr_lines):
            snippet = curr_lines[j1]
        elif i1 < len(prev_lines):
            snippet = prev_lines[i1]
    parts = [f"较 {prev_day.isoformat()}：+{added}/-{removed} 行"]
    if snippet.strip():
        parts.append(_clip(redact_snippet(snippet), _SNIPPET_MAX))
    return _clip("；".join(parts), _SUMMARY_MAX)


def assess_device(
    record: Any,
    *,
    day: date,
    root: Path,
    dated_dirs: list[date],
) -> None:
    """Fill ``backup_status`` / previous date / short summary on ``record``."""
    record.backup_previous_date = None
    record.backup_change_summary = ""
    if not record.backup_applicable:
        record.backup_status = STATUS_NA
        return
    if not record.backup_present:
        record.backup_status = STATUS_MISSING
        return

    today_path = backups_device_file(record.device_id, day, root)
    today_text = _read_cfg_text(today_path)
    if today_text is None:
        record.backup_status = STATUS_PRESENT
        return

    previous = find_previous_cfg(record.device_id, root=root, dated_dirs=dated_dirs)
    if previous is None:
        record.backup_status = STATUS_PRESENT
        return
    prev_day, prev_path = previous
    record.backup_previous_date = prev_day.isoformat()
    prev_text = _read_cfg_text(prev_path)
    if prev_text is None:
        record.backup_status = STATUS_PRESENT
        record.backup_previous_date = None
        return
    if prev_text == today_text:
        record.backup_status = STATUS_UNCHANGED
        return
    prev_norm = normalize_backup_text(prev_text)
    today_norm = normalize_backup_text(today_text)
    if prev_norm == today_norm:
        record.backup_status = STATUS_UNCHANGED
        return
    record.backup_status = STATUS_CHANGED
    record.backup_change_summary = short_change_summary(
        prev_norm, today_norm, prev_day
    )


def apply_backup_continuity(
    devices: list[Any], *, day: date, root: Path
) -> None:
    dated_dirs = list_backup_dates_before(root, day)
    for record in devices:
        assess_device(record, day=day, root=root, dated_dirs=dated_dirs)


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status or "—")
