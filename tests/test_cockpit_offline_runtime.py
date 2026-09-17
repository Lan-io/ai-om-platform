"""LAN-68 offline runtime delivery: wrapper + ops doc assertions. No SSH, no --all."""

from __future__ import annotations

from pathlib import Path
import unittest

_ROOT = Path(__file__).resolve().parents[1]
_PS1 = _ROOT / "scripts" / "run_cockpit_api.ps1"
_OPS = _ROOT / "docs" / "ops-windows-cockpit.md"


class TestCockpitApiWrapper(unittest.TestCase):
    def test_wrapper_rebuilds_then_serves_loopback(self) -> None:
        text = _PS1.read_text(encoding="utf-8")
        self.assertTrue(_PS1.is_file())
        self.assertIn("rebuild_cockpit_index.py", text)
        self.assertIn("serve_cockpit_api.py", text)
        self.assertIn("$PSScriptRoot", text)
        self.assertIn(r".venv\Scripts\python.exe", text)
        self.assertIn("127.0.0.1", text)
        self.assertIn("8766", text)
        self.assertIn("LAN-70", text)
        self.assertNotIn("Register-ScheduledTask", text)
        self.assertNotIn("0.0.0.0", text)
        self.assertNotIn("run_cockpit.py", text)
        self.assertNotIn("8765", text)
        self.assertNotIn("npm ", text)
        self.assertNotIn("node.exe", text.lower())
        self.assertLess(
            text.index("rebuild_cockpit_index.py"),
            text.index("serve_cockpit_api.py"),
        )


class TestCockpitOpsDoc(unittest.TestCase):
    def test_ops_doc_is_offline_loopback_only(self) -> None:
        text = _OPS.read_text(encoding="utf-8")
        self.assertTrue(_OPS.is_file())
        self.assertIn("npm ci", text)
        self.assertIn("npm run build", text)
        self.assertIn("http://127.0.0.1:8766/", text)
        self.assertIn("frontend/dist", text)
        self.assertIn("前端未构建", text)
        self.assertIn("rebuild_cockpit_index.py", text)
        self.assertIn("serve_cockpit_api.py", text)
        self.assertIn("run_cockpit_api.ps1", text)
        self.assertIn("不注册", text)
        self.assertIn("LAN-70", text)
        self.assertIn("禁止绑定 `0.0.0.0`", text)
        self.assertIn("run_cockpit.py", text)
        self.assertIn("8765", text)
        self.assertIn("没有 Node", text)
        self.assertIn("没有 `--host`", text)
        self.assertNotIn("Register-ScheduledTask", text)
        self.assertNotIn("npm run dev", text)
        self.assertNotIn("npm start", text)


if __name__ == "__main__":
    unittest.main()
