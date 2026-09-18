"""LAN-73 migrate ops + LAN-72 two-layout update. No SSH, no --all."""

from __future__ import annotations

from pathlib import Path
import unittest

_ROOT = Path(__file__).resolve().parents[1]
_MIGRATE = _ROOT / "docs" / "ops-windows-migrate.md"
_COCKPIT = _ROOT / "docs" / "ops-windows-cockpit.md"
_CONVENTIONS = _ROOT / "docs" / "conventions.md"


class TestMigrateOpsDoc(unittest.TestCase):
    def test_migrate_doc_covers_required_steps(self) -> None:
        text = _MIGRATE.read_text(encoding="utf-8")
        self.assertTrue(_MIGRATE.is_file())
        self.assertIn("未拆（默认）", text)
        self.assertIn("已拆", text)
        self.assertIn("仓库根 = 程序 + 数据", text)
        self.assertIn("AION_DATA_ROOT", text)
        self.assertIn("paths.data_root", text)
        self.assertIn("LAN-74", text)
        self.assertIn("license.json", text)
        self.assertIn("许可文件跟程序走", text)
        self.assertNotIn("禁止 LAN-74", text)
        self.assertIn("frontend/dist", text)
        self.assertIn("requirements.txt", text)
        self.assertIn("docs/device-inventory.json", text)
        self.assertIn("`data/`", text)
        self.assertIn("`reports/`", text)
        self.assertIn("`raw/`", text)
        self.assertIn("`backups/`", text)
        self.assertIn("`logs/`", text)
        self.assertIn("config/settings.yaml", text)
        self.assertIn("settings.example.yaml", text)
        self.assertIn("~/.ssh", text)
        self.assertIn("node_modules", text)
        self.assertIn("资料库", text)
        self.assertIn("cockpit.sqlite", text)
        self.assertIn("--all-days", text)
        self.assertIn("rebuild_cockpit_index.py", text)
        self.assertIn("run_cockpit_api.ps1", text)
        self.assertIn("http://127.0.0.1:8766/", text)
        self.assertIn("不注册驾驶舱", text)
        self.assertIn("ops-windows-basic-schedule.md", text)
        self.assertIn("ops-windows-standard-schedule.md", text)
        self.assertIn("ops-windows-report-schedule.md", text)
        self.assertIn("ops-windows-registration-schedule.md", text)
        self.assertIn("不装 Node", text)
        self.assertIn("run_cockpit.py", text)
        self.assertIn("8765", text)
        self.assertIn("禁止绑定 `0.0.0.0`", text)
        self.assertIn("不自动搬迁", text)
        self.assertNotIn("Register-ScheduledTask", text)
        self.assertNotIn("npm run dev", text)
        self.assertNotIn("D:\\", text)
        self.assertNotIn("cd D:\\", text)
        self.assertNotIn("本票不做目录分离", text)

    def test_cockpit_and_conventions_link_migrate_and_data_root(self) -> None:
        cockpit = _COCKPIT.read_text(encoding="utf-8")
        conventions = _CONVENTIONS.read_text(encoding="utf-8")
        self.assertIn("ops-windows-migrate.md", cockpit)
        self.assertIn("--all-days", cockpit)
        self.assertIn("数据根", cockpit)
        self.assertIn("ops-windows-migrate.md", conventions)
        self.assertIn("无参只写今天", conventions)
        self.assertIn("LAN-73", conventions)
        self.assertIn("LAN-72", conventions)
        self.assertIn("resolve_data_root", conventions)
        self.assertIn("AION_DATA_ROOT", conventions)
        self.assertNotIn("D:\\ai-om-platform", cockpit)
        self.assertNotIn("D:\\ai-om-platform", conventions)
        self.assertNotIn("D:\\", _MIGRATE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
