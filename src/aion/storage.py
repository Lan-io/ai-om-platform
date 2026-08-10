"""Write raw text and structured JSON under conventions paths."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_raw(path: Path, content: str) -> Path:
    ensure_dir(path.parent)
    path.write_text(content if content is not None else "", encoding="utf-8", newline="\n")
    return path


def write_json(path: Path, data: Any, *, indent: int = 2) -> Path:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=indent)
        fh.write("\n")
    return path
