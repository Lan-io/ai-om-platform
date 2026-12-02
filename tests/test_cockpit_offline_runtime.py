"""LAN-68 / LAN-79 offline runtime delivery: wrapper + ops doc + committed dist.

No SSH, no --all.
"""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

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
        self.assertIn("随仓库", text)
        self.assertIn("git pull", text)
        self.assertIn("不要从开发机拷", text)
        self.assertIn("ops-windows-migrate.md", text)
        self.assertIn("--all-days", text)
        self.assertIn("license.json", text)
        self.assertIn("license.required", text)
        self.assertNotIn("`frontend/dist` **不提交 Git**", text)


class TestFrontendDistCommitted(unittest.TestCase):
    def test_index_html_exists(self) -> None:
        index = _ROOT / "frontend" / "dist" / "index.html"
        self.assertTrue(index.is_file())
        html = index.read_text(encoding="utf-8")
        self.assertIn("夜巡 · 网络巡检驾驶舱", html)
        self.assertNotIn("AION", html)
        self.assertNotIn("AXION", html)

    def test_font_licenses_and_no_external_urls(self) -> None:
        fonts_dir = _ROOT / "frontend" / "src" / "assets" / "fonts"
        noto_lic = fonts_dir / "LICENSE-NotoSerifSC.txt"
        mono_lic = fonts_dir / "LICENSE-YexunMono-IBMPlex.txt"
        self.assertTrue(noto_lic.is_file())
        self.assertTrue(mono_lic.is_file())
        self.assertIn("Yexun Mono", mono_lic.read_text(encoding="utf-8"))

        dist = _ROOT / "frontend" / "dist"
        for path in [dist / "index.html", *sorted((dist / "assets").glob("*.css"))]:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("http://", text, msg=f"external http:// URL in {path.name}")
            self.assertNotIn("https://", text, msg=f"external https:// URL in {path.name}")

    def test_gitignore_tracks_frontend_dist_not_node_modules(self) -> None:
        gitignore = (_ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("node_modules/", gitignore)
        self.assertNotRegex(gitignore, r"(?m)^dist/$")
        dist_ignored = subprocess.run(
            ["git", "check-ignore", "-q", "frontend/dist/index.html"],
            cwd=_ROOT,
            check=False,
        )
        self.assertEqual(dist_ignored.returncode, 1, "frontend/dist must not be gitignored")
        nm_ignored = subprocess.run(
            ["git", "check-ignore", "-q", "frontend/node_modules/"],
            cwd=_ROOT,
            check=False,
        )
        self.assertEqual(nm_ignored.returncode, 0, "node_modules must stay gitignored")


if __name__ == "__main__":
    unittest.main()
