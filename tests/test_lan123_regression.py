"""LAN-123 regression tests: SQLite WAL concurrency, read-only connections,
schema v1/v2 compatibility, lazy loading of analysis.json, and risk semantics.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
_TESTS = Path(__file__).resolve().parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
if str(_TESTS) not in sys.path:
    sys.path.insert(0, str(_TESTS))

from aion.cockpit.index import (  # noqa: E402
    SCHEMA_VERSION,
    connect_index,
    is_valid_analysis,
    rebuild_day,
    rebuild_index,
)
from aion.cockpit.queries import (  # noqa: E402
    get_schema_version,
    load_day,
    load_devices,
    open_index_readonly,
)
from aion.cockpit.deck import assemble_device_trend  # noqa: E402
from aion.cockpit.read_model import (  # noqa: E402
    assemble_day,
    assemble_device_day,
    assemble_history,
    load_analysis,
)
from aion.paths import cockpit_index_file  # noqa: E402

from test_cockpit_api import _inventory, _normal_day, _write_json  # noqa: E402


class TestSqliteReadOnlyAndConcurrency(unittest.TestCase):
    """P0: Verify read-only SQLite open behavior and connection lifecycle."""

    def test_readonly_delete_mode_sqlite_opens_successfully(self) -> None:
        """DELETE-mode database must open via open_index_readonly without attempting journal_mode write."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "delete_mode.sqlite"
            conn = sqlite3.connect(str(db_path))
            conn.execute("PRAGMA journal_mode=DELETE;")
            conn.execute(
                "CREATE TABLE day_index (day TEXT PRIMARY KEY, has_daily_inspection_html INTEGER, has_registration_xlsx INTEGER);"
            )
            conn.execute(
                "INSERT INTO day_index VALUES ('2026-09-15', 1, 1);"
            )
            conn.commit()
            conn.close()

            ro = open_index_readonly(db_path)
            self.assertIsNotNone(ro)
            assert ro is not None
            try:
                row = ro.execute("SELECT day FROM day_index").fetchone()
                self.assertEqual(row["day"], "2026-09-15")
                mode = ro.execute("PRAGMA journal_mode;").fetchone()[0]
                self.assertEqual(mode.lower(), "delete")
            finally:
                ro.close()

    def test_readonly_wal_mode_sqlite_opens_successfully(self) -> None:
        """WAL-mode database must open via open_index_readonly and read data."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "wal_mode.sqlite"
            conn = connect_index(db_path)
            mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            self.assertEqual(mode.lower(), "wal")
            conn.close()

            ro = open_index_readonly(db_path)
            self.assertIsNotNone(ro)
            assert ro is not None
            try:
                mode = ro.execute("PRAGMA journal_mode;").fetchone()[0]
                self.assertEqual(mode.lower(), "wal")
            finally:
                ro.close()

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                     "POSIX directory permissions; root ignores them")
    def test_rebuilt_index_opens_readonly_from_unwritable_directory(self) -> None:
        """LAN-172: a rebuilt index must open with ?mode=ro when the reader cannot write its directory."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(root / "docs" / "device-inventory.json", _inventory())
            _normal_day(root, "2026-09-15")
            result = rebuild_index(root, all_days=True)
            index_dir = result.index_path.parent
            self.assertEqual(
                sorted(p.name for p in index_dir.iterdir() if p.name.startswith(result.index_path.name)),
                [result.index_path.name],
            )
            os.chmod(index_dir, 0o555)
            try:
                ro = open_index_readonly(result.index_path)
                self.assertIsNotNone(ro)
                assert ro is not None
                try:
                    self.assertEqual(ro.execute("PRAGMA journal_mode;").fetchone()[0].lower(), "delete")
                    self.assertIsNotNone(ro.execute("SELECT day FROM day_index").fetchone())
                finally:
                    ro.close()
            finally:
                os.chmod(index_dir, 0o755)

    def test_readonly_connection_does_not_modify_journal_mode(self) -> None:
        """open_index_readonly must not attempt to execute PRAGMA journal_mode=WAL."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "plain.sqlite"
            conn = sqlite3.connect(str(db_path))
            conn.execute("CREATE TABLE day_index (day TEXT PRIMARY KEY);")
            conn.commit()
            conn.close()

            ro = open_index_readonly(db_path)
            self.assertIsNotNone(ro)
            assert ro is not None
            try:
                current_mode = ro.execute("PRAGMA journal_mode;").fetchone()[0]
                self.assertEqual(current_mode.lower(), "delete")
            finally:
                ro.close()

    def test_exception_path_closes_connection_without_leak(self) -> None:
        """On exception inside open_index_readonly, the connection handle must be closed cleanly."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "corrupt.sqlite"
            db_path.write_bytes(b"corrupt header not sqlite")

            ro = open_index_readonly(db_path)
            self.assertIsNone(ro)
            # On Windows, unlinking succeeds only if no process holds an open handle.
            db_path.unlink()
            self.assertFalse(db_path.exists())


class TestSchemaCompatibility(unittest.TestCase):
    """P1: Schema v1 -> v2 compatibility: old DB must not cause HTTP 500 or crash queries."""

    def test_v1_database_backward_compatibility(self) -> None:
        """A v1 database without v2 columns must be readable by load_devices and load_day without error."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = cockpit_index_file(root)
            db_path.parent.mkdir(parents=True, exist_ok=True)

            conn = sqlite3.connect(str(db_path))
            conn.execute(
                "CREATE TABLE schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
            )
            conn.execute("INSERT INTO schema_meta VALUES ('version', '1');")
            conn.execute(
                """
                CREATE TABLE day_index (
                  day TEXT PRIMARY KEY,
                  data_present INTEGER NOT NULL DEFAULT 0,
                  reports_present INTEGER NOT NULL DEFAULT 0,
                  basic_eligible INTEGER,
                  basic_attempted INTEGER,
                  basic_succeeded INTEGER,
                  basic_failed INTEGER,
                  standard_eligible INTEGER,
                  standard_attempted INTEGER,
                  standard_succeeded INTEGER,
                  standard_failed INTEGER,
                  has_analysis_json INTEGER NOT NULL DEFAULT 0,
                  has_daily_inspection_html INTEGER NOT NULL DEFAULT 0,
                  has_registration_xlsx INTEGER NOT NULL DEFAULT 0,
                  rebuilt_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE device_index (
                  day TEXT NOT NULL,
                  device_id TEXT NOT NULL,
                  basic_status TEXT,
                  standard_status TEXT,
                  risk_level TEXT,
                  PRIMARY KEY (day, device_id)
                );
                """
            )
            conn.execute(
                "INSERT INTO day_index (day, rebuilt_at) VALUES ('2026-09-15', '2026-09-15 12:00:00');"
            )
            conn.execute(
                "INSERT INTO device_index VALUES ('2026-09-15', 'dev-01', 'ok', 'ok', 'P1');"
            )
            conn.commit()
            conn.close()

            # Read-only query checks
            ro = open_index_readonly(db_path)
            self.assertIsNotNone(ro)
            assert ro is not None
            try:
                ver = get_schema_version(ro)
                self.assertEqual(ver, 1)
                day_row = load_day(ro, "2026-09-15")
                self.assertIsNotNone(day_row)
                assert day_row is not None
                self.assertEqual(day_row["day"], "2026-09-15")

                # Must not raise "no such column: inspected"
                devices = load_devices(ro, "2026-09-15")
                self.assertIsNotNone(devices)
                assert devices is not None
                self.assertEqual(len(devices), 1)
                self.assertEqual(devices[0]["device_id"], "dev-01")
                self.assertEqual(devices[0]["risk_level"], "P1")
            finally:
                ro.close()

            # Now test assemble_day fallback behavior on v1 database
            _normal_day(root, "2026-09-15")
            summary = assemble_day(root, date(2026, 9, 15), load_details=False)
            self.assertEqual(summary.date, "2026-09-15")
            self.assertTrue(summary.has_analysis)
            self.assertIsNotNone(summary.high_risk)
            # Confirms no crash occurred and data was loaded gracefully from analysis fallback
            self.assertGreater(len(summary.devices), 0)


class TestLazyLoadingAndRiskPreservation(unittest.TestCase):
    """P1: the fleet / day list path must not eager-load analysis.json, while preserving full risks data contract."""

    def test_assemble_day_default_does_not_read_analysis_json(self) -> None:
        """With v2 index present, assemble_day(load_details=False) must NOT call load_analysis."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root, "2026-09-15")
            rebuild_index(root, day=date(2026, 9, 15))

            with patch("aion.cockpit.read_model.load_analysis") as mock_load:
                summary = assemble_day(root, date(2026, 9, 15), load_details=False)
                mock_load.assert_not_called()

            self.assertEqual(summary.date, "2026-09-15")
            self.assertTrue(summary.has_analysis)
            self.assertEqual(summary.healthy_devices, 3)
            self.assertEqual(summary.healthy_rate, 60)
            self.assertEqual(summary.analysis_risk_level, "CRITICAL")
            self.assertIsNotNone(summary.high_risk)
            assert summary.high_risk is not None
            self.assertGreaterEqual(summary.high_risk, 1)

    def test_detail_day_calls_load_analysis_when_load_details_true(self) -> None:
        """The detail path (assemble_day load_details=True) loads analysis once."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root, "2026-09-15")
            rebuild_index(root, day=date(2026, 9, 15))

            with patch("aion.cockpit.read_model.load_analysis", wraps=load_analysis) as mock_load:
                summary = assemble_day(root, date(2026, 9, 15), load_details=True)
                mock_load.assert_called_once()
            dev = next((d for d in summary.devices if d.device_id == "dev-ok"), None)
            self.assertIsNotNone(dev)
            assert dev is not None
            self.assertEqual(dev.device_id, "dev-ok")

    def test_api_day_preserves_risks_data_from_index(self) -> None:
        """Even without loading analysis.json, the day list retains full risks for each device."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = "2026-09-15"
            _normal_day(root, day)
            # Add a specific risk to dev-p0 in analysis.json
            analysis_file = root / "reports" / day / "analysis.json"
            analysis_data = json.loads(analysis_file.read_text(encoding="utf-8"))
            analysis_data["risks"] = [
                {
                    "device_id": "dev-p0",
                    "severity": "P0",
                    "code": "power_supply_fail",
                    "problem": "Power supply 2 failed",
                    "recommendation": "Replace power supply",
                }
            ]
            _write_json(analysis_file, analysis_data)
            rebuild_index(root, day=date(2026, 9, 15))

            # assemble_day with load_details=False (the /api/fleet code path)
            with patch("aion.cockpit.read_model.load_analysis") as mock_load:
                summary = assemble_day(root, date(2026, 9, 15), load_details=False)
                mock_load.assert_not_called()

            p0_dev = next(d for d in summary.devices if d.device_id == "dev-p0")
            self.assertEqual(len(p0_dev.risks), 1)
            self.assertEqual(p0_dev.risks[0].severity, "P0")
            self.assertEqual(p0_dev.risks[0].code, "power_supply_fail")
            self.assertEqual(p0_dev.risks[0].problem, "Power supply 2 failed")


class TestAnalysisSemanticsAndFallback(unittest.TestCase):
    """P0/P1: Analysis corruption semantics and SQLite failure fallback."""

    def test_corrupt_analysis_json_not_downgraded_to_zero_risk_or_healthy(self) -> None:
        """Corrupt analysis.json must yield has_analysis=False and high_risk=None (NOT 0)."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = "2026-09-15"
            _normal_day(root, day)
            # Corrupt analysis.json
            analysis_file = root / "reports" / day / "analysis.json"
            analysis_file.write_bytes(b"INVALID JSON {not a dict")

            rebuild_index(root, day=date(2026, 9, 15))
            summary = assemble_day(root, date(2026, 9, 15), load_details=False)

            self.assertFalse(summary.has_analysis)
            self.assertIsNone(summary.high_risk)
            self.assertIsNone(summary.info)
            self.assertIsNone(summary.risk_total)
            self.assertIsNone(summary.healthy_devices)
            self.assertIsNone(summary.healthy_rate)
            self.assertIsNone(summary.analysis_risk_level)
            self.assertNotEqual(summary.high_risk, 0)

    def test_sqlite_failure_falls_back_to_analysis_json(self) -> None:
        """When SQLite index is unreadable, assemble_day must fall back to filesystem analysis.json."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root, "2026-09-15")
            # Do not create index or corrupt it
            db_path = cockpit_index_file(root)
            db_path.parent.mkdir(parents=True, exist_ok=True)
            db_path.write_bytes(b"corrupted sqlite")

            summary = assemble_day(root, date(2026, 9, 15), load_details=False)
            self.assertTrue(summary.has_analysis)
            # Devices must not all be 'not_run'
            ok_dev = next(d for d in summary.devices if d.device_id == "dev-ok")
            self.assertNotEqual(ok_dev.status, "not_run")
            self.assertEqual(ok_dev.status, "healthy")

    def test_compact_inspected_projection_in_index(self) -> None:
        """device_index.inspected must store only projected read_model keys, not raw dumps."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = "2026-09-15"
            _normal_day(root, day)
            analysis_file = root / "reports" / day / "analysis.json"
            analysis_data = json.loads(analysis_file.read_text(encoding="utf-8"))
            # Add huge raw payload that should NOT be in the projection
            analysis_data["inspected"][0]["huge_raw_cli_dump"] = "X" * 10000
            _write_json(analysis_file, analysis_data)

            rebuild_index(root, day=date(2026, 9, 15))

            conn = sqlite3.connect(str(cockpit_index_file(root)))
            try:
                row = conn.execute(
                    "SELECT inspected FROM device_index WHERE day = ? AND device_id = ?",
                    (day, "dev-ok"),
                ).fetchone()
                self.assertIsNotNone(row)
                inspected_dict = json.loads(row[0])
                self.assertNotIn("huge_raw_cli_dump", inspected_dict)
                self.assertIn("cpu_percent", inspected_dict)
            finally:
                conn.close()

    def test_assemble_device_day_derives_risk_level_from_risk_rows_when_index_absent(self) -> None:
        """When index_row and inspected_row lack worst_severity, risk_level and critical status are derived from risk_rows."""
        dev_p0 = assemble_device_day(
            day=date(2026, 9, 15),
            device_id="dev-test",
            data_present=True,
            reports_present=True,
            inventory_row={"id": "dev-test"},
            index_row=None,
            inspected_row=None,
            risk_rows=[{"severity": "P0", "code": "core_fail", "problem": "Power failed"}],
            warning_rows=[],
        )
        self.assertEqual(dev_p0.risk_level, "P0")
        self.assertEqual(dev_p0.status, "critical")

        dev_p1 = assemble_device_day(
            day=date(2026, 9, 15),
            device_id="dev-test",
            data_present=True,
            reports_present=True,
            inventory_row={"id": "dev-test"},
            index_row=None,
            inspected_row=None,
            risk_rows=[{"severity": "P1", "code": "fan_fail", "problem": "Fan failed"}],
            warning_rows=[],
        )
        self.assertEqual(dev_p1.risk_level, "P1")
        self.assertEqual(dev_p1.status, "warning")

    def test_connect_index_retry_failure_closes_connection(self) -> None:
        """If _ensure_schema fails on connect_index retry, the newly opened conn must be cleanly closed."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "retry_fail.sqlite"
            db_path.write_bytes(b"corrupt file triggering retry")

            with patch("aion.cockpit.index._ensure_schema", side_effect=sqlite3.DatabaseError("schema exploded")):
                with self.assertRaises(sqlite3.DatabaseError):
                    connect_index(db_path)

            # On Windows, deleting the file succeeds only if no process holds an open handle.
            db_path.unlink()
            self.assertFalse(db_path.exists())

    def test_assemble_history_and_device_trend_with_shared_connection(self) -> None:
        """assemble_history and the device trend work across dates on one shared connection."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root, "2026-09-15")
            rebuild_index(root, day=date(2026, 9, 15))

            history = assemble_history(root, date(2026, 9, 15), days=3)
            self.assertEqual(history["end"], "2026-09-15")
            self.assertEqual(len(history["days"]), 3)
            self.assertGreater(len(history["devices"]), 0)

            dev_hist = assemble_device_trend(root, "dev-ok", date(2026, 9, 15), 3)
            self.assertIsNotNone(dev_hist)
            assert dev_hist is not None
            self.assertEqual(dev_hist["device_id"], "dev-ok")
            self.assertEqual(len(dev_hist["points"]), 3)


    def test_transient_lock_does_not_trigger_destructive_recovery(self) -> None:
        """Transient SQLite error (e.g. database is locked) must NOT call _remove_db_files, must not delete DB, and must propagate."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "locked.sqlite"
            conn = connect_index(db_path)
            conn.close()
            self.assertTrue(db_path.exists())

            with patch("aion.cockpit.index._remove_db_files") as mock_remove:
                with patch(
                    "sqlite3.connect",
                    side_effect=sqlite3.OperationalError("database is locked"),
                ):
                    with self.assertRaises(sqlite3.OperationalError):
                        connect_index(db_path)
                mock_remove.assert_not_called()
            self.assertTrue(db_path.exists())

            # Also verify 'database is busy'
            with patch("aion.cockpit.index._remove_db_files") as mock_remove:
                with patch(
                    "sqlite3.connect",
                    side_effect=sqlite3.OperationalError("database is busy"),
                ):
                    with self.assertRaises(sqlite3.OperationalError):
                        connect_index(db_path)
                mock_remove.assert_not_called()
            self.assertTrue(db_path.exists())

    def test_syntactically_valid_malformed_analysis_semantics(self) -> None:
        """Malformed analysis payloads ({}, {'inspected': 'bad'}, {'risks': 123}, {'parse_warnings': 'invalid'})
        must not produce false healthy devices or false 0-risk counts."""
        malformed_payloads = [
            {},
            {"inspected": "bad"},
            {"risks": 123},
            {"parse_warnings": "invalid"},
            {"inspected": [{"device_id": "dev-01"}], "risks": 123},
        ]
        for payload in malformed_payloads:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                day = "2026-09-15"
                _write_json(
                    root / "docs" / "device-inventory.json",
                    [
                        {
                            "id": "dev-01",
                            "hostname": "SW-01",
                            "management_ip": "10.0.0.1",
                            "vendor": "Huawei",
                            "role": "access",
                            "site": "SITE-A",
                            "enabled": True,
                        }
                    ],
                )
                analysis_file = root / "reports" / day / "analysis.json"
                _write_json(analysis_file, payload)

                rebuild_index(root, day=date(2026, 9, 15))
                summary = assemble_day(root, date(2026, 9, 15), load_details=False)

                self.assertFalse(summary.has_analysis)
                self.assertIsNone(summary.high_risk)
                self.assertIsNone(summary.info)
                self.assertIsNone(summary.risk_total)
                self.assertIsNone(summary.healthy_devices)
                self.assertIsNone(summary.healthy_rate)
                self.assertIsNone(summary.analysis_risk_level)
                self.assertNotEqual(summary.high_risk, 0)
                self.assertNotEqual(summary.day_status, "healthy")
                dev = next(d for d in summary.devices if d.device_id == "dev-01")
                self.assertNotEqual(dev.status, "healthy")

    def test_v1_to_v2_migration_preserves_historical_index(self) -> None:
        """Ordinary --date rebuild on a v1 database must upgrade schema without wiping historical days."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            index_path = cockpit_index_file(root)
            index_path.parent.mkdir(parents=True, exist_ok=True)

            conn = sqlite3.connect(str(index_path))
            conn.execute(
                "CREATE TABLE schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
            )
            conn.execute("INSERT INTO schema_meta VALUES ('version', '1');")
            conn.execute(
                """
                CREATE TABLE day_index (
                  day TEXT PRIMARY KEY,
                  data_present INTEGER NOT NULL DEFAULT 0,
                  reports_present INTEGER NOT NULL DEFAULT 0,
                  basic_eligible INTEGER,
                  basic_attempted INTEGER,
                  basic_succeeded INTEGER,
                  basic_failed INTEGER,
                  standard_eligible INTEGER,
                  standard_attempted INTEGER,
                  standard_succeeded INTEGER,
                  standard_failed INTEGER,
                  has_analysis_json INTEGER NOT NULL DEFAULT 0,
                  has_daily_inspection_html INTEGER NOT NULL DEFAULT 0,
                  has_registration_xlsx INTEGER NOT NULL DEFAULT 0,
                  rebuilt_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE device_index (
                  day TEXT NOT NULL,
                  device_id TEXT NOT NULL,
                  basic_status TEXT,
                  standard_status TEXT,
                  risk_level TEXT,
                  PRIMARY KEY (day, device_id)
                );
                """
            )
            for d in ("2026-09-10", "2026-09-11", "2026-09-12", "2026-09-15"):
                conn.execute(
                    "INSERT INTO day_index (day, rebuilt_at) VALUES (?, ?);",
                    (d, f"{d} 12:00:00"),
                )
                conn.execute(
                    "INSERT INTO device_index VALUES (?, 'dev-01', 'ok', 'ok', 'P1');",
                    (d,),
                )
            conn.commit()
            conn.close()

            _normal_day(root, "2026-09-15")

            # Execute ordinary single-day rebuild (--date 2026-09-15)
            rebuild_index(root, day=date(2026, 9, 15))

            conn = sqlite3.connect(str(index_path))
            try:
                ver = conn.execute(
                    "SELECT value FROM schema_meta WHERE key = 'version'"
                ).fetchone()[0]
                self.assertEqual(ver, "3")

                days = [
                    row[0]
                    for row in conn.execute(
                        "SELECT day FROM day_index ORDER BY day"
                    ).fetchall()
                ]
                self.assertEqual(
                    days,
                    ["2026-09-10", "2026-09-11", "2026-09-12", "2026-09-15"],
                )

                dev_days = [
                    row[0]
                    for row in conn.execute(
                        "SELECT DISTINCT day FROM device_index ORDER BY day"
                    ).fetchall()
                ]
                self.assertEqual(
                    dev_days,
                    ["2026-09-10", "2026-09-11", "2026-09-12", "2026-09-15"],
                )

                row_15 = conn.execute(
                    "SELECT high_risk_count, healthy_devices, healthy_rate FROM day_index WHERE day = '2026-09-15'"
                ).fetchone()
                self.assertIsNotNone(row_15[0])
                self.assertEqual((row_15[1], row_15[2]), (3, 60))
            finally:
                conn.close()

    def test_malformed_v2_projection_missing_column_falls_back_to_filesystem(self) -> None:
        """When device_index schema is incomplete (e.g. missing risks column), assemble_day falls back to filesystem."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = "2026-09-15"
            _normal_day(root, day)
            analysis_file = root / "reports" / day / "analysis.json"
            analysis_data = json.loads(analysis_file.read_text(encoding="utf-8"))
            analysis_data["risks"] = [
                {
                    "device_id": "dev-p0",
                    "severity": "P0",
                    "code": "core_fail",
                    "problem": "Core power supply failed",
                }
            ]
            _write_json(analysis_file, analysis_data)
            rebuild_index(root, day=date(2026, 9, 15))

            # Simulate incomplete device_index schema (missing 'risks' column)
            conn = sqlite3.connect(str(cockpit_index_file(root)))
            conn.execute("ALTER TABLE device_index DROP COLUMN risks;")
            conn.commit()
            conn.close()

            summary = assemble_day(root, date(2026, 9, 15), load_details=False)
            self.assertTrue(summary.has_analysis)
            p0_dev = next(d for d in summary.devices if d.device_id == "dev-p0")
            self.assertEqual(p0_dev.risk_level, "P0")
            self.assertEqual(p0_dev.status, "critical")
            self.assertNotEqual(p0_dev.status, "healthy")
            self.assertEqual(len(p0_dev.risks), 1)

    def test_malformed_v2_projection_corrupt_json_falls_back_to_filesystem(self) -> None:
        """When device_index contains malformed JSON in risks projection, assemble_day falls back to filesystem."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = "2026-09-15"
            _normal_day(root, day)
            analysis_file = root / "reports" / day / "analysis.json"
            analysis_data = json.loads(analysis_file.read_text(encoding="utf-8"))
            analysis_data["risks"] = [
                {
                    "device_id": "dev-p0",
                    "severity": "P0",
                    "code": "core_fail",
                    "problem": "Core power supply failed",
                }
            ]
            _write_json(analysis_file, analysis_data)
            rebuild_index(root, day=date(2026, 9, 15))

            conn = sqlite3.connect(str(cockpit_index_file(root)))
            conn.execute(
                "UPDATE device_index SET risks = 'CORRUPTED JSON {bad' WHERE device_id = 'dev-p0'"
            )
            conn.commit()
            conn.close()

            summary = assemble_day(root, date(2026, 9, 15), load_details=False)
            self.assertTrue(summary.has_analysis)
            p0_dev = next(d for d in summary.devices if d.device_id == "dev-p0")
            self.assertEqual(p0_dev.risk_level, "P0")
            self.assertEqual(p0_dev.status, "critical")
            self.assertNotEqual(p0_dev.status, "healthy")
            self.assertEqual(len(p0_dev.risks), 1)
            self.assertEqual(p0_dev.risks[0].severity, "P0")

    def test_operational_error_non_corruption_does_not_remove_db_files(self) -> None:
        """Non-corruption OperationalError (e.g. disk I/O error or disk full) must NOT delete DB files."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "io_err.sqlite"
            conn = connect_index(db_path)
            conn.close()
            self.assertTrue(db_path.exists())

            with patch("aion.cockpit.index._remove_db_files") as mock_remove:
                with patch(
                    "sqlite3.connect",
                    side_effect=sqlite3.OperationalError("disk I/O error"),
                ):
                    with self.assertRaises(sqlite3.OperationalError):
                        connect_index(db_path)
                mock_remove.assert_not_called()
            self.assertTrue(db_path.exists())

            with patch("aion.cockpit.index._remove_db_files") as mock_remove:
                with patch(
                    "sqlite3.connect",
                    side_effect=sqlite3.OperationalError("database or disk is full"),
                ):
                    with self.assertRaises(sqlite3.OperationalError):
                        connect_index(db_path)
                mock_remove.assert_not_called()
            self.assertTrue(db_path.exists())

    def test_confirmed_corruption_triggers_destructive_recovery(self) -> None:
        """Confirmed corruption (file is not a database) must trigger _remove_db_files and recreate."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "corrupted.sqlite"
            db_path.write_bytes(b"garbage not a valid sqlite database header at all")

            with patch("aion.cockpit.index._remove_db_files", wraps=connect_index.__globals__["_remove_db_files"]) as mock_remove:  # type: ignore[attr-defined]
                conn = connect_index(db_path)
                mock_remove.assert_called_once_with(db_path)
                conn.close()
            self.assertTrue(db_path.exists())

    def test_malformed_v2_projection_non_list_or_non_dict_risks_falls_back(self) -> None:
        """Valid JSON but wrong structure in risks projection (dict instead of list, or list of non-dicts) falls back to filesystem."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = "2026-09-15"
            _normal_day(root, day)
            analysis_file = root / "reports" / day / "analysis.json"
            analysis_data = json.loads(analysis_file.read_text(encoding="utf-8"))
            analysis_data["risks"] = [
                {
                    "device_id": "dev-p0",
                    "severity": "P0",
                    "code": "fan_failure",
                    "problem": "Fan failed",
                }
            ]
            _write_json(analysis_file, analysis_data)
            rebuild_index(root, day=date(2026, 9, 15))

            # Case A: risks is a JSON dict instead of list
            conn = sqlite3.connect(str(cockpit_index_file(root)))
            conn.execute(
                "UPDATE device_index SET risks = '{\"severity\": \"P0\"}' WHERE device_id = 'dev-p0'"
            )
            conn.commit()
            conn.close()

            summary = assemble_day(root, date(2026, 9, 15), load_details=False)
            self.assertTrue(summary.has_analysis)
            p0_dev = next(d for d in summary.devices if d.device_id == "dev-p0")
            self.assertEqual(p0_dev.risk_level, "P0")
            self.assertEqual(p0_dev.status, "critical")
            self.assertEqual(len(p0_dev.risks), 1)

            # Case B: risks is a JSON list of non-dicts
            conn = sqlite3.connect(str(cockpit_index_file(root)))
            conn.execute(
                "UPDATE device_index SET risks = '[\"not-a-dict\"]' WHERE device_id = 'dev-p0'"
            )
            conn.commit()
            conn.close()

            summary2 = assemble_day(root, date(2026, 9, 15), load_details=False)
            self.assertTrue(summary2.has_analysis)
            p0_dev2 = next(d for d in summary2.devices if d.device_id == "dev-p0")
            self.assertEqual(p0_dev2.risk_level, "P0")
            self.assertEqual(p0_dev2.status, "critical")
            self.assertEqual(len(p0_dev2.risks), 1)

    def test_fallback_preserves_existing_risk_level_when_analysis_json_absent(self) -> None:
        """When projection is invalid and analysis.json is absent, known risk_level from device_index is NOT lost."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data" / "2026-09-10").mkdir(parents=True)
            index_path = cockpit_index_file(root)
            index_path.parent.mkdir(parents=True, exist_ok=True)

            conn = sqlite3.connect(str(index_path))
            conn.execute("CREATE TABLE schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);")
            conn.execute("INSERT INTO schema_meta VALUES ('version', '1');")
            conn.execute(
                """
                CREATE TABLE day_index (
                  day TEXT PRIMARY KEY, data_present INTEGER NOT NULL DEFAULT 0, reports_present INTEGER NOT NULL DEFAULT 0,
                  basic_eligible INTEGER, basic_attempted INTEGER, basic_succeeded INTEGER, basic_failed INTEGER,
                  standard_eligible INTEGER, standard_attempted INTEGER, standard_succeeded INTEGER, standard_failed INTEGER,
                  has_analysis_json INTEGER NOT NULL DEFAULT 0, has_daily_inspection_html INTEGER NOT NULL DEFAULT 0,
                  has_registration_xlsx INTEGER NOT NULL DEFAULT 0, rebuilt_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE device_index (
                  day TEXT NOT NULL, device_id TEXT NOT NULL, basic_status TEXT, standard_status TEXT, risk_level TEXT,
                  PRIMARY KEY (day, device_id)
                );
                """
            )
            conn.execute("INSERT INTO day_index (day, rebuilt_at, data_present, has_analysis_json) VALUES ('2026-09-10', '2026-09-10 12:00:00', 1, 1);")
            conn.execute("INSERT INTO device_index VALUES ('2026-09-10', 'dev-01', 'ok', 'ok', 'P1');")
            conn.commit()
            conn.close()

            rebuild_index(root, day=date(2026, 9, 15))

            summary = assemble_day(root, date(2026, 9, 10))
            dev = next(d for d in summary.devices if d.device_id == "dev-01")
            self.assertEqual(dev.risk_level, "P1")
            self.assertEqual(dev.status, "warning")
            self.assertNotEqual(dev.status, "healthy")

    def test_analysis_validity_rejects_missing_or_non_string_device_ids(self) -> None:
        """is_valid_analysis must reject inspected/risks rows without valid string device_id, while parse_warnings allows device_id="" with profile discriminator."""
        # inspected device rows must have non-empty device_id
        self.assertFalse(is_valid_analysis({"inspected": [{"no_device_id": 1}], "risks": []}))
        self.assertFalse(is_valid_analysis({"inspected": [{"device_id": 123}], "risks": []}))
        self.assertFalse(is_valid_analysis({"inspected": [{"device_id": ""}], "risks": []}))
        self.assertFalse(is_valid_analysis({"inspected": [{"device_id": "dev-01"}], "risks": [{"device_id": 123}]}))
        self.assertFalse(is_valid_analysis({"inspected": [{"device_id": "dev-01"}], "risks": [{"device_id": "dev-01", "severity": 123}]}))
        self.assertTrue(is_valid_analysis({"inspected": [{"device_id": "dev-01"}], "risks": [{"device_id": "dev-01", "severity": "P0"}]}))

        # parse_warnings: profile/file-level warning with device_id="" and non-empty profile discriminator is VALID
        self.assertTrue(
            is_valid_analysis(
                {
                    "inspected": [{"device_id": "dev-01"}],
                    "risks": [],
                    "parse_warnings": [{"device_id": "", "profile": "basic", "code": "summary_warn"}],
                }
            )
        )
        # parse_warnings: empty device_id without profile discriminator must fail closed (INVALID)
        self.assertFalse(
            is_valid_analysis(
                {
                    "inspected": [{"device_id": "dev-01"}],
                    "risks": [],
                    "parse_warnings": [{"device_id": "", "code": "summary_warn"}],
                }
            )
        )
        # parse_warnings: malformed device_id types must fail closed (INVALID)
        self.assertFalse(is_valid_analysis({"inspected": [{"device_id": "dev-01"}], "risks": [], "parse_warnings": [{"device_id": 123}]}))
        self.assertFalse(is_valid_analysis({"inspected": [{"device_id": "dev-01"}], "risks": [], "parse_warnings": [{"device_id": []}]}))
        self.assertFalse(is_valid_analysis({"inspected": [{"device_id": "dev-01"}], "risks": [], "parse_warnings": [{"device_id": {}}]}))
        self.assertFalse(is_valid_analysis({"inspected": [{"device_id": "dev-01"}], "risks": [], "parse_warnings": [{"device_id": True}]}))



class TestParseWarningsValidityAndContract(unittest.TestCase):
    """LAN-123: Validate parse_warnings producer/consumer contract.

    Ensures profile-level / summary-file warnings with device_id="" are valid
    and preserve projection/read model metrics, while malformed records fail closed.
    """

    def test_case_a_summary_profile_warning_preserves_projection_and_read_model(self) -> None:
        """Case A: summary/profile warning (device_id="") is valid and preserves inspection/risk data."""
        payload = {
            "inspected_count": 1,
            "risk_level": "P0",
            "inspected": [
                {
                    "device_id": "dev-01",
                    "hostname": "SW-CORE",
                    "worst_severity": "P0",
                    "basic_status": "ok",
                    "cpu_percent": 88.5,
                }
            ],
            "risks": [
                {
                    "device_id": "dev-01",
                    "severity": "P0",
                    "code": "fan_failure",
                    "problem": "风扇故障",
                }
            ],
            "parse_warnings": [
                {
                    "device_id": "",
                    "hostname": "",
                    "management_ip": "",
                    "vendor": "",
                    "profile": "basic",
                    "code": "missing_summary_json",
                    "file": "summary.json",
                    "message": "Profile 目录缺少 summary.json",
                }
            ],
        }
        self.assertTrue(is_valid_analysis(payload))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = "2026-09-15"
            _write_json(
                root / "docs" / "device-inventory.json",
                [
                    {
                        "id": "dev-01",
                        "hostname": "SW-CORE",
                        "management_ip": "10.0.0.1",
                        "vendor": "Huawei",
                        "role": "core",
                        "site": "SITE-A",
                        "enabled": True,
                    }
                ],
            )
            analysis_file = root / "reports" / day / "analysis.json"
            _write_json(analysis_file, payload)

            rebuild_index(root, day=date(2026, 9, 15))

            # Verify SQLite projection without full analysis.json reload
            summary_proj = assemble_day(root, date(2026, 9, 15), load_details=False)
            self.assertTrue(summary_proj.has_analysis)
            self.assertEqual(summary_proj.high_risk, 1)
            self.assertEqual(summary_proj.risk_total, 1)
            self.assertEqual(summary_proj.day_status, "critical")
            # Pre-LAN-159 shape (no healthy_* stored): derived from inspected + risks.
            self.assertEqual(summary_proj.healthy_devices, 0)
            self.assertEqual(summary_proj.healthy_rate, 0)
            self.assertEqual(summary_proj.analysis_risk_level, "P0")
            self.assertEqual(len(summary_proj.devices), 1)
            dev_proj = next(d for d in summary_proj.devices if d.device_id == "dev-01")
            self.assertEqual(dev_proj.risk_level, "P0")
            self.assertEqual(dev_proj.status, "critical")
            self.assertEqual(len(dev_proj.risks), 1)
            self.assertEqual(dev_proj.risks[0].code, "fan_failure")
            self.assertEqual(dev_proj.cpu_percent, 88.5)
            # Profile warning (device_id="") must not bleed into dev-01
            self.assertFalse(dev_proj.parse_warning)
            self.assertEqual(dev_proj.parse_warnings, [])

            # Verify read_model with load_details=True
            summary_full = assemble_day(root, date(2026, 9, 15), load_details=True)
            self.assertTrue(summary_full.has_analysis)
            self.assertEqual(summary_full.high_risk, 1)
            self.assertEqual(summary_full.risk_total, 1)
            self.assertEqual(summary_full.day_status, "critical")
            self.assertEqual(len(summary_full.devices), 1)
            dev_full = next(d for d in summary_full.devices if d.device_id == "dev-01")
            self.assertEqual(dev_full.risk_level, "P0")
            self.assertEqual(dev_full.status, "critical")
            self.assertEqual(len(dev_full.risks), 1)
            self.assertEqual(dev_full.risks[0].code, "fan_failure")
            self.assertEqual(dev_full.cpu_percent, 88.5)
            self.assertFalse(dev_full.parse_warning)
            self.assertEqual(dev_full.parse_warnings, [])

    def test_case_b_device_warning_valid(self) -> None:
        """Case B: device warning (non-empty device_id) is valid and projects correctly."""
        payload = {
            "inspected_count": 1,
            "risk_level": "healthy",
            "inspected": [
                {
                    "device_id": "dev-01",
                    "hostname": "SW-01",
                    "basic_status": "ok",
                    "cpu_percent": 12.0,
                }
            ],
            "risks": [],
            "parse_warnings": [
                {
                    "device_id": "dev-01",
                    "hostname": "SW-01",
                    "management_ip": "10.0.0.1",
                    "vendor": "Huawei",
                    "code": "log_timestamps_unparsed",
                    "file": "alarms.json",
                    "message": "日志行非空但时间戳全部解析失败",
                }
            ],
        }
        self.assertTrue(is_valid_analysis(payload))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = "2026-09-15"
            _write_json(
                root / "docs" / "device-inventory.json",
                [
                    {
                        "id": "dev-01",
                        "hostname": "SW-01",
                        "management_ip": "10.0.0.1",
                        "vendor": "Huawei",
                        "role": "access",
                        "site": "SITE-A",
                        "enabled": True,
                    }
                ],
            )
            analysis_file = root / "reports" / day / "analysis.json"
            _write_json(analysis_file, payload)

            rebuild_index(root, day=date(2026, 9, 15))

            # Verify SQLite projection (load_details=False) correctly preserves parse_warning
            summary_proj = assemble_day(root, date(2026, 9, 15), load_details=False)
            self.assertTrue(summary_proj.has_analysis)
            self.assertEqual(len(summary_proj.devices), 1)
            dev_proj = summary_proj.devices[0]
            self.assertEqual(dev_proj.device_id, "dev-01")
            self.assertTrue(dev_proj.parse_warning)
            self.assertEqual(len(dev_proj.parse_warnings), 1)
            self.assertEqual(dev_proj.parse_warnings[0]["code"], "log_timestamps_unparsed")
            self.assertEqual(dev_proj.status, "parse_warning")

            # Verify read_model with load_details=True
            summary_full = assemble_day(root, date(2026, 9, 15), load_details=True)
            self.assertTrue(summary_full.has_analysis)
            self.assertEqual(len(summary_full.devices), 1)
            dev_full = summary_full.devices[0]
            self.assertEqual(dev_full.device_id, "dev-01")
            self.assertTrue(dev_full.parse_warning)
            self.assertEqual(len(dev_full.parse_warnings), 1)
            self.assertEqual(dev_full.parse_warnings[0]["code"], "log_timestamps_unparsed")
            self.assertEqual(dev_full.status, "parse_warning")

    def test_case_c_malformed_warning_rejected(self) -> None:
        """Case C: malformed device_id types in parse_warnings are rejected."""
        base_inspected = [{"device_id": "dev-01"}]
        base_risks: list[dict[str, Any]] = []

        # Non-string types
        self.assertFalse(is_valid_analysis({"inspected": base_inspected, "risks": base_risks, "parse_warnings": [{"device_id": 123}]}))
        self.assertFalse(is_valid_analysis({"inspected": base_inspected, "risks": base_risks, "parse_warnings": [{"device_id": []}]}))
        self.assertFalse(is_valid_analysis({"inspected": base_inspected, "risks": base_risks, "parse_warnings": [{"device_id": {}}]}))
        self.assertFalse(is_valid_analysis({"inspected": base_inspected, "risks": base_risks, "parse_warnings": [{"device_id": True}]}))
        self.assertFalse(is_valid_analysis({"inspected": base_inspected, "risks": base_risks, "parse_warnings": [{"device_id": False}]}))
        self.assertFalse(is_valid_analysis({"inspected": base_inspected, "risks": base_risks, "parse_warnings": [{"device_id": None}]}))

        # Missing device_id key
        self.assertFalse(is_valid_analysis({"inspected": base_inspected, "risks": base_risks, "parse_warnings": [{"code": "some_warning"}]}))

        # Whitespace-only device_id
        self.assertFalse(is_valid_analysis({"inspected": base_inspected, "risks": base_risks, "parse_warnings": [{"device_id": "   "}]}))
        self.assertFalse(is_valid_analysis({"inspected": base_inspected, "risks": base_risks, "parse_warnings": [{"device_id": "\t\r\n "}]}))

        # Mixed valid and malformed warning fails closed
        self.assertFalse(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [
                        {"device_id": "dev-01", "code": "valid"},
                        {"device_id": 123, "code": "invalid"},
                    ],
                }
            )
        )
        self.assertFalse(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [
                        {"device_id": "", "profile": "basic", "code": "valid_profile_warn"},
                        {"device_id": None, "code": "invalid"},
                    ],
                }
            )
        )

    def test_case_d_malformed_parse_warnings_container_rejected(self) -> None:
        """Case D: parse_warnings container malformed types must fail closed."""
        base_inspected = [{"device_id": "dev-01"}]
        base_risks: list[dict[str, Any]] = []

        self.assertFalse(is_valid_analysis({"inspected": base_inspected, "risks": base_risks, "parse_warnings": "bad"}))
        self.assertFalse(is_valid_analysis({"inspected": base_inspected, "risks": base_risks, "parse_warnings": {}}))
        self.assertFalse(is_valid_analysis({"inspected": base_inspected, "risks": base_risks, "parse_warnings": [123]}))
        self.assertFalse(is_valid_analysis({"inspected": base_inspected, "risks": base_risks, "parse_warnings": ["not-a-dict"]}))
        self.assertFalse(is_valid_analysis({"inspected": base_inspected, "risks": base_risks, "parse_warnings": [None]}))
        self.assertFalse(is_valid_analysis({"inspected": base_inspected, "risks": base_risks, "parse_warnings": None}))
        self.assertFalse(is_valid_analysis({"inspected": base_inspected, "risks": base_risks, "parse_warnings": 42}))

    def test_case_e_producer_consumer_integration(self) -> None:
        """Case E: Real collect_parse_warnings output with device_id="" integrates cleanly with consumer."""
        from aion.analysis import analyze_day, collect_parse_warnings, load_day

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = date(2026, 9, 15)
            day_str = "2026-09-15"

            # 1. Setup inventory
            _write_json(
                root / "docs" / "device-inventory.json",
                [
                    {
                        "id": "dev-01",
                        "hostname": "SW-01",
                        "management_ip": "10.0.0.1",
                        "vendor": "Huawei",
                        "role": "access",
                        "site": "SITE-A",
                        "enabled": True,
                    }
                ],
            )

            # 2. Setup day data: valid device meta but damaged summary_basic.json AND damaged alarms.json
            day_dir = root / "data" / day_str
            dev_dir = day_dir / "dev-01"
            dev_dir.mkdir(parents=True)
            _write_json(dev_dir / "meta_basic.json", {"profile": "basic", "success": True})
            _write_json(dev_dir / "device_status.json", {"hostname": "SW-01"})
            _write_json(
                dev_dir / "resources.json",
                {
                    "cpu": {"system_cpu_usage_percent": 5.0},
                    "memory": {"memory_using_percent": 20.0},
                },
            )
            _write_json(dev_dir / "config_backup.json", {"collected": True})
            _write_json(dev_dir / "clock.json", {"ntp_synchronized": True})
            # Damaged alarms.json generates a device-level warning
            (dev_dir / "alarms.json").write_text("{corrupt-alarms", encoding="utf-8")
            # Damaged summary_basic.json generates a profile-level warning
            (day_dir / "summary_basic.json").write_text("{corrupt-summary", encoding="utf-8")

            # 3. Producer execution: load_day -> collect_parse_warnings -> analyze_day
            snapshot = load_day(day, root=root, program_root=root)
            producer_warnings = collect_parse_warnings(snapshot)

            # Verify producer generated BOTH profile warning (device_id="") and device warning (device_id="dev-01")
            self.assertEqual(len(producer_warnings), 2)
            profile_warn = next(w for w in producer_warnings if w.get("device_id") == "")
            self.assertEqual(profile_warn["profile"], "basic")
            self.assertEqual(profile_warn["file"], "summary_basic.json")

            device_warn = next(w for w in producer_warnings if w.get("device_id") == "dev-01")
            self.assertEqual(device_warn["file"], "alarms.json")

            analysis = analyze_day(snapshot, generated_at=datetime(2026, 9, 15, 12, 0, 0))
            analysis["parse_warnings"] = producer_warnings

            # 4. Consumer verification: is_valid_analysis accepts dual-warning payload
            self.assertTrue(is_valid_analysis(analysis))

            # 5. Integration into Cockpit index and read_model
            analysis_file = root / "reports" / day_str / "analysis.json"
            _write_json(analysis_file, analysis)

            rebuild_index(root, day=day)

            # Check projection-based read model (load_details=False)
            summary_proj = assemble_day(root, day, load_details=False)
            self.assertTrue(summary_proj.has_analysis)
            self.assertEqual(summary_proj.healthy_rate, 100)
            self.assertEqual(len(summary_proj.devices), 1)
            dev_p = summary_proj.devices[0]
            self.assertEqual(dev_p.device_id, "dev-01")
            self.assertTrue(dev_p.parse_warning)
            self.assertEqual(len(dev_p.parse_warnings), 1)
            self.assertEqual(dev_p.parse_warnings[0]["file"], "alarms.json")
            self.assertEqual(dev_p.status, "parse_warning")

            # Check SOT read model (load_details=True)
            summary_full = assemble_day(root, day, load_details=True)
            self.assertTrue(summary_full.has_analysis)
            self.assertEqual(summary_full.healthy_rate, 100)
            self.assertEqual(len(summary_full.devices), 1)
            dev_f = summary_full.devices[0]
            self.assertEqual(dev_f.device_id, "dev-01")
            self.assertTrue(dev_f.parse_warning)
            self.assertEqual(len(dev_f.parse_warnings), 1)
            self.assertEqual(dev_f.parse_warnings[0]["file"], "alarms.json")
            self.assertEqual(dev_f.status, "parse_warning")

    def test_case_f_empty_device_id_without_profile_discriminator_rejected(self) -> None:
        """Case F: Empty device_id without profile discriminator must fail closed (invalid)."""
        base_inspected = [{"device_id": "dev-01"}]
        base_risks: list[dict[str, Any]] = []

        # Missing profile discriminator
        self.assertFalse(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [{"device_id": "", "code": "device_warning"}],
                }
            )
        )
        # Profile is present but None, empty string, or whitespace-only
        self.assertFalse(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [{"device_id": "", "profile": None, "code": "w"}],
                }
            )
        )
        self.assertFalse(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [{"device_id": "", "profile": "", "code": "w"}],
                }
            )
        )
        self.assertFalse(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [{"device_id": "", "profile": "   ", "code": "w"}],
                }
            )
        )
        # Profile is non-string type
        self.assertFalse(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [{"device_id": "", "profile": 123, "code": "w"}],
                }
            )
        )

    def test_case_g_empty_device_id_with_profile_discriminator(self) -> None:
        """Case G: Empty device_id with profile discriminator must be valid."""
        base_inspected = [{"device_id": "dev-01"}]
        base_risks: list[dict[str, Any]] = []

        self.assertTrue(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [
                        {
                            "device_id": "",
                            "profile": "basic",
                            "code": "summary_warning",
                        }
                    ],
                }
            )
        )
        self.assertTrue(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [
                        {
                            "device_id": "",
                            "profile": "standard",
                            "code": "summary_warning",
                        }
                    ],
                }
            )
        )

    def test_case_h_existing_producer_integration_remains_valid(self) -> None:
        """Case H: Warnings produced by real collect_parse_warnings with device_id="" remain valid."""
        from aion.analysis import collect_parse_warnings, load_day

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = date(2026, 9, 15)
            day_str = "2026-09-15"

            _write_json(
                root / "docs" / "device-inventory.json",
                [
                    {
                        "id": "dev-01",
                        "hostname": "SW-01",
                        "management_ip": "10.0.0.1",
                        "vendor": "Huawei",
                        "role": "access",
                        "site": "SITE-A",
                        "enabled": True,
                    }
                ],
            )

            day_dir = root / "data" / day_str
            dev_dir = day_dir / "dev-01"
            dev_dir.mkdir(parents=True)
            _write_json(dev_dir / "meta_basic.json", {"profile": "basic", "success": True})
            # Corrupted summary_basic.json triggers profile-level warning with device_id="" and profile="basic"
            (day_dir / "summary_basic.json").write_text("{corrupt-summary", encoding="utf-8")

            snapshot = load_day(day, root=root, program_root=root)
            producer_warnings = collect_parse_warnings(snapshot)

            self.assertTrue(len(producer_warnings) > 0)
            profile_warns = [w for w in producer_warnings if w.get("device_id") == ""]
            self.assertTrue(len(profile_warns) > 0)
            for pw in profile_warns:
                self.assertIn("profile", pw)
                self.assertTrue(bool(pw["profile"]))

            payload = {
                "inspected": [{"device_id": "dev-01"}],
                "risks": [],
                "parse_warnings": producer_warnings,
            }
            self.assertTrue(is_valid_analysis(payload))

    def test_case_i_device_warning_remains_valid(self) -> None:
        """Case I: Valid device warning with non-empty device_id remains valid."""
        base_inspected = [{"device_id": "dev-01"}]
        base_risks: list[dict[str, Any]] = []

        self.assertTrue(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [
                        {
                            "device_id": "dev-01",
                            "code": "device_warning",
                            "message": "some warning",
                        }
                    ],
                }
            )
        )
        self.assertTrue(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [
                        {
                            "device_id": "sw-core-01",
                            "file": "alarms.json",
                        }
                    ],
                }
            )
        )

    def test_case_j_malformed_mixed_warnings_fail_closed(self) -> None:
        """Case J: Mixed warnings containing both valid and malformed empty-device warnings must fail closed."""
        base_inspected = [{"device_id": "dev-01"}]
        base_risks: list[dict[str, Any]] = []

        # Valid profile warning + malformed empty-device warning -> invalid
        self.assertFalse(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [
                        {"device_id": "", "profile": "basic", "code": "summary_warning"},
                        {"device_id": "", "code": "device_warning"},
                    ],
                }
            )
        )
        # Valid device warning + malformed empty-device warning -> invalid
        self.assertFalse(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [
                        {"device_id": "dev-01", "code": "valid_dev_warning"},
                        {"device_id": "", "code": "device_warning"},
                    ],
                }
            )
        )
        # Valid profile + valid device + malformed empty-device warning -> invalid
        self.assertFalse(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [
                        {"device_id": "", "profile": "basic", "code": "summary_warning"},
                        {"device_id": "dev-01", "code": "valid_dev_warning"},
                        {"device_id": "", "code": "malformed_no_profile"},
                    ],
                }
            )
        )

    def test_case_k_projection_behavior_no_warning_bleed(self) -> None:
        """Projection behavior check: profile warning does not enter any device, device warning stays with target."""
        payload = {
            "inspected_count": 2,
            "inspected": [
                {"device_id": "dev-01", "hostname": "SW-01", "basic_status": "ok"},
                {"device_id": "dev-02", "hostname": "SW-02", "basic_status": "ok"},
            ],
            "risks": [],
            "parse_warnings": [
                {
                    "device_id": "",
                    "profile": "basic",
                    "code": "summary_warning",
                    "file": "summary_basic.json",
                    "message": "Global summary damaged",
                },
                {
                    "device_id": "dev-01",
                    "code": "log_timestamps_unparsed",
                    "file": "alarms.json",
                    "message": "dev-01 alarm timestamps unparsed",
                },
            ],
        }
        self.assertTrue(is_valid_analysis(payload))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = date(2026, 9, 15)
            day_str = "2026-09-15"
            _write_json(
                root / "docs" / "device-inventory.json",
                [
                    {"id": "dev-01", "hostname": "SW-01", "management_ip": "10.0.0.1", "vendor": "Huawei", "role": "access", "site": "SITE-A", "enabled": True},
                    {"id": "dev-02", "hostname": "SW-02", "management_ip": "10.0.0.2", "vendor": "Huawei", "role": "access", "site": "SITE-A", "enabled": True},
                ],
            )
            analysis_file = root / "reports" / day_str / "analysis.json"
            _write_json(analysis_file, payload)

            rebuild_index(root, day=day)

            # SQLite Projection check
            summary = assemble_day(root, day, load_details=False)
            d1 = next(d for d in summary.devices if d.device_id == "dev-01")
            d2 = next(d for d in summary.devices if d.device_id == "dev-02")

            # dev-01 must have exactly its own warning
            self.assertTrue(d1.parse_warning)
            self.assertEqual(len(d1.parse_warnings), 1)
            self.assertEqual(d1.parse_warnings[0]["device_id"], "dev-01")
            self.assertEqual(d1.parse_warnings[0]["code"], "log_timestamps_unparsed")

            # dev-02 must NOT have any warnings (no bleed from dev-01 or profile warning)
            self.assertFalse(d2.parse_warning)
            self.assertEqual(d2.parse_warnings, [])


class TestAnalysisContractAndMalformedHealthyRegression(unittest.TestCase):
    """PR #51 round 2 review fixes:
    1. Strict validation of risks[].severity (P0-P3, no bypass).
    2. Fail-closed status: malformed analysis.json + successful collection must NOT report healthy.
    3. Strict parse_warnings profile discriminator (only actual producer profiles 'basic'/'standard').
    """

    def test_risk_severity_validation_contract(self) -> None:
        """risks[].severity must be a non-empty string in P0/P1/P2/P3."""
        base_inspected = [{"device_id": "dev-01", "hostname": "SW-01"}]

        # Valid severities
        for valid_sev in ("P0", "P1", "P2", "P3"):
            payload = {
                "inspected": base_inspected,
                "risks": [{"device_id": "dev-01", "severity": valid_sev}],
            }
            self.assertTrue(
                is_valid_analysis(payload),
                f"Expected severity {valid_sev} to be valid",
            )

        # Invalid severities: missing, None, "", "   ", "UNKNOWN", 1, [], {}
        invalid_risk_entries: list[dict[str, Any]] = [
            {"device_id": "dev-01"},
            {"device_id": "dev-01", "severity": None},
            {"device_id": "dev-01", "severity": ""},
            {"device_id": "dev-01", "severity": "   "},
            {"device_id": "dev-01", "severity": "UNKNOWN"},
            {"device_id": "dev-01", "severity": 1},
            {"device_id": "dev-01", "severity": []},
            {"device_id": "dev-01", "severity": {}},
        ]
        for bad_risk in invalid_risk_entries:
            payload = {
                "inspected": base_inspected,
                "risks": [bad_risk],
            }
            self.assertFalse(
                is_valid_analysis(payload),
                f"Expected risk entry {bad_risk} to be rejected as invalid",
            )

    def test_risk_severity_end_to_end_fail_closed(self) -> None:
        """Invalid severity must invalidate analysis, zero-out metrics, and never report healthy."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = date(2026, 9, 15)
            day_str = "2026-09-15"
            _write_json(
                root / "docs" / "device-inventory.json",
                [{"id": "dev-01", "hostname": "SW-01", "management_ip": "10.0.0.1", "vendor": "Huawei", "role": "access", "site": "SITE-A", "enabled": True}],
            )
            _write_json(
                root / "data" / day_str / "summary_basic.json",
                {
                    "eligible_count": 1,
                    "attempted_count": 1,
                    "succeeded_count": 1,
                    "failed_count": 0,
                    "devices": [{"device_id": "dev-01", "status": "ok"}],
                },
            )
            # Analysis containing invalid severity "UNKNOWN"
            _write_json(
                root / "reports" / day_str / "analysis.json",
                {
                    "inspected_count": 1,
                    "inspected": [{"device_id": "dev-01", "hostname": "SW-01"}],
                    "risks": [{"device_id": "dev-01", "severity": "UNKNOWN"}],
                },
            )
            rebuild_index(root, day=day)

            summary = assemble_day(root, day)
            self.assertFalse(summary.has_analysis)
            self.assertIsNone(summary.high_risk)
            self.assertIsNone(summary.info)
            self.assertIsNone(summary.risk_total)
            self.assertIsNone(summary.healthy_devices)
            self.assertIsNone(summary.healthy_rate)
            self.assertIsNone(summary.analysis_risk_level)
            self.assertNotEqual(summary.day_status, "healthy")
            self.assertEqual(summary.day_status, "not_run")
            d1 = summary.devices[0]
            self.assertNotEqual(d1.status, "healthy")
            self.assertEqual(d1.status, "not_run")

    def test_malformed_analysis_with_successful_collection_regression(self) -> None:
        """When Basic/Standard succeeded but analysis.json is malformed, Cockpit must NOT report healthy."""
        malformed_fixtures: list[dict[str, Any]] = [
            {},
            {"inspected": "bad"},
            {"risks": 123},
            {"parse_warnings": "invalid"},
            {"inspected": [{"device_id": "dev-01"}], "risks": 123},
        ]

        for idx, malformed in enumerate(malformed_fixtures):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                day = date(2026, 9, 15)
                day_str = "2026-09-15"
                _write_json(
                    root / "docs" / "device-inventory.json",
                    [{"id": "dev-01", "hostname": "SW-01", "management_ip": "10.0.0.1", "vendor": "Huawei", "role": "access", "site": "SITE-A", "enabled": True}],
                )
                _write_json(
                    root / "data" / day_str / "summary_basic.json",
                    {
                        "eligible_count": 1,
                        "attempted_count": 1,
                        "succeeded_count": 1,
                        "failed_count": 0,
                        "devices": [{"device_id": "dev-01", "status": "ok"}],
                    },
                )
                _write_json(
                    root / "data" / day_str / "summary_standard.json",
                    {
                        "eligible_count": 1,
                        "attempted_count": 1,
                        "succeeded_count": 1,
                        "failed_count": 0,
                        "devices": [{"device_id": "dev-01", "status": "ok"}],
                    },
                )
                _write_json(root / "reports" / day_str / "analysis.json", malformed)
                rebuild_index(root, day=day)

                for load_details in (False, True):
                    summary = assemble_day(root, day, load_details=load_details)
                    self.assertFalse(
                        summary.has_analysis,
                        f"Fixture {idx} (load_details={load_details}) has_analysis must be False",
                    )
                    self.assertIsNone(
                        summary.high_risk,
                        f"Fixture {idx} high_risk must be None",
                    )
                    self.assertIsNone(
                        summary.info,
                        f"Fixture {idx} info must be None",
                    )
                    self.assertIsNone(
                        summary.risk_total,
                        f"Fixture {idx} risk_total must be None",
                    )
                    self.assertIsNone(
                        summary.healthy_rate,
                        f"Fixture {idx} healthy_rate must be None",
                    )
                    self.assertIsNone(
                        summary.analysis_risk_level,
                        f"Fixture {idx} analysis_risk_level must be None",
                    )
                    self.assertNotEqual(
                        summary.day_status,
                        "healthy",
                        f"Fixture {idx} day_status must not be healthy",
                    )
                    self.assertEqual(summary.day_status, "not_run")
                    dev = summary.devices[0]
                    self.assertNotEqual(
                        dev.status,
                        "healthy",
                        f"Fixture {idx} dev.status must not be healthy",
                    )
                    self.assertEqual(dev.status, "not_run")

    def test_parse_warnings_bogus_profile_rejected(self) -> None:
        """device_id == '' requires profile to be in actual producer profiles ('basic'/'standard')."""
        base_inspected = [{"device_id": "dev-01", "hostname": "SW-01"}]
        base_risks: list[dict[str, Any]] = []

        # Legitimate producer profiles: basic, standard
        self.assertTrue(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [{"device_id": "", "profile": "basic"}],
                }
            )
        )
        self.assertTrue(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [{"device_id": "", "profile": "standard"}],
                }
            )
        )

        # Bogus profile discriminator must fail-closed
        self.assertFalse(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [{"device_id": "", "profile": "bogus-profile"}],
                }
            )
        )
        self.assertFalse(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [{"device_id": "", "profile": ""}],
                }
            )
        )
        self.assertFalse(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [{"device_id": "", "profile": "   "}],
                }
            )
        )
        self.assertFalse(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [{"device_id": "", "profile": None}],
                }
            )
        )
        self.assertFalse(
            is_valid_analysis(
                {
                    "inspected": base_inspected,
                    "risks": base_risks,
                    "parse_warnings": [{"device_id": "", "profile": 123}],
                }
            )
        )


if __name__ == "__main__":
    unittest.main()
