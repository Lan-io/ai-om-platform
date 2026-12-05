"""Retention cleanup: dry-run, defaults, settings override, protect today / .gitkeep."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.cleanup import (  # noqa: E402
    DEFAULT_RETENTION_DAYS,
    collect_expired,
    is_expired,
    main,
    resolve_retention,
)


REF = date(2026, 8, 19)


def _touch(path: Path, text: str = "x\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _layout(root: Path) -> None:
    (root / "raw").mkdir()
    (root / "raw" / ".gitkeep").write_text("", encoding="utf-8")
    (root / "raw" / "not-a-date").mkdir()
    _touch(root / "raw" / "2026-06-01" / "dev-01" / "show.txt")
    _touch(root / "raw" / "2026-08-10" / "dev-01" / "show.txt")
    _touch(root / "raw" / "2026-08-19" / "dev-01" / "show.txt")
    _touch(root / "data" / "2026-04-01" / "dev-01" / "identity.json", "{}\n")
    _touch(root / "data" / "2026-08-01" / "dev-01" / "identity.json", "{}\n")
    (root / "data" / ".gitkeep").write_text("", encoding="utf-8")
    _touch(root / "backups" / "2025-01-01" / "dev-01.cfg")
    _touch(root / "backups" / "2026-08-18" / "dev-01.cfg")
    (root / "logs").mkdir()
    (root / "logs" / ".gitkeep").write_text("", encoding="utf-8")
    (root / "logs" / "basic-all-2026-04-01.log").write_text("old\n", encoding="utf-8")
    (root / "logs" / "basic-all-2026-08-18.log").write_text("new\n", encoding="utf-8")
    (root / "logs" / "notes.txt").write_text("no-date\n", encoding="utf-8")
    _touch(root / "reports" / "2024-01-01" / "analysis.json", "{}\n")
    _touch(root / "reports" / "2026-08-18" / "analysis.json", "{}\n")
    (root / "reports" / ".gitkeep").write_text("", encoding="utf-8")


class TestRetentionRules(unittest.TestCase):
    def test_today_never_expires_even_if_retain_zero(self) -> None:
        self.assertFalse(is_expired(REF, REF, 0))
        self.assertTrue(is_expired(date(2026, 8, 18), REF, 0))
        self.assertFalse(is_expired(date(2026, 8, 18), REF, 2))
        self.assertTrue(is_expired(date(2026, 8, 18), REF, 1))

    def test_resolve_defaults_and_override(self) -> None:
        self.assertEqual(resolve_retention(None), DEFAULT_RETENTION_DAYS)
        self.assertEqual(resolve_retention({}), DEFAULT_RETENTION_DAYS)
        merged = resolve_retention({"retention": {"raw_days": 7}})
        self.assertEqual(merged["raw"], 7)
        self.assertEqual(merged["data"], DEFAULT_RETENTION_DAYS["data"])

    def test_invalid_retention_raises(self) -> None:
        with self.assertRaises(Exception):
            resolve_retention({"retention": {"raw_days": -1}})
        with self.assertRaises(Exception):
            resolve_retention({"retention": "nope"})


class TestCleanupCli(unittest.TestCase):
    def test_dry_run_lists_only_expired_and_deletes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _layout(root)
            code = main(
                ["--root", str(root), "--date-ref", "2026-08-19", "--dry-run"]
            )
            self.assertEqual(code, 0)
            self.assertTrue((root / "raw" / "2026-06-01" / "dev-01" / "show.txt").is_file())
            self.assertTrue((root / "raw" / ".gitkeep").is_file())
            expired = collect_expired(
                root, date_ref=REF, retention=dict(DEFAULT_RETENTION_DAYS)
            )
            rels = {p.path.relative_to(root).as_posix() for p in expired}
            self.assertIn("raw/2026-06-01", rels)
            self.assertNotIn("raw/2026-08-10", rels)
            self.assertNotIn("raw/2026-08-19", rels)
            self.assertIn("data/2026-04-01", rels)
            self.assertNotIn("data/2026-08-01", rels)
            self.assertIn("backups/2025-01-01", rels)
            self.assertNotIn("backups/2026-08-18", rels)
            self.assertIn("logs/basic-all-2026-04-01.log", rels)
            self.assertNotIn("logs/basic-all-2026-08-18.log", rels)
            self.assertIn("reports/2024-01-01", rels)
            self.assertNotIn("reports/2026-08-18", rels)

    def test_delete_removes_expired_keeps_gitkeep_and_fresh(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _layout(root)
            code = main(["--root", str(root), "--date-ref", "2026-08-19"])
            self.assertEqual(code, 0)
            self.assertFalse((root / "raw" / "2026-06-01").exists())
            self.assertTrue((root / "raw" / "2026-08-10").is_dir())
            self.assertTrue((root / "raw" / "2026-08-19").is_dir())
            self.assertTrue((root / "raw" / ".gitkeep").is_file())
            self.assertTrue((root / "raw" / "not-a-date").is_dir())
            self.assertFalse((root / "data" / "2026-04-01").exists())
            self.assertTrue((root / "data" / "2026-08-01").is_dir())
            self.assertTrue((root / "data" / ".gitkeep").is_file())
            self.assertFalse((root / "backups" / "2025-01-01").exists())
            self.assertTrue((root / "backups" / "2026-08-18").is_dir())
            self.assertFalse((root / "logs" / "basic-all-2026-04-01.log").exists())
            self.assertTrue((root / "logs" / "basic-all-2026-08-18.log").is_file())
            self.assertTrue((root / "logs" / "notes.txt").is_file())
            self.assertTrue((root / "logs" / ".gitkeep").is_file())
            self.assertFalse((root / "reports" / "2024-01-01").exists())
            self.assertTrue((root / "reports" / "2026-08-18").is_dir())
            self.assertTrue((root / "reports" / ".gitkeep").is_file())

    def test_settings_override_raw_days(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _layout(root)
            cfg = root / "settings.yaml"
            cfg.write_text("retention:\n  raw_days: 5\n", encoding="utf-8")
            # age(2026-08-10)=9 >= 5 → delete; 2026-08-19 protected
            code = main(
                [
                    "--root",
                    str(root),
                    "--config",
                    str(cfg),
                    "--date-ref",
                    "2026-08-19",
                ]
            )
            self.assertEqual(code, 0)
            self.assertFalse((root / "raw" / "2026-08-10").exists())
            self.assertTrue((root / "raw" / "2026-08-19").is_dir())
            # data still uses default 90 → 2026-08-01 kept
            self.assertTrue((root / "data" / "2026-08-01").is_dir())

    def test_no_settings_uses_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _layout(root)
            code = main(["--root", str(root), "--date-ref", "2026-08-19"])
            self.assertEqual(code, 0)
            # raw default 30: 2026-08-10 age 9 kept
            self.assertTrue((root / "raw" / "2026-08-10").is_dir())

    def test_invalid_date_ref_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code = main(["--root", tmp, "--date-ref", "2026/08/19"])
            self.assertEqual(code, 2)

    def test_future_date_ref_exits_2_and_deletes_nothing(self) -> None:
        """LAN-172: a mistyped future --date-ref would age today's data past retention."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _layout(root)
            future = date.fromordinal(date.today().toordinal() + 1).isoformat()
            self.assertEqual(main(["--root", str(root), "--date-ref", future]), 2)
            self.assertTrue((root / "raw" / "2026-06-01").is_dir())

    def test_one_undeletable_path_does_not_stop_the_run(self) -> None:
        """LAN-172: an OSError on one path aborted the loop; now it is reported and the rest go."""
        import shutil as _shutil
        from unittest.mock import patch

        real_rmtree = _shutil.rmtree

        def flaky(path: object, *args: object, **kwargs: object) -> None:
            if Path(str(path)).name == "2026-06-01":
                raise PermissionError("in use")
            real_rmtree(path)  # type: ignore[arg-type]

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _layout(root)
            with patch("aion.cleanup.shutil.rmtree", side_effect=flaky):
                code = main(["--root", str(root), "--date-ref", "2026-08-19"])
            self.assertEqual(code, 1)
            self.assertTrue((root / "raw" / "2026-06-01").is_dir())
            self.assertFalse((root / "data" / "2026-04-01").exists())
            self.assertFalse((root / "reports" / "2024-01-01").exists())

    def test_missing_root_exits_2(self) -> None:
        code = main(["--root", str(Path(tempfile.gettempdir()) / "no-such-aion-root")])
        self.assertEqual(code, 2)

    def test_bad_retention_config_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.mkdir(exist_ok=True)
            cfg = root / "settings.yaml"
            cfg.write_text("retention:\n  raw_days: -3\n", encoding="utf-8")
            code = main(
                ["--root", str(root), "--config", str(cfg), "--date-ref", "2026-08-19"]
            )
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
