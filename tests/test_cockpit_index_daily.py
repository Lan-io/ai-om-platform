"""LAN-70: registration daily wrapper rebuilds cockpit index. No SSH, no --all."""

from __future__ import annotations

from pathlib import Path
import unittest

_ROOT = Path(__file__).resolve().parents[1]
_PS1 = _ROOT / "scripts" / "run_registration_daily.ps1"
_COCKPIT_PS1 = _ROOT / "scripts" / "run_cockpit_api.ps1"
_REG_OPS = _ROOT / "docs" / "ops-windows-registration-schedule.md"
_COCKPIT_OPS = _ROOT / "docs" / "ops-windows-cockpit.md"
_CONVENTIONS = _ROOT / "docs" / "conventions.md"


class TestRegistrationDailyRebuildsIndex(unittest.TestCase):
    def test_wrapper_generates_then_rebuilds_without_scheduler(self) -> None:
        text = _PS1.read_text(encoding="utf-8")
        self.assertTrue(_PS1.is_file())
        self.assertIn("generate_registration.py", text)
        self.assertIn("rebuild_cockpit_index.py", text)
        self.assertIn("$PSScriptRoot", text)
        self.assertIn(r".venv\Scripts\python.exe", text)
        self.assertIn("registration-", text)
        self.assertIn(".log", text)
        self.assertIn("$RegCode -eq 2", text)
        self.assertIn("skip rebuild_cockpit_index", text)
        self.assertIn("generation not run", text)
        self.assertIn("$RebuildCode -gt $Code", text)
        self.assertLess(
            text.index("generate_registration.py"),
            text.index("rebuild_cockpit_index.py"),
        )
        self.assertNotIn("Register-ScheduledTask", text)
        self.assertNotIn("serve_cockpit_api.py", text)
        self.assertNotIn("run_cockpit.py", text)
        self.assertNotIn("0.0.0.0", text)
        self.assertNotIn("8765", text)
        self.assertNotIn("8766", text)
        self.assertNotIn("--all-days", text)
        self.assertNotIn("collect.py", text)
        self.assertNotIn("npm ", text)

    def test_manual_cockpit_wrapper_still_does_not_register(self) -> None:
        text = _COCKPIT_PS1.read_text(encoding="utf-8")
        self.assertNotIn("Register-ScheduledTask", text)
        self.assertIn("LAN-70", text)


class TestIndexDailyDocs(unittest.TestCase):
    def test_registration_ops_rebuilds_after_xlsx_same_task(self) -> None:
        text = _REG_OPS.read_text(encoding="utf-8")
        self.assertTrue(_REG_OPS.is_file())
        self.assertIn("rebuild_cockpit_index.py", text)
        self.assertIn("generate_registration.py", text)
        self.assertIn("04:15", text)
        self.assertIn("登记表之后", text)
        self.assertIn("不新增第五个", text)
        self.assertIn("exit 2", text)
        self.assertIn("较重", text)
        self.assertIn("logs/registration-YYYY-MM-DD.log", text)
        self.assertIn("不启 8766", text)
        self.assertNotIn("D:\\ai-om-platform", text)

    def test_cockpit_ops_points_rebuild_to_registration_batch(self) -> None:
        text = _COCKPIT_OPS.read_text(encoding="utf-8")
        self.assertIn("rebuild_cockpit_index.py", text)
        self.assertIn("04:15", text)
        self.assertIn("run_registration_daily.ps1", text)
        self.assertIn("不注册", text)
        self.assertIn("LAN-70", text)
        self.assertNotIn("Register-ScheduledTask", text)
        self.assertNotIn("D:\\ai-om-platform", text)
        self.assertNotIn("cd D:\\", text)

    def test_conventions_document_rebuild_in_registration_wrapper(self) -> None:
        text = _CONVENTIONS.read_text(encoding="utf-8")
        self.assertIn("run_registration_daily.ps1", text)
        self.assertIn("rebuild_cockpit_index.py", text)
        self.assertIn("04:15", text)
        self.assertIn("LAN-70", text)
        self.assertIn("不另开第五个任务", text)


if __name__ == "__main__":
    unittest.main()
