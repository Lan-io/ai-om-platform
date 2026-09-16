"""LAN-45 cockpit Web: temp-dir fixtures, HTTP four sections, original-file export."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.cockpit.web import (  # noqa: E402
    DEFAULT_HOST,
    DEFAULT_PORT,
    make_server,
    serve_main,
)
from aion.paths import cockpit_index_file  # noqa: E402

_SECTION_TITLES = ("系统运行状态", "当日巡检", "网络概况", "历史与导出")


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _sample_day(root: Path, day: str, *, html: bytes, xlsx: bytes) -> None:
    _write_json(
        root / "data" / day / "summary_basic.json",
        {
            "profile": "basic",
            "eligible_count": 2,
            "attempted_count": 2,
            "succeeded_count": 1,
            "failed_count": 1,
            "devices": [
                {"device_id": "dev-01", "status": "ok"},
                {"device_id": "dev-02", "status": "fail"},
            ],
        },
    )
    _write_json(
        root / "data" / day / "summary_standard.json",
        {
            "profile": "standard",
            "eligible_count": 2,
            "attempted_count": 1,
            "succeeded_count": 1,
            "failed_count": 0,
            "devices": [
                {"device_id": "dev-01", "status": "ok"},
                {"device_id": "dev-02", "status": "skipped"},
            ],
        },
    )
    _write_json(
        root / "reports" / day / "analysis.json",
        {
            "inspected": [
                {"device_id": "dev-01", "worst_severity": "P2"},
                {"device_id": "dev-02", "worst_severity": "P0"},
            ],
            "risks": [{"device_id": "dev-02", "severity": "P0"}],
        },
    )
    _write_bytes(root / "reports" / day / "daily_inspection.html", html)
    _write_bytes(root / "reports" / day / "registration.xlsx", xlsx)
    _write_bytes(
        root / "raw" / day / "dev-01" / "display_version.txt",
        b"SECRET-RAW-BODY-MUST-NOT-LEAVE",
    )
    _write_bytes(
        root / "backups" / day / "dev-01.cfg",
        b"SECRET-CFG-MUST-NOT-LEAVE\n",
    )


class _Server:
    def __init__(self, root: Path) -> None:
        self.httpd = make_server(root, host=DEFAULT_HOST, port=0)
        self.host, self.port = self.httpd.server_address[:2]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def request(self, path: str) -> tuple[int, bytes, str]:
        conn = HTTPConnection(self.host, self.port, timeout=5)
        try:
            conn.request("GET", path)
            resp = conn.getresponse()
            body = resp.read()
            ctype = resp.getheader("Content-Type") or ""
            return resp.status, body, ctype
        finally:
            conn.close()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


class TestCockpitWeb(unittest.TestCase):
    def test_four_sections_and_original_downloads(self) -> None:
        html_bytes = b"<html>COCKPIT-HTML-ORIGINAL</html>\n"
        xlsx_bytes = b"xlsx-original-bytes"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _sample_day(root, "2026-09-15", html=html_bytes, xlsx=xlsx_bytes)
            _sample_day(
                root,
                "2026-09-14",
                html=b"<html>older</html>\n",
                xlsx=b"older-xlsx",
            )
            server = _Server(root)
            try:
                self.assertEqual(server.host, DEFAULT_HOST)
                status, body, ctype = server.request("/?date=2026-09-15")
                self.assertEqual(status, 200)
                self.assertIn("text/html", ctype)
                text = body.decode("utf-8")
                self.assertIn("AI-OM 本机驾驶舱", text)
                for title in _SECTION_TITLES:
                    self.assertIn(f"<h2>{title}</h2>", text)
                self.assertIn("dev-01", text)
                self.assertIn("dev-02", text)
                self.assertIn("basic eligible", text)
                status, css, _ = server.request("/styles.css")
                self.assertEqual(status, 200)
                self.assertIn(b"--paper: #faf7f2", css)
                self.assertIn(b"--ink: #1c1917", css)
                self.assertNotIn("SECRET-RAW-BODY-MUST-NOT-LEAVE", text)
                self.assertNotIn("SECRET-CFG-MUST-NOT-LEAVE", text)

                status, got_html, _ = server.request(
                    "/export/2026-09-15/daily_inspection.html"
                )
                self.assertEqual(status, 200)
                self.assertEqual(got_html, html_bytes)

                status, got_xlsx, xlsx_type = server.request(
                    "/export/2026-09-15/registration.xlsx"
                )
                self.assertEqual(status, 200)
                self.assertEqual(got_xlsx, xlsx_bytes)
                self.assertIn("spreadsheetml", xlsx_type)
            finally:
                server.close()

    def test_missing_day_shows_empty_copy_not_500(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _sample_day(
                root,
                "2026-09-15",
                html=b"<html>x</html>\n",
                xlsx=b"x",
            )
            server = _Server(root)
            try:
                status, body, _ = server.request("/?date=1999-01-01")
                self.assertEqual(status, 200)
                text = body.decode("utf-8")
                self.assertIn("无当日数据", text)
                for title in _SECTION_TITLES:
                    self.assertIn(f"<h2>{title}</h2>", text)
            finally:
                server.close()

    def test_missing_index_rebuilds_on_startup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _sample_day(
                root,
                "2026-09-10",
                html=b"<html>idx</html>\n",
                xlsx=b"idx-xlsx",
            )
            self.assertFalse(cockpit_index_file(root).is_file())
            server = _Server(root)
            try:
                self.assertTrue(cockpit_index_file(root).is_file())
                status, body, _ = server.request("/?date=2026-09-10")
                self.assertEqual(status, 200)
                self.assertIn("系统运行状态", body.decode("utf-8"))
            finally:
                server.close()

    def test_raw_and_backup_paths_are_not_served(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _sample_day(
                root,
                "2026-09-15",
                html=b"<html>ok</html>\n",
                xlsx=b"ok",
            )
            server = _Server(root)
            try:
                for path in (
                    "/raw/2026-09-15/dev-01/display_version.txt",
                    "/backups/2026-09-15/dev-01.cfg",
                    "/data/cockpit.sqlite",
                    "/export/2026-09-15/analysis.json",
                    "/export/2026-09-15/display_version.txt",
                ):
                    status, body, _ = server.request(path)
                    self.assertEqual(status, 404, path)
                    self.assertNotIn(b"SECRET-RAW-BODY-MUST-NOT-LEAVE", body)
                    self.assertNotIn(b"SECRET-CFG-MUST-NOT-LEAVE", body)
            finally:
                server.close()

    def test_invalid_date_is_400(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            server = _Server(root)
            try:
                status, body, _ = server.request("/?date=2026/09/15")
                self.assertEqual(status, 400)
                self.assertIn("YYYY-MM-DD", body.decode("utf-8"))
            finally:
                server.close()

    def test_cli_rejects_bad_port_and_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(serve_main(["--port", "0"]), 2)
            self.assertEqual(serve_main(["--port", "abc"]), 2)
            self.assertEqual(serve_main(["--root", str(Path(tmp) / "missing")]), 2)

    def test_default_bind_constants(self) -> None:
        self.assertEqual(DEFAULT_HOST, "127.0.0.1")
        self.assertEqual(DEFAULT_PORT, 8765)


if __name__ == "__main__":
    unittest.main()
