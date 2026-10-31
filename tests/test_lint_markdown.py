"""Tests for ``scripts/lint_markdown.py`` target selection."""

from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_SCRIPT = _ROOT / "scripts" / "lint_markdown.py"
_spec = importlib.util.spec_from_file_location("lint_markdown", str(_SCRIPT))
assert _spec is not None and _spec.loader is not None
lint_markdown = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lint_markdown)


class TestIgnorePatterns(unittest.TestCase):
    def test_directory_pattern_matches_at_any_depth(self) -> None:
        patterns = ["droid-wiki/", "docs/archive/", "node_modules/"]
        self.assertTrue(lint_markdown.is_ignored("droid-wiki/overview/architecture.md", patterns))
        self.assertTrue(lint_markdown.is_ignored("docs/archive/progress-phase6.md", patterns))
        self.assertTrue(lint_markdown.is_ignored("frontend/node_modules/x/README.md", patterns))

    def test_directory_pattern_does_not_match_prefix_of_name(self) -> None:
        patterns = ["docs/archive/"]
        self.assertFalse(lint_markdown.is_ignored("docs/archive-notes.md", patterns))
        self.assertFalse(lint_markdown.is_ignored("docs/reporting.md", patterns))

    def test_glob_pattern(self) -> None:
        self.assertTrue(lint_markdown.is_ignored("notes/draft.md", ["*/draft.md"]))
        self.assertFalse(lint_markdown.is_ignored("AGENTS.md", ["*/draft.md"]))

    def test_windows_separators(self) -> None:
        self.assertTrue(lint_markdown.is_ignored("docs\\archive\\x.md", ["docs/archive/"]))

    def test_load_skips_comments_and_blanks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".markdownlintignore").write_text("# note\n\ndroid-wiki/\n", encoding="utf-8")
            self.assertEqual(lint_markdown.load_ignore_patterns(root), ["droid-wiki/"])

    def test_missing_ignore_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(lint_markdown.load_ignore_patterns(Path(tmp)), [])


class TestRepoSelection(unittest.TestCase):
    def test_repo_ignore_file_excludes_generated_and_archived_docs(self) -> None:
        patterns = lint_markdown.load_ignore_patterns(_ROOT)
        files = [
            "AGENTS.md",
            "CHANGELOG.md",
            "docs/reporting.md",
            "docs/archive/progress-phase6.md",
            "droid-wiki/index.md",
            "tests/fixtures/h3c_s10506_standard/PROBE_RESULTS.md",
            "资料库/manual.md",
        ]
        self.assertEqual(
            lint_markdown.select_targets(files, patterns),
            ["AGENTS.md", "CHANGELOG.md", "docs/reporting.md"],
        )


if __name__ == "__main__":
    unittest.main()
