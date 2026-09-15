"""LAN-44 cockpit SQLite index: temp-dir fixtures, no SSH, no --all collect."""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.cockpit.cli import main  # noqa: E402
from aion.cockpit.index import connect_index, rebuild_index  # noqa: E402
from aion.paths import cockpit_index_file  # noqa: E402


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_text(path: Path, text: str = "x\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _sample_day(root: Path, day: str) -> None:
    _write_json(
        root / "data" / day / "summary_basic.json",
        {
            "profile": "basic",
            "eligible_count": 2,
            "attempted_count": 2,
            "succeeded_count": 1,
            "failed_count": 1,
            "devices": [
                {"device_id": "dev-01", "status": "ok", "message": "OK"},
                {"device_id": "dev-02", "status": "fail", "message": "SSH timeout"},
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
            "risk_level": "HIGH",
            "inspected": [
                {"device_id": "dev-01", "worst_severity": "P2"},
                {"device_id": "dev-02", "worst_severity": "P1"},
            ],
            "risks": [
                {"device_id": "dev-02", "severity": "P1", "code": "collect_fail"},
            ],
        },
    )
    _write_text(root / "reports" / day / "daily_inspection.html", "<html></html>\n")
    _write_text(root / "reports" / day / "registration.xlsx", "xlsx-bytes")
    # Must never land in SQLite.
    _write_text(
        root / "raw" / day / "dev-01" / "display_version.txt",
        "SECRET-RAW-BODY-SHOULD-NOT-INDEX",
    )
    _write_text(
        root / "backups" / day / "dev-01.cfg",
        "sysname SECRET-CFG-SHOULD-NOT-INDEX\n",
    )


def _query_day(index_path: Path, day: str) -> sqlite3.Row:
    conn = sqlite3.connect(str(index_path))
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute("SELECT * FROM day_index WHERE day = ?", (day,)).fetchone()
        assert row is not None
        return row
    finally:
        conn.close()


def _query_devices(index_path: Path, day: str) -> dict[str, sqlite3.Row]:
    conn = sqlite3.connect(str(index_path))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT * FROM device_index WHERE day = ? ORDER BY device_id",
            (day,),
        ).fetchall()
        return {row["device_id"]: row for row in rows}
    finally:
        conn.close()


class TestCockpitIndexRebuild(unittest.TestCase):
    def test_date_indexes_summary_and_report_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _sample_day(root, "2026-09-15")
            code = main(["--date", "2026-09-15", "--root", str(root)])
            self.assertEqual(code, 0)
            index_path = cockpit_index_file(root)
            self.assertTrue(index_path.is_file())
            day_row = _query_day(index_path, "2026-09-15")
            self.assertEqual(day_row["data_present"], 1)
            self.assertEqual(day_row["basic_eligible"], 2)
            self.assertEqual(day_row["basic_attempted"], 2)
            self.assertEqual(day_row["basic_succeeded"], 1)
            self.assertEqual(day_row["basic_failed"], 1)
            self.assertEqual(day_row["standard_eligible"], 2)
            self.assertEqual(day_row["standard_attempted"], 1)
            self.assertEqual(day_row["standard_succeeded"], 1)
            self.assertEqual(day_row["standard_failed"], 0)
            self.assertEqual(day_row["has_analysis_json"], 1)
            self.assertEqual(day_row["has_daily_inspection_html"], 1)
            self.assertEqual(day_row["has_registration_xlsx"], 1)
            devices = _query_devices(index_path, "2026-09-15")
            self.assertEqual(devices["dev-01"]["basic_status"], "ok")
            self.assertEqual(devices["dev-01"]["standard_status"], "ok")
            self.assertEqual(devices["dev-01"]["risk_level"], "P2")
            self.assertEqual(devices["dev-02"]["basic_status"], "fail")
            self.assertEqual(devices["dev-02"]["standard_status"], "skipped")
            self.assertEqual(devices["dev-02"]["risk_level"], "P1")
            blob = index_path.read_bytes()
            self.assertNotIn(b"SECRET-RAW-BODY-SHOULD-NOT-INDEX", blob)
            self.assertNotIn(b"SECRET-CFG-SHOULD-NOT-INDEX", blob)

    def test_missing_data_day_exits_0_and_records_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code = main(["--date", "2026-01-01", "--root", str(root)])
            self.assertEqual(code, 0)
            day_row = _query_day(cockpit_index_file(root), "2026-01-01")
            self.assertEqual(day_row["data_present"], 0)
            self.assertEqual(day_row["reports_present"], 0)
            self.assertIsNone(day_row["basic_eligible"])
            self.assertEqual(day_row["has_analysis_json"], 0)
            devices = _query_devices(cockpit_index_file(root), "2026-01-01")
            self.assertEqual(devices, {})

    def test_rebuild_same_day_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _sample_day(root, "2026-09-15")
            self.assertEqual(main(["--date", "2026-09-15", "--root", str(root)]), 0)
            self.assertEqual(main(["--date", "2026-09-15", "--root", str(root)]), 0)
            conn = sqlite3.connect(str(cockpit_index_file(root)))
            try:
                days = conn.execute("SELECT COUNT(*) FROM day_index").fetchone()[0]
                devices = conn.execute("SELECT COUNT(*) FROM device_index").fetchone()[0]
            finally:
                conn.close()
            self.assertEqual(days, 1)
            self.assertEqual(devices, 2)

    def test_all_days_scans_data_and_reports_and_prunes_gone_days(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _sample_day(root, "2026-09-10")
            _write_json(root / "reports" / "2026-09-12" / "analysis.json", {"inspected": []})
            self.assertEqual(main(["--all-days", "--root", str(root)]), 0)
            conn = sqlite3.connect(str(cockpit_index_file(root)))
            try:
                days = {
                    row[0]
                    for row in conn.execute("SELECT day FROM day_index").fetchall()
                }
            finally:
                conn.close()
            self.assertEqual(days, {"2026-09-10", "2026-09-12"})
            report_only = _query_day(cockpit_index_file(root), "2026-09-12")
            self.assertEqual(report_only["data_present"], 0)
            self.assertEqual(report_only["has_analysis_json"], 1)

            rebuild_index(root, day=date(2026, 1, 1))
            self.assertEqual(main(["--all-days", "--root", str(root)]), 0)
            conn = sqlite3.connect(str(cockpit_index_file(root)))
            try:
                days = {
                    row[0]
                    for row in conn.execute("SELECT day FROM day_index").fetchall()
                }
            finally:
                conn.close()
            self.assertEqual(days, {"2026-09-10", "2026-09-12"})

    def test_corrupt_db_is_recreated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _sample_day(root, "2026-09-15")
            path = cockpit_index_file(root)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"this is not sqlite")
            conn = connect_index(path)
            try:
                version = conn.execute(
                    "SELECT value FROM schema_meta WHERE key = 'version'"
                ).fetchone()[0]
            finally:
                conn.close()
            self.assertEqual(version, "1")
            self.assertEqual(main(["--date", "2026-09-15", "--root", str(root)]), 0)
            self.assertEqual(_query_day(path, "2026-09-15")["basic_succeeded"], 1)

    def test_invalid_date_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code = main(["--date", "2026/09/15", "--root", tmp])
            self.assertEqual(code, 2)

    def test_date_and_all_days_conflict_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code = main(["--date", "2026-09-15", "--all-days", "--root", tmp])
            self.assertEqual(code, 2)

    def test_no_analysis_leaves_risk_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "data" / "2026-09-01" / "summary_basic.json",
                {
                    "eligible_count": 1,
                    "attempted_count": 1,
                    "succeeded_count": 1,
                    "failed_count": 0,
                    "devices": [{"device_id": "dev-09", "status": "ok"}],
                },
            )
            self.assertEqual(main(["--date", "2026-09-01", "--root", str(root)]), 0)
            devices = _query_devices(cockpit_index_file(root), "2026-09-01")
            self.assertIsNone(devices["dev-09"]["risk_level"])
            self.assertEqual(
                _query_day(cockpit_index_file(root), "2026-09-01")["has_analysis_json"],
                0,
            )


if __name__ == "__main__":
    unittest.main()
