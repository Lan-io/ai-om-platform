"""Fail if markdown prose exceeds max line length (matches .markdownlint.json MD013 scope)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def iter_markdown_paths(paths: list[Path]) -> list[Path]:
    out: list[Path] = []
    for path in paths:
        if path.is_dir():
            out.extend(sorted(path.rglob("*.md")))
        elif path.suffix.lower() == ".md":
            out.append(path)
    return out


def check_file(path: Path, width: int) -> list[str]:
    errors: list[str] = []
    in_fm = False
    fm_done = False
    in_code = False
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = line.strip()
        if not fm_done:
            if stripped == "---":
                in_fm = not in_fm
                if not in_fm:
                    fm_done = True
                continue
            if in_fm:
                continue
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code or stripped.startswith("|"):
            continue
        if len(line) > width:
            errors.append(f"{path}:{lineno}: line length {len(line)} > {width}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--width", type=int, default=120)
    args = parser.parse_args()
    all_errors: list[str] = []
    for path in iter_markdown_paths(args.paths):
        if path.name == "SKILL.md" and (".agents" in path.parts or ".cursor" in path.parts):
            continue
        all_errors.extend(check_file(path, args.width))
    for err in all_errors:
        print(err, file=sys.stderr)
    return 1 if all_errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
