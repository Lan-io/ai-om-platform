"""Lint the maintained Markdown files with pymarkdown.

Targets are the git-tracked ``*.md`` files minus the paths listed in
``.markdownlintignore``, the same ignore file the editor's markdownlint uses, so
the editor and this command agree on what is checked. Rules come from
``.pymarkdown.json`` (kept in line with ``.markdownlint.json``).

Usage (repo root): ``.venv/Scripts/python.exe scripts/lint_markdown.py``
Exit code: 0 clean, 1 findings, 2 setup error.
"""

from __future__ import annotations

import fnmatch
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IGNORE_FILE = ".markdownlintignore"
CONFIG_FILE = ".pymarkdown.json"


def load_ignore_patterns(root: Path) -> list[str]:
    path = root / IGNORE_FILE
    if not path.exists():
        return []
    patterns: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            patterns.append(line.replace("\\", "/"))
    return patterns


def is_ignored(rel_path: str, patterns: list[str]) -> bool:
    """Directory patterns (``dir/``) match at any depth; others are globs on the path."""
    rel_path = rel_path.replace("\\", "/")
    for pattern in patterns:
        if pattern.endswith("/"):
            if f"/{pattern}" in f"/{rel_path}":
                return True
        elif fnmatch.fnmatch(rel_path, pattern):
            return True
    return False


def tracked_markdown(root: Path) -> list[str]:
    proc = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.md"],
        cwd=root,
        capture_output=True,
        check=True,
    )
    return [p for p in proc.stdout.decode("utf-8").split("\0") if p]


def select_targets(files: list[str], patterns: list[str]) -> list[str]:
    return sorted(f for f in files if not is_ignored(f, patterns))


def main() -> int:
    try:
        files = tracked_markdown(ROOT)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"[error] cannot list tracked files: {exc}", file=sys.stderr)
        return 2
    targets = select_targets(files, load_ignore_patterns(ROOT))
    if not targets:
        print("[error] no Markdown files selected", file=sys.stderr)
        return 2
    # pymarkdown only auto-loads a file named ".pymarkdown"; pass ours explicitly.
    cmd = [sys.executable, "-m", "pymarkdown", "--config", CONFIG_FILE, "scan", *targets]
    proc = subprocess.run(cmd, cwd=ROOT)
    if proc.returncode == 0:
        print(f"[ok] markdown lint passed ({len(targets)} files)")
        return 0
    # pymarkdown exits 1 for findings and other codes for its own errors.
    return 1 if proc.returncode == 1 else 2


if __name__ == "__main__":
    sys.exit(main())
