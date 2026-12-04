"""LAN-49 frontend host (cockpit per LAN-155): temp-dir fixtures, no SSH, no --all collect."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_TESTS = Path(__file__).resolve().parent
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
if str(_TESTS) not in sys.path:
    sys.path.insert(0, str(_TESTS))

from aion.cockpit.api import BIND_HOST, dispatch, serve  # noqa: E402
from aion.cockpit.cli import main as rebuild_main  # noqa: E402
from aion.cockpit.serve import main as serve_main  # noqa: E402

from test_cockpit_api import _normal_day  # noqa: E402


def _json_of(response: Any) -> dict:
    payload = json.loads(response.body.decode("utf-8"))
    assert isinstance(payload, dict)
    return payload


def _write_dist(root: Path, *, index_html: str = "<!doctype html><title>ok</title>\n") -> None:
    dist = root / "frontend" / "dist"
    dist.mkdir(parents=True, exist_ok=True)
    (dist / "index.html").write_text(index_html, encoding="utf-8")
    assets = dist / "assets"
    assets.mkdir(exist_ok=True)
    (assets / "app.js").write_text("console.log('local');\n", encoding="utf-8")
    (assets / "app.css").write_text("body{color:#e6e8eb}\n", encoding="utf-8")


class TestFrontendMissingDist(unittest.TestCase):
    def test_api_still_200_without_dist(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            self.assertEqual(rebuild_main(["--date", "2026-09-15", "--root", str(root)]), 0)
            response = dispatch(root, "GET", "/api/fleet?date=2026-09-15")
            self.assertEqual(response.status, 200)
            body = _json_of(response)
            self.assertEqual(body["date"], "2026-09-15")
            page = dispatch(root, "GET", "/")
            self.assertNotEqual(page.status, 500)
            missing = _json_of(page)
            self.assertEqual(missing["error"], "frontend_missing")
            self.assertIn("git pull", missing["hint"])
            self.assertIn("npm ci", missing["hint"])
            self.assertIn("npm run build", missing["hint"])
            self.assertNotIn("npm install", missing["hint"])
            self.assertNotIn("npm install", missing["message"])
            self.assertIn("不装 Node", missing["hint"])


class TestFrontendStaticHost(unittest.TestCase):
    def test_get_root_not_500_with_dist(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_dist(root, index_html="<!doctype html><title>workbench</title>\n")
            response = dispatch(root, "GET", "/")
            self.assertNotEqual(response.status, 500)
            self.assertEqual(response.status, 200)
            self.assertIn("text/html", response.content_type)
            self.assertIn(b"workbench", response.body)
            spa = dispatch(root, "GET", "/day")
            self.assertEqual(spa.status, 200)
            self.assertIn(b"workbench", spa.body)
            for wall_path in ("/wall", "/wall?scene=fleet&lock=1"):
                wall = dispatch(root, "GET", wall_path)
                self.assertEqual(wall.status, 200)
                self.assertIn("text/html", wall.content_type)
                self.assertIn(b"workbench", wall.body)
            asset = dispatch(root, "GET", "/assets/app.js")
            self.assertEqual(asset.status, 200)
            self.assertIn("javascript", asset.content_type)
            self.assertIn(b"console.log", asset.body)

    def test_static_does_not_host_runtime_trees(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            _write_dist(root)
            cases = (
                "/raw/2026-09-15/dev-ok/display_version.txt",
                "/backups/2026-09-15/dev-ok.cfg",
                "/data/2026-09-15/summary_basic.json",
                "/reports/2026-09-15/analysis.json",
            )
            for path in cases:
                response = dispatch(root, "GET", path)
                self.assertEqual(response.status, 404, msg=path)
                self.assertNotIn(b"SECRET-RAW-BODY", response.body)
                self.assertNotIn(b"SECRET-CFG", response.body)
            unknown_api = dispatch(root, "GET", "/api/does-not-exist")
            self.assertEqual(unknown_api.status, 404)
            self.assertEqual(_json_of(unknown_api)["error"], "not_found")


class TestFrontendHttpHeaders(unittest.TestCase):
    def test_host_flag_rejected(self) -> None:
        code = serve_main(["--host", "0.0.0.0"])
        self.assertEqual(code, 2)
        with self.assertRaises(ValueError):
            with tempfile.TemporaryDirectory() as tmp:
                serve(Path(tmp), host="0.0.0.0", port=0)

    def test_csp_and_loopback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            _write_dist(root, index_html="<!doctype html><title>shell</title>\n")
            self.assertEqual(rebuild_main(["--date", "2026-09-15", "--root", str(root)]), 0)
            httpd = serve(root, port=0)
            try:
                host, port = httpd.server_address[:2]
                self.assertEqual(host, BIND_HOST)
                self.assertNotEqual(host, "0.0.0.0")
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/api/fleet?date=2026-09-15",
                    timeout=5,
                ) as api:
                    self.assertEqual(api.status, 200)
                    self.assertEqual(api.headers.get("X-Content-Type-Options"), "nosniff")
                    self.assertEqual(api.headers.get("X-Frame-Options"), "DENY")
                    self.assertEqual(api.headers.get("Referrer-Policy"), "no-referrer")
                    self.assertEqual(
                        api.headers.get("Content-Security-Policy"),
                        "default-src 'self'",
                    )
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/",
                    timeout=5,
                ) as page:
                    self.assertEqual(page.status, 200)
                    self.assertIn(b"shell", page.read())
                    self.assertEqual(
                        page.headers.get("Content-Security-Policy"),
                        "default-src 'self'",
                    )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(
                        f"http://127.0.0.1:{port}/raw/2026-09-15/dev-ok/display_version.txt",
                        timeout=5,
                    )
                self.assertEqual(ctx.exception.code, 404)
            finally:
                httpd.shutdown()
                httpd.server_close()


class TestCommittedFrontendDist(unittest.TestCase):
    def test_repo_get_root_is_html_not_missing(self) -> None:
        index = _ROOT / "frontend" / "dist" / "index.html"
        self.assertTrue(index.is_file(), "frontend/dist/index.html must ship in the repo")
        response = dispatch(_ROOT, "GET", "/")
        self.assertEqual(response.status, 200)
        self.assertIn("text/html", response.content_type)
        self.assertIn("夜巡".encode("utf-8"), response.body)
        self.assertNotIn(b"AION", response.body)
        self.assertNotIn(b"AXION", response.body)
        self.assertNotIn(b"frontend_missing", response.body)

    def test_repo_get_wall_returns_index_html(self) -> None:
        index_bytes = (_ROOT / "frontend" / "dist" / "index.html").read_bytes()
        for path in ("/wall", "/wall?scene=fleet&lock=1"):
            response = dispatch(_ROOT, "GET", path)
            self.assertEqual(response.status, 200, msg=path)
            self.assertIn("text/html", response.content_type, msg=path)
            self.assertEqual(response.body, index_bytes, msg=path)

    def test_repo_backups_route_falls_back_to_index_html(self) -> None:
        # LAN-170: /deck/backups is an SPA route; /export/backup/... is never the SPA.
        index_bytes = (_ROOT / "frontend" / "dist" / "index.html").read_bytes()
        for path in ("/deck/backups", "/deck/backups?month=2026-12&changed=1"):
            response = dispatch(_ROOT, "GET", path)
            self.assertEqual(response.status, 200, msg=path)
            self.assertEqual(response.body, index_bytes, msg=path)
        response = dispatch(_ROOT, "GET", "/export/backup/2026-12-01/no-such-device.cfg")
        self.assertEqual(response.status, 404)
        self.assertIn("application/json", response.content_type)

    def test_dist_ships_backups_module(self) -> None:
        assets = _ROOT / "frontend" / "dist" / "assets"
        text = "".join(p.read_text(encoding="utf-8") for p in sorted(assets.glob("*.js")))
        for needle in ("/deck/backups", "配置备份", "BACKUPS", "api/backups?month=", "export/backup/"):
            self.assertIn(needle, text, msg=needle)

    def test_dist_favicon_is_yexun_mark(self) -> None:
        favicon = _ROOT / "frontend" / "dist" / "favicon.svg"
        self.assertTrue(favicon.is_file(), "frontend/dist/favicon.svg must ship in the repo")
        svg = favicon.read_text(encoding="utf-8")
        self.assertIn("<title>夜巡</title>", svg)
        self.assertIn("#ff6a2b", svg)

    def test_dist_ships_yexun_fonts_without_legacy_fonts(self) -> None:
        assets = _ROOT / "frontend" / "dist" / "assets"
        woff2_names = [p.name for p in assets.glob("*.woff2")]
        for required_prefix in (
            "NotoSerifSC-SemiBold-Subset",
            "NotoSerifSC-Black-Subset",
            "YexunMono-Regular-Subset",
            "YexunMono-Medium-Subset",
        ):
            self.assertTrue(
                any(name.startswith(required_prefix) for name in woff2_names),
                f"missing {required_prefix} woff2 in {woff2_names}",
            )
        for legacy in ("Geist", "AionDisplay", "Oxanium"):
            self.assertFalse(
                any(legacy in name for name in woff2_names),
                f"legacy font {legacy} must not ship in {woff2_names}",
            )

    def test_dist_contains_no_uppercase_aion_or_axion(self) -> None:
        dist = _ROOT / "frontend" / "dist"
        targets = [dist / "index.html", dist / "favicon.svg"]
        assets = dist / "assets"
        targets.extend(sorted(assets.glob("*.js")))
        targets.extend(sorted(assets.glob("*.css")))
        for path in targets:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("AION", text, msg=f"unexpected uppercase AION in {path.name}")
            self.assertNotIn("AXION", text, msg=f"unexpected uppercase AXION in {path.name}")


if __name__ == "__main__":
    unittest.main()
