"""Registration xlsx: inventory-first rows, optional day data, no live SSH."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from openpyxl import Workbook, load_workbook  # noqa: E402
from openpyxl.worksheet.worksheet import Worksheet  # noqa: E402

from aion.registration import COLUMNS, assemble_rows, generate_registration  # noqa: E402
from aion.registration.cli import main as reg_main  # noqa: E402
from aion.registration.xlsx import write_registration_xlsx  # noqa: E402


def _active_sheet(wb: Workbook) -> Worksheet:
    """Stubs type ``Workbook.active`` as optional/chart; our files are worksheets."""
    ws = wb.active
    assert isinstance(ws, Worksheet)
    return ws


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _device(
    device_id: str,
    *,
    hostname: str,
    ip: str,
    vendor: str = "Huawei",
    model: str = "S5720",
    role: str = "access",
    site: str = "JYFWZX",
    enabled: bool = True,
    notes: str = "",
) -> dict:
    return {
        "id": device_id,
        "hostname": hostname,
        "management_ip": ip,
        "vendor": vendor,
        "model": model,
        "device_type": "switch",
        "role": role,
        "site": site,
        "enabled": enabled,
        "username": "nmclaw",
        "ssh_port": 22,
        "ssh_key": "nmclaw_rsa",
        "notes": notes,
    }


def _layout(root: Path, *, with_data: bool = True) -> Path:
    inv = [
        _device("dev-01", hostname="AGG-SW", ip="10.0.0.1", role="aggregation"),
        _device("dev-02", hostname="CORE-SW", ip="10.0.0.2", role="core", vendor="H3C"),
        _device(
            "dev-03",
            hostname="ACC-SW",
            ip="10.0.0.3",
            enabled=False,
            notes="spare",
        ),
    ]
    _write_json(root / "docs" / "device-inventory.json", inv)
    if not with_data:
        return root / "docs" / "device-inventory.json"

    day_dir = root / "data" / "2026-08-20"
    _write_json(
        day_dir / "summary_basic.json",
        {
            "profile": "basic",
            "devices": [
                {
                    "device_id": "dev-01",
                    "status": "ok",
                    "message": "OK",
                },
                {
                    "device_id": "dev-02",
                    "status": "fail",
                    "message": "SSH timeout",
                },
            ],
        },
    )
    _write_json(
        day_dir / "summary_standard.json",
        {
            "profile": "standard",
            "devices": [
                {"device_id": "dev-01", "status": "ok", "message": "OK"},
                {"device_id": "dev-02", "status": "skipped", "message": "disabled"},
            ],
        },
    )
    _write_json(
        day_dir / "dev-01" / "identity.json",
        {
            "hostname": "AGG-SW-LIVE",
            "model": "HUAWEI S5720-52X",
        },
    )
    _write_json(
        day_dir / "dev-01" / "config_backup.json",
        {"collected": True},
    )
    _write_json(
        day_dir / "dev-01" / "meta_basic.json",
        {"success": True, "hostname": "AGG-SW-LIVE"},
    )
    cfg = root / "backups" / "2026-08-20" / "dev-01.cfg"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text("!\n", encoding="utf-8")
    _write_json(
        day_dir / "dev-01" / "resources.json",
        {
            "cpu": {"system_cpu_usage_percent": 91.0},
            "memory": {"memory_using_percent": 82.0},
        },
    )
    _write_json(
        day_dir / "dev-01" / "environment.json",
        {
            "power": {
                "present": 1,
                "count": 2,
                "items": [
                    {"id": "PWR0", "online": "Present", "state": "Normal"},
                    {"id": "PWR1", "online": "Absent", "state": "Absent"},
                ],
            },
            "temperature": {"abnormal": 1, "max_c": 78.0, "items": []},
        },
    )
    return root / "docs" / "device-inventory.json"


def _fill_rgb(cell: object) -> str:
    fill = getattr(cell, "fill", None)
    color = getattr(fill, "fgColor", None)
    return str(getattr(color, "rgb", "") or "").upper()


class TestAssembleRows(unittest.TestCase):
    def test_order_columns_and_partial_day(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inv = _layout(root)
            rows = assemble_rows(inv, day=date(2026, 8, 20), root=root)
            self.assertEqual([r.device_id for r in rows], ["dev-01", "dev-02", "dev-03"])
            self.assertEqual(len(rows[0].as_tuple()), len(COLUMNS))
            self.assertEqual(rows[0].hostname, "AGG-SW-LIVE")
            self.assertEqual(rows[0].model, "HUAWEI S5720-52X")
            self.assertEqual(rows[0].basic, "ok")
            self.assertEqual(rows[0].standard, "ok")
            self.assertEqual(rows[0].backup, "有")
            self.assertIn("主机名取自当日 identity", rows[0].notes)
            self.assertEqual(rows[1].basic, "fail")
            self.assertEqual(rows[1].standard, "skipped")
            self.assertEqual(rows[1].backup, "无")
            self.assertIn("SSH timeout", rows[1].notes)
            self.assertEqual(rows[2].basic, "无")
            self.assertEqual(rows[2].standard, "无")
            self.assertEqual(rows[2].enabled, "否")
            self.assertIn("未启用", rows[2].notes)
            self.assertIn("spare", rows[2].notes)
            self.assertEqual(rows[0].cpu, "91")
            self.assertEqual(rows[0].memory, "82")
            self.assertEqual(rows[0].temperature, "78 异常1")
            self.assertEqual(rows[0].power, "正常")
            self.assertEqual(rows[0].cpu_flag, "red")
            self.assertEqual(rows[0].mem_flag, "yellow")
            self.assertTrue(rows[0].temp_flag)
            self.assertFalse(rows[0].power_flag)
            self.assertEqual(rows[2].cpu, "—")
            self.assertEqual(rows[2].risk, "—")
            self.assertEqual(rows[0].parse_warnings, "")
            self.assertFalse(rows[0].parse_flag)
            self.assertEqual(COLUMNS[-2], "解析提示")
            self.assertEqual(COLUMNS[-1], "备注")

    def test_dptech_abnormal_power_flags_the_registration_column(self) -> None:
        from aion.parsers.dptech_standard import parse_dptech_standard

        parsed = parse_dptech_standard(
            {"power": "Power[0] status: Abnormal.\nPower[1] status: Absent.\n"},
            now=datetime(2026, 8, 20, 12, 0, tzinfo=timezone(timedelta(hours=8))),
        )
        abnormal = next(
            item
            for item in parsed["environment"]["power"]["items"]
            if item["id"] == "PWR0"
        )
        self.assertNotEqual(str(abnormal["online"]).lower(), "absent")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inv_path = root / "docs" / "device-inventory.json"
            _write_json(
                inv_path,
                [_device("dev-05", hostname="LSW", ip="10.1.1.1", vendor="DPtech")],
            )
            day_dir = root / "data" / "2026-08-20"
            _write_json(
                day_dir / "summary_standard.json",
                {
                    "profile": "standard",
                    "devices": [
                        {"device_id": "dev-05", "status": "ok", "message": "OK"}
                    ],
                },
            )
            _write_json(day_dir / "dev-05" / "environment.json", parsed["environment"])
            rows = assemble_rows(inv_path, day=date(2026, 8, 20), root=root)
            self.assertEqual(rows[0].power, "异常1")
            self.assertTrue(rows[0].power_flag)

    def test_analysis_json_preferred_for_risk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inv = _layout(root)
            _write_json(
                root / "reports" / "2026-08-20" / "analysis.json",
                {
                    "risks": [
                        {
                            "device_id": "dev-01",
                            "severity": "P1",
                            "problem": "电源模块故障",
                        },
                        {
                            "device_id": "dev-01",
                            "severity": "P3",
                            "problem": "NTP 未同步",
                        },
                    ],
                    "parse_warnings": [],
                },
            )
            rows = assemble_rows(inv, day=date(2026, 8, 20), root=root)
            self.assertEqual(rows[0].risk, "P1（2）")
            self.assertTrue(rows[0].risk_flag)
            self.assertIn("电源模块故障", rows[0].alerts)
            self.assertLessEqual(len(rows[0].alerts), 80)
            self.assertNotIn("resources.json", rows[0].alerts)
            self.assertEqual(rows[0].parse_warnings, "")
            self.assertEqual(rows[0].backup, "有")

    def test_no_data_dir_still_emits_inventory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inv = _layout(root, with_data=False)
            rows = assemble_rows(inv, day=date(2026, 8, 20), root=root)
            self.assertEqual(len(rows), 3)
            self.assertEqual(rows[0].hostname, "AGG-SW")
            self.assertEqual(rows[0].basic, "无")
            self.assertEqual(rows[0].standard, "无")
            self.assertEqual(rows[0].backup, "无")
            self.assertEqual(rows[0].cpu, "—")
            self.assertEqual(rows[0].temperature, "—")
            self.assertEqual(rows[0].risk, "—")
            self.assertEqual(rows[0].parse_warnings, "")
            path = root / "out.xlsx"
            write_registration_xlsx(
                path, rows, day=date(2026, 8, 20), generated_at=datetime(2026, 8, 20)
            )
            self.assertTrue(path.is_file())


class TestWorkbook(unittest.TestCase):
    def test_xlsx_opens_with_headers_and_row_count(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inv = _layout(root)
            rows = assemble_rows(inv, day=date(2026, 8, 20), root=root)
            path = root / "reports" / "2026-08-20" / "registration.xlsx"
            write_registration_xlsx(
                path,
                rows,
                day=date(2026, 8, 20),
                generated_at=datetime(2026, 8, 20, 12, 0, 0),
            )
            self.assertTrue(path.is_file())
            wb = load_workbook(path)
            ws = _active_sheet(wb)
            self.assertEqual(ws.title, "设备登记")
            self.assertEqual(ws["A1"].value, "设备登记表")
            header_row = 4
            headers = [ws.cell(header_row, col).value for col in range(1, len(COLUMNS) + 1)]
            self.assertEqual(headers, list(COLUMNS))
            ids = [ws.cell(5 + i, 1).value for i in range(3)]
            self.assertEqual(ids, ["dev-01", "dev-02", "dev-03"])
            self.assertEqual(ws.cell(5, 2).value, "AGG-SW-LIVE")
            self.assertEqual(ws.cell(5, 10).value, "ok")
            self.assertEqual(ws.cell(5, 12).value, "有")
            self.assertEqual(ws.cell(5, 13).value, "91")
            self.assertIn("FDE8E8", _fill_rgb(ws.cell(5, 13)))
            self.assertEqual(ws.cell(5, 14).value, "82")
            self.assertIn("FFF4CC", _fill_rgb(ws.cell(5, 14)))
            self.assertEqual(ws.cell(6, 10).value, "fail")
            self.assertIn("FDE8E8", _fill_rgb(ws.cell(6, 10)))
            self.assertEqual(ws.cell(6, 12).value, "无")
            self.assertIn("FDE8E8", _fill_rgb(ws.cell(6, 12)))
            wb.close()

    def test_parse_warnings_column_from_analysis_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inv = _layout(root)
            _write_json(
                root / "reports" / "2026-08-20" / "analysis.json",
                {
                    "risks": [
                        {
                            "device_id": "dev-01",
                            "severity": "P3",
                            "problem": "NTP 未同步",
                        }
                    ],
                    "parse_warnings": [
                        {
                            "device_id": "dev-01",
                            "code": "json_invalid",
                            "file": "resources.json",
                            "message": "resources.json JSON 损坏或无法读取，已忽略；不得当作空数据。",
                        },
                        {
                            "device_id": "dev-02",
                            "code": "log_timestamps_unparsed",
                            "file": "alarms.json",
                            "message": "日志行非空但时间戳全部解析失败。",
                        },
                    ],
                },
            )
            rows = assemble_rows(inv, day=date(2026, 8, 20), root=root)
            self.assertIn("resources.json", rows[0].parse_warnings)
            self.assertTrue(rows[0].parse_flag)
            self.assertNotIn("resources.json", rows[0].alerts)
            self.assertEqual(rows[0].risk, "P3")
            self.assertFalse(rows[0].risk_flag)
            self.assertIn("alarms.json", rows[1].parse_warnings)
            self.assertTrue(rows[1].parse_flag)
            self.assertEqual(rows[2].parse_warnings, "")
            self.assertFalse(rows[2].parse_flag)
            path = root / "reg.xlsx"
            write_registration_xlsx(
                path, rows, day=date(2026, 8, 20), generated_at=datetime(2026, 8, 20)
            )
            wb = load_workbook(path)
            ws = _active_sheet(wb)
            parse_col = list(COLUMNS).index("解析提示") + 1
            self.assertEqual(ws.cell(4, parse_col).value, "解析提示")
            self.assertIn("resources.json", str(ws.cell(5, parse_col).value))
            self.assertIn("FFF4CC", _fill_rgb(ws.cell(5, parse_col)))
            self.assertIn(ws.cell(7, parse_col).value, ("", None))
            wb.close()

    def test_parse_warnings_empty_without_analysis_overlay(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inv = _layout(root)
            (root / "data" / "2026-08-20" / "dev-01" / "resources.json").write_text(
                "{not-json", encoding="utf-8"
            )
            rows = assemble_rows(inv, day=date(2026, 8, 20), root=root)
            self.assertEqual(rows[0].parse_warnings, "")
            self.assertFalse(rows[0].parse_flag)

    def test_backup_column_four_states_from_analysis_inspected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inv = [
                _device("dev-present", hostname="P", ip="10.0.0.1"),
                _device("dev-missing", hostname="M", ip="10.0.0.2"),
                _device("dev-same", hostname="S", ip="10.0.0.3"),
                _device("dev-changed", hostname="C", ip="10.0.0.4"),
            ]
            _write_json(root / "docs" / "device-inventory.json", inv)
            day_dir = root / "data" / "2026-08-20"
            for device_id in ("dev-present", "dev-missing", "dev-same", "dev-changed"):
                _write_json(
                    day_dir / device_id / "meta_basic.json",
                    {"success": True},
                )
            _write_json(
                root / "reports" / "2026-08-20" / "analysis.json",
                {
                    "risks": [],
                    "inspected": [
                        {
                            "device_id": "dev-present",
                            "backup_status": "present",
                            "backup_status_label": "有备份",
                            "backup_change_summary": "",
                        },
                        {
                            "device_id": "dev-missing",
                            "backup_status": "missing_today",
                            "backup_status_label": "缺当日",
                            "backup_change_summary": "",
                        },
                        {
                            "device_id": "dev-same",
                            "backup_status": "unchanged",
                            "backup_status_label": "与上次相同",
                            "backup_change_summary": "",
                        },
                        {
                            "device_id": "dev-changed",
                            "backup_status": "changed",
                            "backup_status_label": "有变更",
                            "backup_change_summary": "较 2026-08-19：+2/-1 行；hostname foo",
                        },
                    ],
                },
            )
            rows = assemble_rows(
                root / "docs" / "device-inventory.json",
                day=date(2026, 8, 20),
                root=root,
            )
            by_id = {r.device_id: r for r in rows}
            self.assertEqual(by_id["dev-present"].backup, "有备份")
            self.assertEqual(by_id["dev-missing"].backup, "缺当日")
            self.assertEqual(by_id["dev-same"].backup, "与上次相同")
            self.assertTrue(by_id["dev-changed"].backup.startswith("有变更"))
            self.assertIn("较 2026-08-19", by_id["dev-changed"].backup)
            self.assertNotIn("@@", by_id["dev-changed"].backup)
            self.assertLessEqual(len(by_id["dev-changed"].backup), 80)
            path = root / "reg.xlsx"
            write_registration_xlsx(
                path, rows, day=date(2026, 8, 20), generated_at=datetime(2026, 8, 20)
            )
            wb = load_workbook(path)
            ws = _active_sheet(wb)
            backup_col = list(COLUMNS).index("配置备份") + 1
            missing_fill = _fill_rgb(ws.cell(6, backup_col))
            changed_fill = _fill_rgb(ws.cell(8, backup_col))
            self.assertEqual(ws.cell(6, backup_col).value, "缺当日")
            self.assertIn("FDE8E8", missing_fill)
            self.assertTrue(str(ws.cell(8, backup_col).value).startswith("有变更"))
            self.assertNotIn("FDE8E8", changed_fill)
            wb.close()

    def test_backup_falls_back_to_you_wu_without_analysis(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inv = _layout(root)
            rows = assemble_rows(inv, day=date(2026, 8, 20), root=root)
            self.assertEqual(rows[0].backup, "有")
            self.assertEqual(rows[1].backup, "无")

    def test_cli_writes_under_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _layout(root)
            code = reg_main(
                [
                    "--date",
                    "2026-08-20",
                    "--root",
                    str(root),
                ]
            )
            self.assertEqual(code, 0)
            out = root / "reports" / "2026-08-20" / "registration.xlsx"
            self.assertTrue(out.is_file())
            wb = load_workbook(out)
            self.assertEqual(_active_sheet(wb)["A5"].value, "dev-01")
            wb.close()

    def test_cli_missing_config_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _layout(root)
            missing = root / "no-settings.yaml"
            code = reg_main(
                [
                    "--date",
                    "2026-08-20",
                    "--root",
                    str(root),
                    "--config",
                    str(missing),
                ]
            )
            self.assertEqual(code, 2)

    def test_cli_bad_inventory_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = root / "docs" / "device-inventory.json"
            bad.parent.mkdir(parents=True)
            bad.write_text("{not json", encoding="utf-8")
            code = reg_main(["--date", "2026-08-20", "--root", str(root)])
            self.assertEqual(code, 2)

    def test_generate_registration_helper(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _layout(root)
            path = generate_registration(
                date(2026, 8, 20),
                root=root,
                settings={},
            )
            self.assertEqual(path.name, "registration.xlsx")
            self.assertTrue(path.is_file())


if __name__ == "__main__":
    unittest.main()
