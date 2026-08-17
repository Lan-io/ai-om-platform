"""Tests for daily inspection report generation (no live collection)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.report import ReportError, generate_daily_report, main  # noqa: E402


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class TestDailyReportCli(unittest.TestCase):
    def test_missing_data_dir_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code = main(["--date", "2026-01-01", "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertFalse((root / "reports" / "2026-01-01" / "daily_inspection.md").exists())

    def test_invalid_date_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit) as ctx:
                main(["--date", "2026/01/01", "--root", tmp])
            self.assertEqual(ctx.exception.code, 2)

    def test_empty_day_dir_writes_degraded_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data" / "2026-01-02").mkdir(parents=True)
            code = main(["--date", "2026-01-02", "--root", str(root)])
            self.assertEqual(code, 0)
            text = (root / "reports" / "2026-01-02" / "daily_inspection.md").read_text(
                encoding="utf-8"
            )
            self.assertIn("无 basic 批次", text)
            self.assertIn("无 standard 批次", text)
            self.assertIn("无批次摘要，无法列出失败设备", text)
            self.assertIn("本报告由脚本生成，未调用模型", text)

    def test_highlights_and_fail_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day_dir = root / "data" / "2026-01-03"
            _write_json(
                day_dir / "summary_basic.json",
                {
                    "profile": "basic",
                    "eligible_count": 2,
                    "succeeded_count": 1,
                    "failed_count": 1,
                    "skipped_count": 0,
                    "started_at": "2026-01-03 02:30:00",
                    "finished_at": "2026-01-03 02:31:00",
                    "devices": [
                        {
                            "device_id": "dev-01",
                            "hostname": "sw-ok",
                            "vendor": "Huawei",
                            "status": "ok",
                            "message": "OK",
                        },
                        {
                            "device_id": "dev-02",
                            "hostname": "sw-fail",
                            "vendor": "H3C",
                            "status": "fail",
                            "message": "SSH timeout",
                        },
                    ],
                },
            )
            _write_json(
                day_dir / "dev-01" / "identity.json",
                {"hostname": "sw-ok"},
            )
            _write_json(
                day_dir / "dev-01" / "resources.json",
                {
                    "cpu": {"system_cpu_usage_percent": 91.0},
                    "memory": {"memory_using_percent": 12.0},
                },
            )
            _write_json(
                day_dir / "dev-01" / "alarms.json",
                {"active_count": 3},
            )
            _write_json(
                day_dir / "dev-01" / "clock.json",
                {
                    "ntp_synchronized": False,
                    "ntp_detail": "unsynchronized; stratum=16",
                },
            )
            _write_json(
                day_dir / "dev-01" / "environment.json",
                {"temperature": {"abnormal": 2, "max_c": 88}},
            )
            _write_json(
                day_dir / "dev-01" / "config_backup.json",
                {"collected": False},
            )

            path = generate_daily_report(
                date(2026, 1, 3),
                root=root,
                generated_at=datetime(2026, 1, 3, 8, 0, 0),
            )
            text = path.read_text(encoding="utf-8")
            self.assertIn("生成时间：2026-01-03 08:00:00", text)
            self.assertIn("| basic |", text)
            self.assertIn("| 2 | 1 | 1 | 0 |", text)
            self.assertIn("无 standard 批次", text)
            self.assertIn("dev-02", text)
            self.assertIn("[basic] SSH timeout", text)
            self.assertIn("CPU 91%", text)
            self.assertIn("| 3 |", text)
            self.assertIn("unsynchronized; stratum=16", text)
            self.assertIn("collected=false", text)
            self.assertIn("数据来自本地 JSON", text)
            self.assertIn("未调用模型", text)
            self.assertNotIn("ntc", text.lower())

    def test_compat_summary_json_used_when_named_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day_dir = root / "data" / "2026-01-04"
            _write_json(
                day_dir / "summary.json",
                {
                    "profile": "basic",
                    "eligible_count": 1,
                    "succeeded_count": 1,
                    "failed_count": 0,
                    "skipped_count": 0,
                    "devices": [
                        {
                            "device_id": "dev-01",
                            "hostname": "only-basic",
                            "vendor": "Huawei",
                            "status": "ok",
                        }
                    ],
                },
            )
            _write_json(
                day_dir / "dev-01" / "config_backup.json",
                {"collected": True},
            )
            text = generate_daily_report(date(2026, 1, 4), root=root).read_text(
                encoding="utf-8"
            )
            self.assertIn("summary.json（兼容）", text)
            self.assertIn("全部 1 台 `config_backup.collected=true`", text)
            self.assertIn("无 standard 批次", text)

    def test_generate_raises_when_day_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ReportError):
                generate_daily_report(date(2099, 1, 1), root=Path(tmp))


if __name__ == "__main__":
    unittest.main()
