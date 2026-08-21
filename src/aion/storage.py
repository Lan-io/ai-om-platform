"""Write raw text and structured JSON under conventions paths.

JSON (and raw) are written to a same-directory temp file then ``os.replace``
so a killed process cannot leave a truncated target for the daily report.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def _atomic_write_text(path: Path, text: str) -> Path:
    """Write UTF-8 text via same-dir ``*.tmp`` then ``os.replace``."""
    ensure_dir(path.parent)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=str(path.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return path


def write_raw(path: Path, content: str) -> Path:
    return _atomic_write_text(path, content if content is not None else "")


def write_json(path: Path, data: Any, *, indent: int = 2) -> Path:
    payload = json.dumps(data, ensure_ascii=False, indent=indent) + "\n"
    return _atomic_write_text(path, payload)
