"""Config-backup calendar + single-file download (LAN-170). Temp dirs only; no SSH."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.cockpit.api import ApiResponse, backup_access_line, dispatch, serve  # noqa: E402
from aion.cockpit.index import rebuild_index  # noqa: E402

TODAY = date(2026, 11, 20)
_SECRETS = ("PubComm42", "S1mpleP@ss", "Psk-Secret9")
# Summaries written before snippet redaction (as in test_security_review_20261125).
_LEAKY_SUMMARIES = (
    "较 2026-11-01：+1/-1 行；snmp-agent community read PubComm42",
    "较 2026-11-01：+1/-0 行；local-user admin password simple S1mpleP@ss",
    "较 2026-11-01：+2/-1 行； pre-shared-key Psk-Secret9",
)
_CFG_BODY = b"#\r\nsysname CORE-A\r\nsnmp-agent community read PubComm42\r\n\xff\xfe raw\r\n"


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _inventory() -> list[dict[str, Any]]:
    rows = []
    for n, (device_id, hostname) in enumerate(
        (("dev-a", "CORE-A"), ("dev-b", "ACC-B"), ("dev-c", "ACC-C")), start=1
    ):
        rows.append(
            {
                "id": device_id,
                "hostname": hostname,
                "management_ip": f"10.0.0.{n}",
                "vendor": "Huawei",
                "model": "S5735",
                "device_type": "switch",
                "role": "access",
                "site": "JYFWZX",
                "enabled": True,
                "username": "nmclaw",
                "ssh_key": "nmclaw_rsa",
                "ssh_port": 22,
                "notes": "C:/secret/path",
            }
        )
    return rows


def _analysis(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {"inspected": rows, "risks": [], "parse_warnings": []}


class _Root:
    """Builder for a small data root."""

    def __init__(self, base: Path) -> None:
        self.root = base
        _write_json(base / "docs" / "device-inventory.json", _inventory())

    def collected(self, day: str, device_id: str, body: bytes | None) -> None:
        """data/<day>/<id>/config_backup.json, plus backups/<day>/<id>.cfg when body."""
        ok = body is not None
        _write_json(
            self.root / "data" / day / device_id / "config_backup.json",
            {
                "collected": ok,
                "raw_path": "C:/x/raw.txt",
                "bytes": len(body) if body else 0,
                "backup_path": None,
            },
        )
        if body is not None:
            path = self.root / "backups" / day / f"{device_id}.cfg"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)

    def analysis(self, day: str, rows: list[dict[str, Any]]) -> None:
        _write_json(self.root / "reports" / day / "analysis.json", _analysis(rows))


def _fixture(base: Path) -> _Root:
    r = _Root(base)
    # 2026-10-31 (before the month): dev-b changed per analysis.
    r.collected("2026-10-31", "dev-a", b"v1-config\n")
    r.collected("2026-10-31", "dev-b", b"b1\n")
    r.analysis(
        "2026-10-31",
        [
            {"device_id": "dev-a", "backup_status": "present"},
            {
                "device_id": "dev-b",
                "backup_status": "changed",
                "backup_previous_date": "2026-10-30",
                "backup_change_summary": "较 2026-10-30：+1/-1 行；ntp",
            },
        ],
    )
    # 11-01: analysis basis — unchanged / first / missing.
    r.collected("2026-11-01", "dev-a", b"v1-config\n")
    r.collected("2026-11-01", "dev-b", b"b1\n")
    r.collected("2026-11-01", "dev-c", None)
    r.analysis(
        "2026-11-01",
        [
            {
                "device_id": "dev-a",
                "backup_status": "unchanged",
                "backup_previous_date": "2026-10-31",
            },
            {"device_id": "dev-b", "backup_status": "present"},
            {"device_id": "dev-c", "backup_status": "missing_today"},
        ],
    )
    # 11-02: analysis says dev-a changed; summary predates snippet redaction.
    r.collected("2026-11-02", "dev-a", _CFG_BODY)
    r.collected("2026-11-02", "dev-b", b"b1\n")
    r.analysis(
        "2026-11-02",
        [
            {
                "device_id": "dev-a",
                "backup_status": "changed",
                "backup_previous_date": "2026-11-01",
                "backup_change_summary": _LEAKY_SUMMARIES[0],
            },
            {
                "device_id": "dev-b",
                "backup_status": "unchanged",
                "backup_previous_date": "2026-11-01",
            },
            {"device_id": "dev-c", "backup_status": "not_applicable"},
        ],
    )
    # 11-03: no analysis -> bytes basis.
    r.collected("2026-11-03", "dev-a", _CFG_BODY)
    r.collected("2026-11-03", "dev-b", b"b2-longer\n")
    r.collected("2026-11-03", "dev-c", None)
    # A device that left the inventory still has files on disk.
    r.collected("2026-11-03", "dev-old", b"old\n")
    return r


def _get(root: Path, raw_path: str, **kw: Any) -> ApiResponse:
    return dispatch(root, "GET", raw_path, today=TODAY, **kw)


def _payload(resp: ApiResponse) -> dict[str, Any]:
    return json.loads(resp.body.decode("utf-8"))


def _cell(payload: dict[str, Any], device_id: str, day: str) -> dict[str, Any]:
    device = next(d for d in payload["devices"] if d["device_id"] == device_id)
    return next(c for c in device["days"] if c["date"] == day)


class BackupsMonthTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        _fixture(self.root)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_month_param_validation(self) -> None:
        for bad in ("2026-13", "2026-1", "26-11", "2026-11-01", "abc", "2026-00", "0000-01"):
            resp = _get(self.root, f"/api/backups?month={bad}")
            self.assertEqual(resp.status, 400, bad)
            self.assertEqual(_payload(resp)["error"], "invalid_month")

    def test_default_month_is_latest_inspected_day(self) -> None:
        payload = _payload(_get(self.root, "/api/backups"))
        # Latest analysis is 2026-11-02; data on 11-03 has no analysis.
        self.assertEqual(payload["month"], "2026-11")
        empty = Path(self._tmp.name) / "empty"
        empty.mkdir()
        payload = _payload(_get(empty, "/api/backups"))
        self.assertEqual(payload["month"], "2026-11")
        self.assertEqual(payload["devices"], [])

    def test_default_month_matches_days_latest(self) -> None:
        # A newer reports/ folder without analysis.json and a newer data/ day do not win.
        (self.root / "reports" / "2026-12-02").mkdir(parents=True)
        (self.root / "data" / "2026-12-01").mkdir(parents=True)
        (self.root / "data" / "2026-99-99").mkdir(parents=True)
        latest = _payload(_get(self.root, "/api/days"))["latest"]
        self.assertEqual(latest, "2026-11-02")
        self.assertEqual(_payload(_get(self.root, "/api/backups"))["month"], latest[:7])
        only_data = Path(self._tmp.name) / "only-data"
        (only_data / "data" / "2026-10-05").mkdir(parents=True)
        self.assertEqual(_payload(_get(only_data, "/api/backups"))["month"], "2026-10")

    def test_days_in_month(self) -> None:
        for month, count in (("2026-02", 28), ("2028-02", 29), ("2026-11", 30), ("2026-12", 31)):
            payload = _payload(_get(self.root, f"/api/backups?month={month}"))
            self.assertEqual(payload["days_in_month"], count)
            self.assertEqual(len(payload["dates"]), count)
            for device in payload["devices"]:
                self.assertEqual([c["date"] for c in device["days"]], payload["dates"])

    def test_inventory_order_and_fields(self) -> None:
        resp = _get(self.root, "/api/backups?month=2026-11")
        payload = _payload(resp)
        self.assertEqual([d["device_id"] for d in payload["devices"]], ["dev-a", "dev-b", "dev-c"])
        text = resp.body.decode("utf-8")
        for leak in ("nmclaw", "ssh_key", "ssh_port", "C:/", "raw_path", "notes", "dev-old"):
            self.assertNotIn(leak, text)
        first = payload["devices"][0]
        self.assertEqual(first["hostname"], "CORE-A")
        self.assertEqual(first["model"], "S5735")
        self.assertEqual(payload["dataset"]["mode"], "local")

    def test_analysis_basis(self) -> None:
        payload = _payload(_get(self.root, "/api/backups?month=2026-11"))
        a1 = _cell(payload, "dev-a", "2026-11-01")
        self.assertEqual((a1["status"], a1["basis"], a1["previous_date"]), ("unchanged", "analysis", "2026-10-31"))
        self.assertEqual(a1["delta_bytes"], 0)
        self.assertTrue(a1["present"] and a1["downloadable"])
        a2 = _cell(payload, "dev-a", "2026-11-02")
        self.assertEqual((a2["status"], a2["basis"]), ("changed", "analysis"))
        self.assertEqual(a2["bytes"], len(_CFG_BODY))
        self.assertEqual(a2["delta_bytes"], len(_CFG_BODY) - len(b"v1-config\n"))
        b1 = _cell(payload, "dev-b", "2026-11-01")
        self.assertEqual((b1["status"], b1["previous_date"]), ("first", None))
        c1 = _cell(payload, "dev-c", "2026-11-01")
        self.assertEqual((c1["status"], c1["present"], c1["bytes"]), ("missing", False, None))
        self.assertFalse(c1["downloadable"])
        c2 = _cell(payload, "dev-c", "2026-11-02")
        self.assertEqual((c2["status"], c2["basis"]), ("none", None))

    def test_bytes_basis_without_analysis(self) -> None:
        payload = _payload(_get(self.root, "/api/backups?month=2026-11"))
        a3 = _cell(payload, "dev-a", "2026-11-03")
        self.assertEqual((a3["status"], a3["basis"], a3["previous_date"]), ("unchanged", "bytes", "2026-11-02"))
        self.assertIsNone(a3["change_summary"])
        b3 = _cell(payload, "dev-b", "2026-11-03")
        self.assertEqual((b3["status"], b3["basis"]), ("changed", "bytes"))
        self.assertEqual(b3["delta_bytes"], len(b"b2-longer\n") - len(b"b1\n"))
        self.assertIsNone(b3["change_summary"])
        c3 = _cell(payload, "dev-c", "2026-11-03")
        self.assertEqual((c3["status"], c3["basis"]), ("missing", "bytes"))

    def test_none_for_uncollected_and_future_days(self) -> None:
        payload = _payload(_get(self.root, "/api/backups?month=2026-11"))
        for day in ("2026-11-04", "2026-11-21", "2026-11-30"):
            cell = _cell(payload, "dev-a", day)
            self.assertEqual((cell["status"], cell["present"], cell["downloadable"]), ("none", False, False))

    def test_bytes_basis_first_looks_back_across_months(self) -> None:
        # Only a bytes-basis day in December: the previous backup is in November.
        r = _Root(self.root)
        r.collected("2026-12-01", "dev-a", _CFG_BODY + b"x")
        payload = _payload(dispatch(self.root, "GET", "/api/backups?month=2026-12", today=date(2026, 12, 5)))
        cell = _cell(payload, "dev-a", "2026-12-01")
        self.assertEqual((cell["status"], cell["basis"], cell["previous_date"]), ("changed", "bytes", "2026-11-03"))
        self.assertEqual(cell["delta_bytes"], 1)
        cell = _cell(payload, "dev-c", "2026-12-01")
        self.assertEqual(cell["status"], "none")

    def test_month_changes_and_last_change(self) -> None:
        payload = _payload(_get(self.root, "/api/backups?month=2026-11"))
        by_id = {d["device_id"]: d for d in payload["devices"]}
        self.assertEqual((by_id["dev-a"]["month_changes"], by_id["dev-a"]["last_change"]), (1, "2026-11-02"))
        self.assertEqual((by_id["dev-b"]["month_changes"], by_id["dev-b"]["last_change"]), (1, "2026-11-03"))
        self.assertEqual((by_id["dev-c"]["month_changes"], by_id["dev-c"]["last_change"]), (0, None))
        self.assertEqual(
            payload["summary"],
            {"device_total": 3, "changed_devices": 2, "changed_events": 2, "missing_events": 2},
        )

    def test_last_change_before_month_comes_from_index(self) -> None:
        rebuild_index(self.root, all_days=True)
        payload = _payload(_get(self.root, "/api/backups?month=2026-12"))
        by_id = {d["device_id"]: d for d in payload["devices"]}
        # Analysis-judged changes only, up to the end of the requested month.
        self.assertEqual(by_id["dev-a"]["last_change"], "2026-11-02")
        self.assertEqual(by_id["dev-b"]["last_change"], "2026-10-31")
        self.assertEqual(by_id["dev-a"]["month_changes"], 0)
        payload = _payload(_get(self.root, "/api/backups?month=2026-10"))
        by_id = {d["device_id"]: d for d in payload["devices"]}
        self.assertEqual(by_id["dev-a"]["last_change"], None)

    def test_index_and_file_paths_agree(self) -> None:
        before = _payload(_get(self.root, "/api/backups?month=2026-11"))
        rebuild_index(self.root, all_days=True)
        after = _payload(_get(self.root, "/api/backups?month=2026-11"))
        self.assertEqual(before["devices"], after["devices"])

    def test_stale_index_day_falls_back_to_analysis_file(self) -> None:
        rebuild_index(self.root, all_days=True)
        # analysis.json written after the index was rebuilt.
        r = _Root(self.root)
        r.collected("2026-11-05", "dev-a", _CFG_BODY + b"!")
        r.analysis(
            "2026-11-05",
            [{"device_id": "dev-a", "backup_status": "changed", "backup_previous_date": "2026-11-03"}],
        )
        payload = _payload(_get(self.root, "/api/backups?month=2026-11"))
        cell = _cell(payload, "dev-a", "2026-11-05")
        self.assertEqual((cell["status"], cell["basis"]), ("changed", "analysis"))

    def test_change_summary_is_redacted(self) -> None:
        r = _Root(self.root)
        for n, summary in enumerate(_LEAKY_SUMMARIES, start=6):
            day = f"2026-11-{n:02d}"
            r.collected(day, "dev-b", f"b-{n}\n".encode())
            r.analysis(
                day,
                [
                    {
                        "device_id": "dev-b",
                        "backup_status": "changed",
                        "backup_previous_date": "2026-11-01",
                        "backup_change_summary": summary,
                    }
                ],
            )
        for rebuild in (False, True):
            if rebuild:
                rebuild_index(self.root, all_days=True)
            resp = _get(self.root, "/api/backups?month=2026-11")
            text = resp.body.decode("utf-8")
            for secret in _SECRETS:
                self.assertNotIn(secret, text)
            self.assertIn("敏感配置行已隐藏", _cell(_payload(resp), "dev-a", "2026-11-02")["change_summary"])

    def test_demo_root_never_downloadable(self) -> None:
        _write_json(self.root / "DEMO_MANIFEST.json", {"dataset": "demo", "sanitized": True})
        payload = _payload(_get(self.root, "/api/backups?month=2026-11"))
        self.assertEqual(payload["dataset"]["mode"], "demo")
        cells = [c for d in payload["devices"] for c in d["days"]]
        self.assertFalse(any(c["downloadable"] for c in cells))
        # Status still shows from analysis + config_backup.json bytes.
        a2 = _cell(payload, "dev-a", "2026-11-02")
        self.assertEqual((a2["status"], a2["bytes"]), ("changed", len(_CFG_BODY)))


class BackupDownloadTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.root = base / "root"
        self.root.mkdir()
        self.outside = base / "outside"
        self.outside.mkdir()
        (self.outside / "dev-a.cfg").write_bytes(b"outside secret\n")
        _fixture(self.root)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _assert_404(self, raw_path: str, code: str = "not_found") -> None:
        resp = _get(self.root, raw_path)
        self.assertEqual(resp.status, 404, raw_path)
        self.assertEqual(_payload(resp)["error"], code, raw_path)
        self.assertIsNone(resp.audit)

    def test_download_returns_exact_bytes_and_headers(self) -> None:
        resp = _get(self.root, "/export/backup/2026-11-02/dev-a.cfg")
        self.assertEqual(resp.status, 200)
        self.assertEqual(hashlib.sha256(resp.body).hexdigest(), hashlib.sha256(_CFG_BODY).hexdigest())
        self.assertEqual(resp.content_type, "text/plain; charset=utf-8")
        headers = dict(resp.extra_headers)
        self.assertEqual(headers["Content-Disposition"], 'attachment; filename="dev-a_2026-11-02.cfg"')
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(resp.audit, ("dev-a", "2026-11-02", len(_CFG_BODY)))

    def test_query_string_is_ignored(self) -> None:
        resp = _get(self.root, "/export/backup/2026-11-02/dev-a.cfg?path=../../outside/dev-a.cfg&date=2026-11-01")
        self.assertEqual(resp.body, _CFG_BODY)
        self._assert_404("/export/backup/?path=2026-11-02/dev-a.cfg")

    def test_rejections(self) -> None:
        for raw in (
            "/export/backup/2026-11-03/dev-old.cfg",  # on disk, not in inventory
            "/export/backup/2026-11-02/../../docs/device-inventory.json",
            "/export/backup/2026-11-02/%2e%2e%2f%2e%2e%2fdocs%2fdevice-inventory.json",
            "/export/backup/2026-11-02/%2e%2e%5c%2e%2e%5cdev-a.cfg",
            "/export/backup/2026-11-02/%252e%252e%252fdev-a.cfg",
            "/export/backup/2026-11-02/dev-a.cfg%00.cfg",
            "/export/backup/2026-02-30/dev-a.cfg",
            "/export/backup/2026-13-01/dev-a.cfg",
            "/export/backup/20261102/dev-a.cfg",
            "/export/backup/2026-11-02/dev-a.txt",
            "/export/backup/2026-11-02/.cfg",
            "/export/backup/2026-11-02/dev a.cfg",
            "/export/backup/2026-11-02/x/dev-a.cfg",
            "/export/backup/2026-11-02",
            "/export/backup",
            "/export/backup//dev-a.cfg",
        ):
            self._assert_404(raw)

    def test_missing_and_empty_files(self) -> None:
        self._assert_404("/export/backup/2026-11-04/dev-a.cfg", "export_missing")
        empty = self.root / "backups" / "2026-11-05" / "dev-a.cfg"
        empty.parent.mkdir(parents=True)
        empty.write_bytes(b"")
        self._assert_404("/export/backup/2026-11-05/dev-a.cfg", "export_missing")
        (self.root / "backups" / "2026-11-06" / "dev-a.cfg").mkdir(parents=True)
        self._assert_404("/export/backup/2026-11-06/dev-a.cfg", "export_missing")

    def test_symlink_escape_is_refused(self) -> None:
        day_dir = self.root / "backups" / "2026-11-07"
        day_dir.mkdir(parents=True)
        try:
            (day_dir / "dev-a.cfg").symlink_to(self.outside / "dev-a.cfg")
            (self.root / "backups" / "2026-11-08").symlink_to(self.outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not available")
        self._assert_404("/export/backup/2026-11-07/dev-a.cfg", "export_missing")
        self._assert_404("/export/backup/2026-11-08/dev-a.cfg", "export_missing")

    def test_demo_root_download_disabled(self) -> None:
        _write_json(self.root / "DEMO_MANIFEST.json", {"dataset": "demo"})
        self._assert_404("/export/backup/2026-11-02/dev-a.cfg", "backup_download_disabled")

    def test_other_exports_unchanged(self) -> None:
        self._assert_404("/export/backups.cfg")
        self._assert_404("/export/daily_inspection.html?date=2026-11-02", "export_missing")

    def test_access_line_has_no_body(self) -> None:
        line = backup_access_line(("dev-a", "2026-11-02", 42), "10.1.2.3")
        self.assertRegex(
            line,
            r"^backup-download time=\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} device=dev-a date=2026-11-02 ip=10.1.2.3 bytes=42$",
        )

    def test_served_download_logs_one_line(self) -> None:
        httpd = serve(self.root, port=0)
        host, port = httpd.server_address[:2]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                thread.start()
                url = f"http://{host}:{port}/export/backup/2026-11-02/dev-a.cfg"
                req = urllib.request.Request(url, headers={"X-Real-IP": "172.16.9.9"})
                with urllib.request.urlopen(req) as resp:
                    body = resp.read()
                    self.assertEqual(resp.headers["Cache-Control"], "no-store")
                    self.assertEqual(resp.headers["X-Content-Type-Options"], "nosniff")
                    self.assertEqual(resp.headers["Content-Length"], str(len(_CFG_BODY)))
                bogus = urllib.request.Request(url, headers={"X-Real-IP": "not-an-ip forged=1"})
                with urllib.request.urlopen(bogus) as resp:
                    resp.read()
                with self.assertRaises(urllib.error.HTTPError):
                    urllib.request.urlopen(f"http://{host}:{port}/export/backup/2026-11-04/dev-a.cfg")
        finally:
            httpd.shutdown()
            httpd.server_close()
        self.assertEqual(body, _CFG_BODY)
        lines = [ln for ln in err.getvalue().splitlines() if ln]
        self.assertEqual(len(lines), 2, lines)
        self.assertIn("device=dev-a date=2026-11-02 ip=172.16.9.9 bytes=", lines[0])
        self.assertIn("ip=127.0.0.1", lines[1])
        self.assertNotIn("PubComm42", err.getvalue())


if __name__ == "__main__":
    unittest.main()
