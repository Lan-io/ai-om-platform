"""P3T8: shared thresholds from settings (report + registration)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
_TESTS = Path(__file__).resolve().parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
if str(_TESTS) not in sys.path:
    sys.path.insert(0, str(_TESTS))

from aion.analysis.load_day import DeviceRecord  # noqa: E402
from aion.analysis.risk_engine import collect_risks  # noqa: E402
from aion.config import ConfigError, load_settings  # noqa: E402
from aion.registration.assemble import assemble_rows  # noqa: E402
from aion.thresholds import DEFAULT_THRESHOLDS, Thresholds, get_thresholds  # noqa: E402

from test_registration import _layout, _write_json  # noqa: E402


class TestGetThresholds(unittest.TestCase):
    def test_defaults_match_former_constants(self) -> None:
        t = get_thresholds(None)
        self.assertEqual(t.cpu_p3_percent, 80.0)
        self.assertEqual(t.cpu_p2_percent, 90.0)
        self.assertEqual(t.mem_p3_percent, 80.0)
        self.assertEqual(t.mem_p2_percent, 90.0)
        self.assertEqual(t.temp_abnormal_c, 70.0)
        self.assertEqual(t, DEFAULT_THRESHOLDS)

    def test_missing_section_is_defaults(self) -> None:
        self.assertEqual(get_thresholds({}), DEFAULT_THRESHOLDS)
        self.assertEqual(get_thresholds({"ssh": {}}), DEFAULT_THRESHOLDS)

    def test_override_cpu_p2(self) -> None:
        t = get_thresholds({"thresholds": {"cpu_p2_percent": 95}})
        self.assertEqual(t.cpu_p2_percent, 95.0)
        self.assertEqual(t.cpu_p3_percent, 80.0)

    def test_illegal_type_raises_config_error(self) -> None:
        with self.assertRaises(ConfigError):
            get_thresholds({"thresholds": "nope"})
        with self.assertRaises(ConfigError):
            get_thresholds({"thresholds": {"cpu_p2_percent": "fast"}})
        with self.assertRaises(ConfigError):
            get_thresholds({"thresholds": {"cpu_p2_percent": -1}})

    def test_load_settings_coerces_and_rejects(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "ok.yaml"
            good.write_text("thresholds:\n  cpu_p2_percent: 92\n", encoding="utf-8")
            loaded = load_settings(good)
            self.assertEqual(loaded["thresholds"]["cpu_p2_percent"], 92.0)
            bad = Path(tmp) / "bad.yaml"
            bad.write_text("thresholds:\n  mem_p3_percent: no\n", encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_settings(bad)


class TestRiskEngineUsesThresholds(unittest.TestCase):
    def test_default_91_is_p2(self) -> None:
        rec = DeviceRecord(device_id="d1", hostname="h", cpu_percent=91.0)
        risks, _ = collect_risks(rec)
        codes = [r["code"] for r in risks]
        self.assertIn("cpu_critical", codes)
        self.assertNotIn("cpu_high", codes)

    def test_raised_p2_line_makes_91_p3(self) -> None:
        rec = DeviceRecord(device_id="d1", hostname="h", cpu_percent=91.0)
        t = Thresholds(cpu_p2_percent=95.0, cpu_p3_percent=80.0)
        risks, _ = collect_risks(rec, thresholds=t)
        codes = [r["code"] for r in risks]
        self.assertIn("cpu_high", codes)
        self.assertNotIn("cpu_critical", codes)


class TestRegistrationUsesSameEntry(unittest.TestCase):
    def test_custom_cpu_p2_changes_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inv = _layout(root)
            default_rows = assemble_rows(inv, day=date(2026, 8, 20), root=root)
            self.assertEqual(default_rows[0].cpu, "91")
            self.assertEqual(default_rows[0].cpu_flag, "red")
            custom = assemble_rows(
                inv,
                day=date(2026, 8, 20),
                root=root,
                settings={"thresholds": {"cpu_p2_percent": 95}},
            )
            self.assertEqual(custom[0].cpu_flag, "yellow")

    def test_temp_line_flags_max_c(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inv = _layout(root)
            rows = assemble_rows(
                inv,
                day=date(2026, 8, 20),
                root=root,
                settings={"thresholds": {"temp_abnormal_c": 40}},
            )
            # layout max_c=78 already abnormal; also a 45°C-only case:
            self.assertTrue(rows[0].temp_flag)
            # lower line still flags 78
            high_line = assemble_rows(
                inv,
                day=date(2026, 8, 20),
                root=root,
                settings={"thresholds": {"temp_abnormal_c": 100}},
            )
            # abnormal>0 still red even if max_c < line
            self.assertTrue(high_line[0].temp_flag)

    def test_temp_line_boundary_max_c(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inv = _layout(root)
            env_path = (
                root / "data" / "2026-08-20" / "dev-01" / "environment.json"
            )
            _write_json(
                env_path,
                {"temperature": {"abnormal": 0, "max_c": 70.0, "items": []}},
            )
            rows = assemble_rows(inv, day=date(2026, 8, 20), root=root)
            self.assertTrue(rows[0].temp_flag)
            _write_json(
                env_path,
                {"temperature": {"abnormal": 0, "max_c": 69.0, "items": []}},
            )
            rows = assemble_rows(inv, day=date(2026, 8, 20), root=root)
            self.assertFalse(rows[0].temp_flag)


if __name__ == "__main__":
    unittest.main()
