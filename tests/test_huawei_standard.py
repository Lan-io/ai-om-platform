"""Huawei standard profile: command table, parser fixtures, collect wiring."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.collect import collect_one  # noqa: E402
from aion.parsers.huawei_standard import parse_huawei_standard  # noqa: E402
from aion.profiles.standard import (  # noqa: E402
    get_standard_commands,
    supports_standard_profile,
)

_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "huawei_s12700e_standard"
_TZ8 = timezone(timedelta(hours=8))
# Device clock in fixtures is 2026-08-14 14:45:11+08:00
_NOW = datetime(2026, 8, 14, 15, 0, 0, tzinfo=_TZ8)


def _load_dev02_raw() -> dict[str, str]:
    """Map logical names to T1 fixtures (file names are not always the command)."""

    def read(name: str) -> str:
        path = _FIXTURES / name
        if not path.is_file():
            return ""
        return path.read_text(encoding="utf-8")

    return {
        "device": read("device.txt"),
        "css_status": read("stack.txt"),
        "power": read("power.txt"),
        "fan": read("fan.txt"),
        "temperature": read("environment.txt"),
        "health": read("health.txt"),
        "alarm_active": read("alarm_active.txt"),
        "trapbuffer": read("trapbuffer.txt"),
        "logbuffer": read("logbuffer.txt"),
        "clock": read("clock.txt"),
        "ntp": read("ntp.txt"),
    }


def _load_s5720_raw() -> dict[str, str]:
    """Map logical names to the dev-08 S5720 fixtures."""
    d = Path(__file__).resolve().parent / "fixtures" / "huawei_s5720_standard"

    def read(name: str) -> str:
        path = d / name
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    return {
        "device": read("device.txt"),
        "stack": read("stack.txt"),
        "power": read("power.txt"),
        "fan": read("fan.txt"),
        "temperature": read("environment.txt"),
        "alarm_active": read("alarm_active.txt"),
        "trapbuffer": read("trapbuffer.txt"),
        "logbuffer": read("logbuffer.txt"),
        "clock": read("clock.txt"),
        "ntp": read("ntp.txt"),
    }


class TestStandardCommandTable(unittest.TestCase):
    def test_huawei_all_optional_and_locked_commands(self) -> None:
        cmds = get_standard_commands("Huawei", device_type="switch")
        self.assertTrue(cmds)
        self.assertTrue(all(not c.required for c in cmds))
        self.assertTrue(all(not c.is_config for c in cmds))
        by_name = {c.name: c.command for c in cmds}
        self.assertEqual(
            by_name,
            {
                "device": "display device",
                "stack": "display stack",
                "css_status": "display css status",
                "power": "display power",
                "fan": "display fan",
                "environment": "display environment",
                "temperature": "display temperature all",
                "health": "display health",
                "alarm_active": "display alarm active",
                "trapbuffer": "display trapbuffer size 50",
                "logbuffer": "display logbuffer size 50",
                "clock": "display clock",
                "ntp": "display ntp status",
                "ntp_service": "display ntp-service status",
            },
        )
        joined = " ".join(by_name.values())
        self.assertNotIn("alarm information", joined)
        self.assertNotIn("environment version", joined)

    def test_same_table_for_firewall_and_wlc(self) -> None:
        switch = [c.command for c in get_standard_commands("Huawei", "switch")]
        self.assertEqual(
            switch,
            [c.command for c in get_standard_commands("Huawei", "firewall")],
        )
        self.assertEqual(
            switch,
            [c.command for c in get_standard_commands("Huawei", "wlc")],
        )

    def test_other_vendor_raises(self) -> None:
        self.assertTrue(supports_standard_profile("Huawei"))
        self.assertTrue(supports_standard_profile("H3C"))
        self.assertTrue(supports_standard_profile("DPtech", "switch"))
        self.assertTrue(supports_standard_profile("DPtech", "loadbalancer"))
        self.assertFalse(supports_standard_profile("DPtech"))
        adx = get_standard_commands("DPtech", "loadbalancer")
        self.assertTrue(any(c.name == "ha" for c in adx))
        self.assertFalse(any("vsm" in c.command for c in adx))
        with self.assertRaises(ValueError):
            get_standard_commands("Cisco")
        self.assertFalse(supports_standard_profile("Cisco"))


class TestHuaweiStandardParser(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = _load_dev02_raw()
        self.parsed = parse_huawei_standard(self.raw, now=_NOW)

    def test_stack_css_two_members(self) -> None:
        stack = self.parsed["stack"]
        self.assertEqual(stack["stack_type"], "css")
        self.assertEqual(stack["raw_source"], "css_status")
        self.assertEqual(len(stack["members"]), 2)
        self.assertEqual(stack["members"][0]["chassis_id"], 1)
        self.assertEqual(stack["members"][0]["role"], "Master")
        self.assertEqual(stack["members"][0]["priority"], 100)
        self.assertEqual(stack["members"][1]["role"], "Standby")
        self.assertEqual(stack["members"][1]["priority"], 10)

    def test_environment_power_fan_temp(self) -> None:
        env = self.parsed["environment"]
        power = env["power"]
        self.assertGreaterEqual(power["present"], 8)
        self.assertEqual(power["supplying"], 4)
        self.assertTrue(any(i["id"] == "PWR1" and i["chassis"] == 1 for i in power["items"]))
        fans = env["fans"]
        self.assertEqual(fans["present"], 8)
        self.assertEqual(fans["count"], 8)
        temp = env["temperature"]
        self.assertEqual(temp["source"], "temperature")
        self.assertEqual(temp["count"], 14)
        self.assertEqual(temp["abnormal"], 0)
        self.assertEqual(temp["max_c"], 41)

    def test_temperature_fallback_from_health(self) -> None:
        raw = dict(self.raw)
        raw.pop("temperature", None)
        parsed = parse_huawei_standard(raw, now=_NOW)
        temp = parsed["environment"]["temperature"]
        self.assertEqual(temp["source"], "health")
        self.assertGreaterEqual(temp["count"], 7)
        self.assertLess(temp["count"], 40)
        self.assertIsNotNone(temp["max_c"])

    def test_active_sample_keeps_more_than_eight_lines(self) -> None:
        rows = []
        for idx in range(1, 12):
            rows.append(
                f'{idx}/Independent/2026-08-18 11:00:00+08:00/-/0x1/'
                f"hwPortDown/Major/Start/ The physical status of the port "
                f'changed to Down. (EntPhysicalName="GigabitEthernet4/0/{idx}", '
                f'PortDownReason="LOS")'
            )
        parsed = parse_huawei_standard(
            {"alarm_active": "\n".join(rows)},
            now=_NOW,
        )
        alarms = parsed["alarms"]
        self.assertEqual(alarms["active_count"], 11)
        self.assertEqual(len(alarms["active_sample"]), 11)
        self.assertIn("GigabitEthernet4/0/11", alarms["active_sample"][-1])

    def test_empty_alarm_active_is_zero(self) -> None:
        alarms = self.parsed["alarms"]
        self.assertEqual(self.raw["alarm_active"].strip(), "")
        self.assertEqual(alarms["active_count"], 0)
        self.assertEqual(alarms["active_sample"], [])

    def test_missing_alarm_key_is_zero(self) -> None:
        parsed = parse_huawei_standard({}, now=_NOW)
        self.assertEqual(parsed["alarms"]["active_count"], 0)
        self.assertEqual(parsed["stack"]["stack_type"], None)
        self.assertEqual(parsed["clock"]["ntp_synchronized"], None)

    def test_no_alarm_phrase(self) -> None:
        parsed = parse_huawei_standard(
            {"alarm_active": "----------------------------------------------------------------------------\n NO alarm \n"},
            now=_NOW,
        )
        self.assertEqual(parsed["alarms"]["active_count"], 0)

    def test_logs_and_24h_filter(self) -> None:
        alarms = self.parsed["alarms"]
        self.assertGreater(alarms["trap_count"], 10)
        self.assertGreater(alarms["log_count"], 10)
        self.assertEqual(alarms["time_filter"], "parsed")
        self.assertEqual(alarms["recent_log_last_24h_count"], alarms["log_count"])
        self.assertGreater(len(alarms["recent_log_sample"]), 0)
        self.assertLessEqual(len(alarms["recent_log_sample"]), 8)
        # Traps are Aug 15 2025 — outside 24h of fixture clock; logs are same day.
        far = parse_huawei_standard(self.raw, now=datetime(2026, 8, 20, 12, 0, tzinfo=_TZ8))
        self.assertEqual(far["alarms"]["recent_log_last_24h_count"], 0)
        self.assertEqual(far["alarms"]["time_filter"], "parsed")

    def test_clock_and_ntp(self) -> None:
        clock = self.parsed["clock"]
        self.assertEqual(clock["device_time"], "2026-08-14 14:45:11+08:00")
        self.assertEqual(clock["timezone"], "UTC+08:00")
        self.assertTrue(clock["ntp_synchronized"])
        self.assertIn("synchronized", clock["ntp_detail"] or "")
        self.assertIn("4", clock["ntp_detail"] or "")

    def test_istack_when_no_css(self) -> None:
        parsed = parse_huawei_standard(
            {"stack": "MemberID Role     Priority\n0        Master   150\n1        Standby  100\n"},
            now=_NOW,
        )
        self.assertEqual(parsed["stack"]["stack_type"], "stack")
        self.assertEqual(parsed["stack"]["raw_source"], "stack")
        self.assertEqual(len(parsed["stack"]["members"]), 2)

    def test_never_raises_on_garbage(self) -> None:
        parsed = parse_huawei_standard(
            {"css_status": "???", "power": "not a table", "logbuffer": "hello"},
            now=_NOW,
        )
        self.assertEqual(parsed["alarms"]["time_filter"], "none")
        self.assertEqual(parsed["alarms"]["recent_log_last_24h_count"], 0)
        self.assertIn("stack", parsed)
        self.assertIn("environment", parsed)

    def test_no_power_information_notice_is_not_source(self) -> None:
        parsed = parse_huawei_standard(
            {"power": "Info: There is no power information.\n"},
            now=_NOW,
        )
        power = parsed["environment"]["power"]
        self.assertIsNone(power["source"])
        self.assertEqual(power["count"], 0)


class TestHuaweiS5720StandardParser(unittest.TestCase):
    """Non-CSS access switch fixtures (dev-08)."""

    def setUp(self) -> None:
        self.raw = _load_s5720_raw()
        self.now = datetime(2026, 8, 14, 16, 20, 0, tzinfo=_TZ8)
        self.parsed = parse_huawei_standard(self.raw, now=self.now)

    def test_istack_single_member_not_css(self) -> None:
        stack = self.parsed["stack"]
        self.assertEqual(stack["stack_type"], "stack")
        self.assertEqual(stack["raw_source"], "stack")
        self.assertEqual(len(stack["members"]), 1)
        self.assertEqual(stack["members"][0]["chassis_id"], 0)
        self.assertEqual(stack["members"][0]["role"], "Master")
        self.assertEqual(stack["members"][0]["priority"], 100)

    def test_power_no_table(self) -> None:
        power = self.parsed["environment"]["power"]
        self.assertEqual(power["count"], 0)
        self.assertEqual(power["present"], 0)
        self.assertEqual(power["items"], [])

    def test_fan_slot_format(self) -> None:
        fans = self.parsed["environment"]["fans"]
        self.assertEqual(fans["present"], 1)
        self.assertEqual(fans["items"][0]["id"], "FAN1")
        self.assertEqual(fans["items"][0]["speed"], "30%")
        self.assertEqual(fans["items"][0]["mode"], "AUTO")

    def test_temperature_na_sensor(self) -> None:
        temp = self.parsed["environment"]["temperature"]
        self.assertEqual(temp["source"], "temperature")
        self.assertEqual(temp["count"], 1)
        self.assertEqual(temp["abnormal"], 0)
        self.assertEqual(temp["max_c"], 46)
        self.assertEqual(temp["items"][0]["slot"], 0)

    def test_one_active_alarm(self) -> None:
        alarms = self.parsed["alarms"]
        self.assertEqual(alarms["active_count"], 1)
        self.assertEqual(len(alarms["active_sample"]), 1)
        self.assertIn("hwPortPhysicalEthHalfDuplexAlarm", alarms["active_sample"][0])
        self.assertEqual(alarms["max_severity"], "WARNING")

    def test_max_severity_picks_highest_level(self) -> None:
        warning = (
            "7/Independent/2026-08-14 10:00:00+08:00/-/0x1/"
            "hwPortPhysicalEthHalfDuplexAlarm/Warning/Start/half"
        )
        critical = (
            "8/Independent/2026-08-14 11:00:00+08:00/-/0x2/"
            "hwBoardInvalid/Critical/Start/board"
        )
        parsed = parse_huawei_standard(
            {"alarm_active": warning + "\n" + critical},
            now=self.now,
        )
        self.assertEqual(parsed["alarms"]["active_count"], 2)
        self.assertEqual(parsed["alarms"]["max_severity"], "CRITICAL")

    def test_logs_today_are_in_24h(self) -> None:
        alarms = self.parsed["alarms"]
        self.assertGreater(alarms["trap_count"], 5)
        self.assertGreater(alarms["log_count"], 5)
        self.assertEqual(alarms["time_filter"], "parsed")
        self.assertGreater(alarms["recent_log_last_24h_count"], 0)

    def test_clock_ntp(self) -> None:
        clock = self.parsed["clock"]
        self.assertTrue(clock["device_time"].startswith("2026-08-14"))
        self.assertTrue(clock["ntp_synchronized"])


class TestCollectStandardWiring(unittest.TestCase):
    def _inventory(self, devices: list[dict]) -> Path:
        tmp = tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".json",
            delete=False,
            encoding="utf-8",
        )
        json.dump(devices, tmp, ensure_ascii=False)
        tmp.close()
        self.addCleanup(lambda: Path(tmp.name).unlink(missing_ok=True))
        return Path(tmp.name)

    def test_writes_standard_json_not_config_backup(self) -> None:
        raw = _load_dev02_raw()
        command_out = {
            "display device": raw["device"],
            "display stack": "Error: Unrecognized command found at '^' position.\n",
            "display css status": raw["css_status"],
            "display power": raw["power"],
            "display fan": raw["fan"],
            "display environment": "Error: Incomplete command found at '^' position.\n",
            "display temperature all": raw["temperature"],
            "display health": raw["health"],
            "display alarm active": raw["alarm_active"],
            "display trapbuffer size 50": raw["trapbuffer"],
            "display logbuffer size 50": raw["logbuffer"],
            "display clock": raw["clock"],
            "display ntp status": raw["ntp"],
            "display ntp-service status": "Error: Unrecognized command found at '^' position.\n",
        }
        inv = self._inventory(
            [
                {
                    "id": "dev-02",
                    "hostname": "JYFWZX-9F-Core-S12700E-stack",
                    "management_ip": "10.0.0.8",
                    "vendor": "Huawei",
                    "model": "S12700E-8",
                    "device_type": "switch",
                    "enabled": True,
                    "username": "nmclaw",
                    "ssh_port": 22,
                    "ssh_key": "nmclaw_ecdsa",
                }
            ]
        )
        work = Path(tempfile.mkdtemp())
        key = work / "dummy_key"
        key.write_text("x", encoding="utf-8")

        class _FakeClient:
            def __init__(self, **_kwargs: object) -> None:
                pass

            def __enter__(self) -> "_FakeClient":
                return self

            def __exit__(self, *_exc: object) -> None:
                return None

            def run(self, command: str, timeout: float | None = None) -> str:
                return command_out.get(command, "")

        with (
            patch("aion.collect.SSHClient", _FakeClient),
            patch("aion.collect.resolve_device_ssh_key", return_value=key),
        ):
            result = collect_one(
                "dev-02",
                profile="standard",
                inventory_path=inv,
                settings={"ssh": {}},
                day=datetime(2026, 8, 14).date(),
                project_root=work,
            )

        self.assertTrue(result.success)
        self.assertEqual(result.exit_hint, 0)
        self.assertEqual(result.meta.get("profile"), "standard")
        data = work / "data" / "2026-08-14" / "dev-02"
        for name in (
            "stack.json",
            "environment.json",
            "alarms.json",
            "clock.json",
            "meta.json",
            "meta_standard.json",
        ):
            self.assertTrue((data / name).is_file(), name)
        self.assertFalse((data / "config_backup.json").exists())
        self.assertFalse((data / "identity.json").exists())
        stack = json.loads((data / "stack.json").read_text(encoding="utf-8"))
        self.assertEqual(stack["stack_type"], "css")
        alarms = json.loads((data / "alarms.json").read_text(encoding="utf-8"))
        self.assertEqual(alarms["active_count"], 0)
        meta = json.loads((data / "meta_standard.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["profile"], "standard")
        self.assertEqual(
            json.loads((data / "meta.json").read_text(encoding="utf-8"))["profile"],
            "standard",
        )
        by_name = {c["name"]: c for c in meta["commands"]}
        self.assertFalse(by_name["stack"]["ok"])
        self.assertTrue(by_name["css_status"]["ok"])
        self.assertTrue(by_name["alarm_active"]["ok"])
        self.assertFalse(by_name["environment"]["ok"])
        self.assertTrue(by_name["temperature"]["ok"])


class TestMetaProfileCoexistence(unittest.TestCase):
    """Same workdir: basic then standard must keep both meta_<profile>.json."""

    def test_basic_then_standard_keeps_both_metas(self) -> None:
        inv_file = tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        )
        json.dump(
            [
                {
                    "id": "dev-08",
                    "hostname": "box",
                    "management_ip": "10.0.0.8",
                    "vendor": "Huawei",
                    "model": "S5720",
                    "device_type": "switch",
                    "enabled": True,
                    "username": "nmclaw",
                    "ssh_port": 22,
                    "ssh_key": "nmclaw_rsa",
                }
            ],
            inv_file,
            ensure_ascii=False,
        )
        inv_file.close()
        self.addCleanup(lambda: Path(inv_file.name).unlink(missing_ok=True))
        work = Path(tempfile.mkdtemp())
        key = work / "dummy_key"
        key.write_text("x", encoding="utf-8")

        class _FakeClient:
            def __init__(self, **_kwargs: object) -> None:
                pass

            def __enter__(self) -> "_FakeClient":
                return self

            def __exit__(self, *_exc: object) -> None:
                return None

            def run(self, command: str, timeout: float | None = None) -> str:
                if "alarm active" in command:
                    return ""
                return f"# fixture for {command}\nOK\n"

        day = datetime(2026, 8, 14).date()
        kwargs = {
            "inventory_path": Path(inv_file.name),
            "settings": {"ssh": {}},
            "day": day,
            "project_root": work,
        }
        with (
            patch("aion.collect.SSHClient", _FakeClient),
            patch("aion.collect.resolve_device_ssh_key", return_value=key),
        ):
            basic = collect_one("dev-08", profile="basic", **kwargs)
            standard = collect_one("dev-08", profile="standard", **kwargs)

        self.assertTrue(basic.success)
        self.assertTrue(standard.success)
        data = work / "data" / "2026-08-14" / "dev-08"
        basic_meta = json.loads((data / "meta_basic.json").read_text(encoding="utf-8"))
        std_meta = json.loads((data / "meta_standard.json").read_text(encoding="utf-8"))
        last_meta = json.loads((data / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(basic_meta["profile"], "basic")
        self.assertEqual(std_meta["profile"], "standard")
        self.assertEqual(last_meta["profile"], "standard")
        self.assertTrue(any(c["name"] == "version" for c in basic_meta["commands"]))
        self.assertTrue(any(c["name"] == "css_status" for c in std_meta["commands"]))
        self.assertFalse(any(c["name"] == "css_status" for c in basic_meta["commands"]))


if __name__ == "__main__":
    unittest.main()
