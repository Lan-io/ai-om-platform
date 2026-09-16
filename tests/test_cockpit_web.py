"""LAN-46 cockpit NOC UI: temp-dir fixtures, four blocks, export still HTML/xlsx."""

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

from aion.cockpit.index import connect_index, rebuild_index  # noqa: E402
from aion.cockpit.day_payload import build_day_payload  # noqa: E402
from aion.cockpit.web import (  # noqa: E402
    DEFAULT_HOST,
    DEFAULT_PORT,
    make_server,
    serve_main,
)
from aion.paths import cockpit_index_file  # noqa: E402

_SECTION_TITLES = ("今日健康环", "告警设备", "近 14 日趋势", "等级分布")
_FIRST_SCREEN_FORBIDDEN = (
    "basic eligible",
    "standard eligible",
    "eligible",
    "attempted",
    "不读 SNMP",
    "系统运行状态",
    "历史与导出",
    "<th>日报 HTML</th>",
    "<th>登记表 xlsx</th>",
    "下载 HTML",
    "下载 xlsx",
    "fonts.googleapis.com",
    "Iosevka",
    "霞鹜",
    "cdn.jsdelivr",
    "cdnjs",
)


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
            "eligible_count": 4,
            "attempted_count": 4,
            "succeeded_count": 3,
            "failed_count": 1,
            "devices": [
                {"device_id": "dev-ok", "status": "ok"},
                {"device_id": "dev-p3", "status": "ok"},
                {"device_id": "dev-p1", "status": "ok"},
                {"device_id": "dev-fail", "status": "fail"},
            ],
        },
    )
    _write_json(
        root / "data" / day / "summary_standard.json",
        {
            "profile": "standard",
            "eligible_count": 4,
            "attempted_count": 3,
            "succeeded_count": 3,
            "failed_count": 0,
            "devices": [
                {"device_id": "dev-ok", "status": "ok"},
                {"device_id": "dev-p3", "status": "ok"},
                {"device_id": "dev-p1", "status": "ok"},
                {"device_id": "dev-fail", "status": "skipped"},
            ],
        },
    )
    _write_json(
        root / "reports" / day / "analysis.json",
        {
            "inspected": [
                {"device_id": "dev-ok", "hostname": "EDGE-OK", "worst_severity": None},
                {"device_id": "dev-p3", "hostname": "ACC-P3", "worst_severity": "P3"},
                {"device_id": "dev-p1", "hostname": "AGG-P1", "worst_severity": "P1"},
                {"device_id": "dev-fail", "hostname": "CORE-FAIL", "worst_severity": "P0"},
            ],
            "risks": [
                {
                    "device_id": "dev-p3",
                    "hostname": "ACC-P3",
                    "severity": "P3",
                    "problem": "NTP 未同步",
                },
                {
                    "device_id": "dev-p1",
                    "hostname": "AGG-P1",
                    "severity": "P1",
                    "problem": "电源故障",
                },
                {
                    "device_id": "dev-fail",
                    "hostname": "CORE-FAIL",
                    "severity": "P0",
                    "problem": "采集失败（basic：SSH timeout）",
                },
            ],
        },
    )
    _write_bytes(root / "reports" / day / "daily_inspection.html", html)
    _write_bytes(root / "reports" / day / "registration.xlsx", xlsx)
    _write_bytes(
        root / "raw" / day / "dev-ok" / "display_version.txt",
        b"SECRET-RAW-BODY-MUST-NOT-LEAVE",
    )
    _write_bytes(
        root / "backups" / day / "dev-ok.cfg",
        b"SECRET-CFG-MUST-NOT-LEAVE\n",
    )


def _green_day(root: Path, day: str) -> None:
    _write_json(
        root / "data" / day / "summary_basic.json",
        {
            "profile": "basic",
            "eligible_count": 1,
            "attempted_count": 1,
            "succeeded_count": 1,
            "failed_count": 0,
            "devices": [{"device_id": "dev-ok", "status": "ok"}],
        },
    )
    _write_json(
        root / "reports" / day / "analysis.json",
        {
            "inspected": [
                {"device_id": "dev-ok", "hostname": "EDGE-OK", "worst_severity": None},
            ],
            "risks": [],
        },
    )
    _write_bytes(root / "reports" / day / "daily_inspection.html", b"<html>g</html>\n")
    _write_bytes(root / "reports" / day / "registration.xlsx", b"g-xlsx")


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
    def test_four_blocks_hide_healthy_and_export_originals(self) -> None:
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
                self.assertIn("AI-OM 驾驶舱", text)
                for title in _SECTION_TITLES:
                    self.assertIn(f"<h2>{title}</h2>", text)
                self.assertIn("AGG-P1", text)
                self.assertIn("CORE-FAIL", text)
                self.assertIn("电源故障", text)
                self.assertNotIn("EDGE-OK", text)
                self.assertNotIn("ACC-P3", text)
                self.assertNotIn("dev-ok", text)
                self.assertNotIn("NTP 未同步", text)
                self.assertNotIn("当日无 P0–P2", text)
                for needle in _FIRST_SCREEN_FORBIDDEN:
                    self.assertNotIn(needle, text, needle)
                self.assertIn("/static/css/cockpit.css", text)
                self.assertIn("/static/js/echarts.min.js", text)
                self.assertIn("/static/js/cockpit.js", text)
                self.assertIn("导出日报", text)
                self.assertIn("导出登记表", text)
                self.assertIn("/history", text)
                self.assertNotIn("SECRET-RAW-BODY-MUST-NOT-LEAVE", text)
                self.assertNotIn("SECRET-CFG-MUST-NOT-LEAVE", text)

                status, css, _ = server.request("/static/css/cockpit.css")
                self.assertEqual(status, 200)
                css_text = css.decode("utf-8")
                self.assertIn("#0B0F14", css_text)
                self.assertIn("#2EE6D6", css_text)
                self.assertIn("Alibaba PuHuiTi", css_text)
                self.assertIn("/static/fonts/AlibabaPuHuiTi-Regular.woff2", css_text)
                self.assertIn("/static/fonts/AlibabaPuHuiTi-Medium.woff2", css_text)
                self.assertNotIn("Segoe UI", css_text)
                self.assertNotIn("sans-serif", css_text)
                self.assertNotIn("fonts.googleapis.com", css_text)

                status, font, font_type = server.request(
                    "/static/fonts/AlibabaPuHuiTi-Regular.woff2"
                )
                self.assertEqual(status, 200)
                self.assertIn("font/woff2", font_type)
                self.assertTrue(font.startswith(b"wOF2"))
                self.assertLess(len(font), 3 * 1024 * 1024)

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

                status, hist, _ = server.request("/history")
                self.assertEqual(status, 200)
                hist_text = hist.decode("utf-8")
                self.assertIn("<th>日报 HTML</th>", hist_text)
                self.assertIn("下载 HTML", hist_text)
                self.assertIn("下载 xlsx", hist_text)
            finally:
                server.close()

    def test_api_day_excludes_healthy_and_counts_ring(self) -> None:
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
                status, body, ctype = server.request("/api/day?date=2026-09-15")
                self.assertEqual(status, 200)
                self.assertIn("application/json", ctype)
                payload = json.loads(body.decode("utf-8"))
                names = {row["hostname"] for row in payload["alerts"]}
                ids = {row["device_id"] for row in payload["alerts"]}
                self.assertEqual(names, {"AGG-P1", "CORE-FAIL"})
                self.assertNotIn("EDGE-OK", names)
                self.assertNotIn("ACC-P3", names)
                self.assertNotIn("dev-ok", ids)
                self.assertNotIn("dev-p3", ids)
                self.assertEqual(payload["ring"]["none"], 1)
                self.assertEqual(payload["ring"]["P3"], 1)
                self.assertEqual(payload["ring"]["P1"], 1)
                self.assertEqual(payload["ring"]["P0"], 1)
                self.assertEqual(payload["levels"]["P0"], 1)
                self.assertEqual(payload["levels"]["P3"], 1)
                self.assertEqual(len(payload["trend"]["dates"]), 14)
                self.assertEqual(payload["trend"]["dates"][-1], "2026-09-15")
                self.assertIn("4 台已巡检", payload["health_sentence"])
                self.assertIn("2 台有告警", payload["health_sentence"])
            finally:
                server.close()

    def test_green_day_empty_alert_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _green_day(root, "2026-09-12")
            server = _Server(root)
            try:
                status, body, _ = server.request("/?date=2026-09-12")
                self.assertEqual(status, 200)
                text = body.decode("utf-8")
                self.assertIn("当日无 P0–P2", text)
                self.assertNotIn("EDGE-OK", text)
                for title in _SECTION_TITLES:
                    self.assertIn(f"<h2>{title}</h2>", text)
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
                self.assertIn("当日无 P0–P2", text)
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
                self.assertIn("今日健康环", body.decode("utf-8"))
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
                    "/raw/2026-09-15/dev-ok/display_version.txt",
                    "/backups/2026-09-15/dev-ok.cfg",
                    "/data/cockpit.sqlite",
                    "/export/2026-09-15/analysis.json",
                    "/export/2026-09-15/display_version.txt",
                    "/static/../web.py",
                    "/styles.css",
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

    def test_payload_builder_missing_day_zero_bars(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _green_day(root, "2026-09-12")
            rebuild_index(root, all_days=True)
            conn = connect_index(cockpit_index_file(root))
            try:
                payload = build_day_payload(conn, root, "1999-01-01")
            finally:
                conn.close()
            self.assertTrue(payload["missing"])
            self.assertEqual(payload["levels"], {"P0": 0, "P1": 0, "P2": 0, "P3": 0})
            self.assertEqual(payload["inspected_count"], 0)
            self.assertEqual(payload["alerts"], [])
            self.assertEqual(len(payload["trend"]["dates"]), 14)


if __name__ == "__main__":
    unittest.main()
