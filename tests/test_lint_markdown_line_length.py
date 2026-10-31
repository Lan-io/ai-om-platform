"""Regression tests for ``scripts/check_markdown_line_length.py``.

Bug fixed 2026-10-16: the frontmatter scan treated any ``---`` line as a YAML
delimiter, so a leading horizontal rule (the section separators in
``CHANGELOG.md`` / ``PROGRESS.md``) opened a fake frontmatter block and skipped
every line up to the next ``---``, hiding real violations. Frontmatter must
now open with ``---`` on line 1 and close with a matching ``---``.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "check_markdown_line_length.py"

_spec = importlib.util.spec_from_file_location("check_markdown_line_length", str(_SCRIPT))
assert _spec is not None and _spec.loader is not None
checker = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(checker)

_LONG = "x" * 130  # exceeds the repo's 120-column prose limit
_SHORT = "within the limit."


class FrontmatterScanTests(unittest.TestCase):
    """``---`` outside line 1 is a horizontal rule, not a frontmatter fence."""

    def test_horizontal_rule_does_not_skip_body(self) -> None:
        text = f"# Title\n\n---\n\n{_LONG}\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.md"
            path.write_text(text, encoding="utf-8")
            errors = checker.check_file(path, width=120)
        self.assertEqual([f"{path}:5: line length 130 > 120"], errors)

    def test_section_separator_shape_matches_changelog(self) -> None:
        text = (
            "# Changelog\n"
            "\n"
            "Intro paragraph.\n"
            "\n"
            "---\n"
            "\n"
            "## [Unreleased]\n"
            "\n"
            f"- {_LONG}\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "CHANGELOG.md"
            path.write_text(text, encoding="utf-8")
            errors = checker.check_file(path, width=120)
        self.assertEqual([f"{path}:9: line length 132 > 120"], errors)

    def test_unclosed_leading_rule_is_not_frontmatter(self) -> None:
        text = f"---\n{_LONG}\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.md"
            path.write_text(text, encoding="utf-8")
            errors = checker.check_file(path, width=120)
        self.assertEqual([f"{path}:2: line length 130 > 120"], errors)

    def test_real_frontmatter_lines_are_exempt(self) -> None:
        text = (
            "---\n"
            f"name: skill\ndescription: {_LONG}\n"
            "---\n"
            "\n"
            f"# Body\n\n{_LONG}\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "SKILL.md"
            path.write_text(text, encoding="utf-8")
            errors = checker.check_file(path, width=120)
        # The frontmatter line 3 and both delimiters stay exempt; only the
        # long body line (line 8) is flagged.
        self.assertEqual([f"{path}:8: line length 130 > 120"], errors)

    def test_empty_file_has_no_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.md"
            path.write_text("", encoding="utf-8")
            self.assertEqual([], checker.check_file(path, width=120))


class ExemptionTests(unittest.TestCase):
    """Code blocks and tables keep their MD013 exemptions."""

    def test_code_block_and_table_exempt(self) -> None:
        text = (
            "# Doc\n"
            "\n"
            "```text\n"
            f"{_LONG}\n"
            "```\n"
            "\n"
            f"| {_LONG} |\n"
            "\n"
            f"{_LONG}\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.md"
            path.write_text(text, encoding="utf-8")
            errors = checker.check_file(path, width=120)
        self.assertEqual([f"{path}:9: line length 130 > 120"], errors)


class CliTests(unittest.TestCase):
    """The script stays independently runnable with clear exit codes."""

    def test_exit_0_when_clean_and_1_when_over_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "clean.md").write_text(_SHORT + "\n", encoding="utf-8")
            run = subprocess.run(
                [sys.executable, str(_SCRIPT), "--width", "20", str(root)],
                capture_output=True,
                text=True,
                errors="replace",
            )
            self.assertEqual(0, run.returncode)

            (root / "long.md").write_text(_LONG + "\n", encoding="utf-8")
            run = subprocess.run(
                [sys.executable, str(_SCRIPT), "--width", "20", str(root)],
                capture_output=True,
                text=True,
                errors="replace",
            )
            self.assertEqual(1, run.returncode)
            self.assertIn("long.md", run.stderr)
            self.assertIn("line length", run.stderr)


if __name__ == "__main__":
    unittest.main()
