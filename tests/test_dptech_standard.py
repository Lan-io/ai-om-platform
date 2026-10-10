"""DPtech LSW + ADX standard profile: command table, parser fixtures, timestamps."""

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
from aion.thresholds import DEFAULT_THRESHOLDS  # noqa: E402
from aion.parsers.dptech_standard import (  # noqa: E402
    TEMP_ABNORMAL_C,
    parse_dptech_clock_line,
    parse_dptech_log_timestamp,
    parse_dptech_standard,
)
from aion.profiles.standard import (  # noqa: E402
    get_standard_commands,
    supports_standard_profile,
)

_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "dptech_lsw6600_standard"
_ADX_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "dptech_adx3000_standard"
_TZ8 = timezone(timedelta(hours=8))
_NOW = datetime(2026, 8, 15, 12, 0, 0, tzinfo=_TZ8)
_ADX_NOW = datetime(2026, 8, 16, 23, 40, 0, tzinfo=_TZ8)


def _load_dev05_raw() -> dict[str, str]:
    def read(name: str) -> str:
        path = _FIXTURES / name
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    return {
        "device": read("device.txt"),
        "stack": read("stack.txt"),
        "power": read("power.txt"),
        "fan": read("fan.txt"),
        "environment": read("environment.txt"),
        "log": read("log.txt"),
        "clock": read("clock.txt"),
        "ntp": read("ntp.txt"),
    }


class TestDPtechStandardCommandTable(unittest.TestCase):
    def test_lsw_all_optional(self) -> None:
        cmds = get_standard_commands("DPtech", "switch")
        self.assertTrue(cmds)
        self.assertTrue(all(not c.required for c in cmds))
        by_name = {c.name: c.command for c in cmds}
        self.assertEqual(
            by_name,
            {
                "device": "show device",
                "stack": "show vsm",
                "power": "show environment power",
                "fan": "show environment fan",
                "environment": "show environment",
                "log": "show logging syslog recent 50",
                "clock": "show clock",
                "ntp": "show ntp status",
            },
        )
        self.assertNotIn("show alarm", " ".join(by_name.values()))
        self.assertNotEqual(by_name.get("log"), "show logging")

    def test_adx_all_optional_independent_table(self) -> None:
        self.assertTrue(supports_standard_profile("DPtech", "loadbalancer"))
        cmds = get_standard_commands("DPtech", "loadbalancer")
        self.assertTrue(cmds)
        self.assertTrue(all(not c.required for c in cmds))
        by_name = {c.name: c.command for c in cmds}
        self.assertEqual(
            by_name,
            {
                "device": "show device",
                "ha": "show hotbackup state",
                "ha_config": "show hotbackup configuration",
                "power": "show environment power",
                "fan": "show environment fan",
                "environment": "show environment",
                "log": "show logging syslog recent 50",
                "clock": "show clock",
                "ntp": "show ntp status",
            },
        )
        joined = " ".join(by_name.values())
        self.assertNotIn("show vsm", joined)
        self.assertNotIn("show stack", joined)
        self.assertNotIn("show alarm", joined)
        self.assertNotEqual(by_name.get("log"), "show logging")
        lsw = {c.name: c.command for c in get_standard_commands("DPtech", "switch")}
        self.assertNotEqual(by_name, lsw)
        self.assertFalse(supports_standard_profile("DPtech"))
        with self.assertRaises(ValueError):
            get_standard_commands("DPtech")
        with self.assertRaises(ValueError):
            get_standard_commands("DPtech", "firewall")


class TestDPtechTimestamps(unittest.TestCase):
    def test_log_iso(self) -> None:
        line = "| 2026-08-15 00:04:01  | Notifications | SYSM | foo"
        ts = parse_dptech_log_timestamp(line, _TZ8)
        self.assertIsNotNone(ts)
        assert ts is not None
        self.assertEqual(ts.year, 2026)
        self.assertEqual(ts.month, 8)
        self.assertEqual(ts.day, 15)
        self.assertEqual(ts.hour, 0)
        self.assertEqual(ts.minute, 4)

    def test_clock_ctime(self) -> None:
        dt = parse_dptech_clock_line("Sun Aug 16 20:52:44 2026 GMT +8:00")
        self.assertIsNotNone(dt)
        assert dt is not None
        self.assertEqual(dt.year, 2026)
        self.assertEqual(dt.month, 8)
        self.assertEqual(dt.day, 16)
        self.assertEqual(dt.hour, 20)
        self.assertEqual(dt.minute, 52)

    def test_garbage(self) -> None:
        self.assertIsNone(parse_dptech_log_timestamp("no time", _TZ8))
        self.assertIsNone(parse_dptech_clock_line("nope"))


class TestDPtechStandardParser(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = _load_dev05_raw()
        self.parsed = parse_dptech_standard(self.raw, now=_NOW)

    def test_vsm_stack(self) -> None:
        stack = self.parsed["stack"]
        self.assertEqual(stack["stack_type"], "vsm")
        self.assertEqual(stack["raw_source"], "stack")
        self.assertEqual(len(stack["members"]), 2)
        roles = {m["chassis_id"]: m["role"] for m in stack["members"]}
        self.assertEqual(roles[0], "Master")
        self.assertEqual(roles[1], "Slave")

    def test_environment(self) -> None:
        env = self.parsed["environment"]
        self.assertEqual(env["power"]["present"], 4)
        self.assertEqual(env["power"]["count"], 4)
        self.assertEqual(env["fans"]["present"], 4)
        self.assertEqual(env["fans"]["items"][0]["mode"], "Low")
        temp = env["temperature"]
        self.assertEqual(temp["source"], "environment")
        self.assertEqual(temp["count"], 6)
        self.assertEqual(temp["max_c"], 54)
        # Fixture max 54 °C is below TEMP_ABNORMAL_C; not a dead "always 0" rule.
        self.assertEqual(TEMP_ABNORMAL_C, int(DEFAULT_THRESHOLDS.temp_abnormal_c))
        self.assertLess(temp["max_c"], TEMP_ABNORMAL_C)
        self.assertEqual(temp["abnormal"], 0)

    def test_abnormal_power_stays_a_fault_state(self) -> None:
        parsed = parse_dptech_standard(
            {"power": "Power[0] status: Abnormal.\nPower[1] status: Normal.\n"},
            now=_NOW,
        )
        items = parsed["environment"]["power"]["items"]
        abnormal = next(item for item in items if item["id"] == "PWR0")
        normal = next(item for item in items if item["id"] == "PWR1")
        self.assertEqual(abnormal["state"].lower(), "abnormal")
        self.assertNotEqual(str(abnormal["online"]).lower(), "absent")
        self.assertEqual(normal["online"], "Present")
        self.assertEqual(parsed["environment"]["power"]["present"], 1)

    def test_sensor_exactly_at_threshold_is_abnormal(self) -> None:
        text = (
            "Temperature(Celsius):\n"
            "Slot ID   Board Name Board Temperature    CPU Temperature    "
            "Switch-chip Temperature\n"
            f"0 EDGE        {TEMP_ABNORMAL_C - 1} 30 {TEMP_ABNORMAL_C} \n"
        )
        temp = parse_dptech_standard({"environment": text}, now=_NOW)[
            "environment"
        ]["temperature"]
        self.assertEqual(temp["abnormal"], 1)
        by_sensor = {i["sensor"]: i for i in temp["items"]}
        self.assertEqual(by_sensor["board"]["status"], "Normal")
        self.assertEqual(by_sensor["switch-chip"]["status"], "Abnormal")
        self.assertEqual(temp["max_c"], TEMP_ABNORMAL_C)

    def test_no_fake_active_alarms(self) -> None:
        alarms = self.parsed["alarms"]
        self.assertEqual(alarms["active_count"], 0)
        self.assertEqual(alarms["active_sample"], [])
        self.assertIsNone(alarms["max_severity"])
        self.assertGreater(alarms["log_count"], 10)
        self.assertEqual(alarms["time_filter"], "parsed")
        self.assertGreater(alarms["recent_log_last_24h_count"], 0)
        far = parse_dptech_standard(
            self.raw, now=datetime(2026, 8, 20, 12, 0, tzinfo=_TZ8)
        )
        self.assertEqual(far["alarms"]["recent_log_last_24h_count"], 0)

    def test_clock_ntp(self) -> None:
        clock = self.parsed["clock"]
        self.assertEqual(clock["device_time"], "2026-08-16 20:52:44+08:00")
        self.assertTrue(clock["ntp_synchronized"])
        self.assertIn("synchronized", clock["ntp_detail"] or "")
        self.assertIn("4", clock["ntp_detail"] or "")

    def test_empty_does_not_raise(self) -> None:
        empty = parse_dptech_standard({}, now=_NOW)
        self.assertEqual(empty["alarms"]["active_count"], 0)
        self.assertIsNone(empty["stack"]["stack_type"])


def _load_dev03_raw() -> dict[str, str]:
    def read(name: str) -> str:
        path = _ADX_FIXTURES / name
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    return {
        "device": read("device.txt"),
        "ha": read("ha.txt"),
        "ha_config": read("ha_config.txt"),
        "power": read("power.txt"),
        "fan": read("fan.txt"),
        "environment": read("environment.txt"),
        "log": read("log.txt"),
        "clock": read("clock.txt"),
        "ntp": read("ntp.txt"),
    }


class TestDPtechAdxStandardParser(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = _load_dev03_raw()
        self.parsed = parse_dptech_standard(self.raw, now=_ADX_NOW)

    def test_hotbackup_stack(self) -> None:
        stack = self.parsed["stack"]
        self.assertEqual(stack["stack_type"], "hotbackup")
        self.assertEqual(stack["raw_source"], "ha+ha_config")
        self.assertEqual(len(stack["members"]), 1)
        local = stack["members"][0]
        self.assertEqual(local["role"], "Master")
        self.assertEqual(local["priority"], 255)
        self.assertEqual(local["mode"], "silence")
        self.assertTrue(local["enabled"])
        self.assertEqual(local["neighbor_priority"], 255)
        self.assertEqual(local["heartbeat_if"], "bond0")
        self.assertEqual(local["sync_port"], "bond0")

    def test_environment_box_no_frame(self) -> None:
        env = self.parsed["environment"]
        self.assertEqual(env["power"]["present"], 2)
        self.assertEqual(env["power"]["count"], 2)
        self.assertIsNone(env["power"]["items"][0]["chassis"])
        self.assertEqual(env["power"]["items"][0]["id"], "PWR0")
        self.assertEqual(env["fans"]["present"], 4)
        self.assertEqual(env["fans"]["count"], 4)
        self.assertIsNone(env["fans"]["items"][0]["chassis"])
        self.assertEqual(env["fans"]["items"][0]["mode"], "Low")
        temp = env["temperature"]
        self.assertEqual(temp["source"], "environment")
        self.assertEqual(temp["count"], 3)
        self.assertEqual(temp["max_c"], 41)
        self.assertLess(temp["max_c"], TEMP_ABNORMAL_C)
        self.assertEqual(temp["abnormal"], 0)

    def test_hot_reading_counts_as_abnormal(self) -> None:
        hot = (
            "Temperature(Celsius):\n"
            "Slot ID   Board Name Board Temperature    CPU Temperature    "
            "Switch-chip Temperature\n"
            f"0 HOTBOARD      26 53 {TEMP_ABNORMAL_C + 5} \n"
        )
        parsed = parse_dptech_standard({"environment": hot}, now=_NOW)
        temp = parsed["environment"]["temperature"]
        self.assertGreater(temp["abnormal"], 0)
        self.assertGreaterEqual(temp["max_c"], TEMP_ABNORMAL_C)
        hot_items = [i for i in temp["items"] if i["current_c"] >= TEMP_ABNORMAL_C]
        self.assertTrue(hot_items)
        self.assertTrue(all(str(i["status"]).lower() != "normal" for i in hot_items))

    def test_no_fake_active_alarms_dirty_log_ok(self) -> None:
        alarms = self.parsed["alarms"]
        self.assertEqual(alarms["active_count"], 0)
        self.assertEqual(alarms["active_sample"], [])
        self.assertGreater(alarms["log_count"], 10)
        self.assertEqual(alarms["time_filter"], "parsed")
        self.assertGreater(alarms["recent_log_last_24h_count"], 0)
        far = parse_dptech_standard(
            self.raw, now=datetime(2026, 8, 20, 12, 0, tzinfo=_TZ8)
        )
        self.assertEqual(far["alarms"]["recent_log_last_24h_count"], 0)
        self.assertEqual(far["alarms"]["active_count"], 0)

    def test_clock_ntp_unsync(self) -> None:
        clock = self.parsed["clock"]
        self.assertEqual(clock["device_time"], "2026-08-16 23:36:19+08:00")
        self.assertFalse(clock["ntp_synchronized"])
        self.assertIn("unsynchronized", clock["ntp_detail"] or "")
        self.assertIn("16", clock["ntp_detail"] or "")

    def test_ha_only_still_hotbackup(self) -> None:
        parsed = parse_dptech_standard({"ha": self.raw["ha"]}, now=_ADX_NOW)
        self.assertEqual(parsed["stack"]["stack_type"], "hotbackup")
        self.assertEqual(parsed["stack"]["raw_source"], "ha")
        self.assertEqual(parsed["stack"]["members"][0]["role"], "Master")


class TestCollectDPtechStandardWiring(unittest.TestCase):
    def test_writes_json_lsw_wiring(self) -> None:
        raw = _load_dev05_raw()
        command_out = {
            "show device": raw["device"],
            "show vsm": raw["stack"],
            "show environment power": raw["power"],
            "show environment fan": raw["fan"],
            "show environment": raw["environment"],
            "show logging syslog recent 50": raw["log"],
            "show clock": raw["clock"],
            "show ntp status": raw["ntp"],
        }
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        )
        json.dump(
            [
                {
                    "id": "dev-05",
                    "hostname": "JYFWZX-9F-Access-LSW6600-stack",
                    "management_ip": "10.0.0.5",
                    "vendor": "DPtech",
                    "model": "LSW6600-24XGS2CQ",
                    "device_type": "switch",
                    "enabled": True,
                    "username": "nmclaw",
                    "ssh_port": 22,
                    "ssh_key": "nmclaw_rsa",
                }
            ],
            tmp,
            ensure_ascii=False,
        )
        tmp.close()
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
                "dev-05",
                profile="standard",
                inventory_path=Path(tmp.name),
                settings={"ssh": {}},
                day=datetime(2026, 8, 16).date(),
                project_root=work,
            )

        self.assertTrue(result.success)
        data = work / "data" / "2026-08-16" / "dev-05"
        for name in (
            "stack.json",
            "environment.json",
            "alarms.json",
            "clock.json",
            "meta_standard.json",
        ):
            self.assertTrue((data / name).is_file(), name)
        stack = json.loads((data / "stack.json").read_text(encoding="utf-8"))
        self.assertEqual(stack["stack_type"], "vsm")
        alarms = json.loads((data / "alarms.json").read_text(encoding="utf-8"))
        self.assertEqual(alarms["active_count"], 0)

    def test_adx_writes_hotbackup_json(self) -> None:
        raw = _load_dev03_raw()
        command_out = {
            "show device": raw["device"],
            "show hotbackup state": raw["ha"],
            "show hotbackup configuration": raw["ha_config"],
            "show environment power": raw["power"],
            "show environment fan": raw["fan"],
            "show environment": raw["environment"],
            "show logging syslog recent 50": raw["log"],
            "show clock": raw["clock"],
            "show ntp status": raw["ntp"],
        }
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        )
        json.dump(
            [
                {
                    "id": "dev-03",
                    "hostname": "JYFWZX-9F-Access-ADX3000-1-M",
                    "management_ip": "10.0.0.3",
                    "vendor": "DPtech",
                    "model": "ADX3000-TS-XI",
                    "device_type": "loadbalancer",
                    "enabled": True,
                    "username": "nmclaw",
                    "ssh_port": 22,
                    "ssh_key": "nmclaw_rsa",
                }
            ],
            tmp,
            ensure_ascii=False,
        )
        tmp.close()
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
                "dev-03",
                profile="standard",
                inventory_path=Path(tmp.name),
                settings={"ssh": {}},
                day=datetime(2026, 8, 16).date(),
                project_root=work,
            )

        self.assertTrue(result.success)
        data = work / "data" / "2026-08-16" / "dev-03"
        for name in (
            "stack.json",
            "environment.json",
            "alarms.json",
            "clock.json",
            "meta_standard.json",
        ):
            self.assertTrue((data / name).is_file(), name)
        stack = json.loads((data / "stack.json").read_text(encoding="utf-8"))
        self.assertEqual(stack["stack_type"], "hotbackup")
        alarms = json.loads((data / "alarms.json").read_text(encoding="utf-8"))
        self.assertEqual(alarms["active_count"], 0)
        clock = json.loads((data / "clock.json").read_text(encoding="utf-8"))
        self.assertFalse(clock["ntp_synchronized"])


if __name__ == "__main__":
    unittest.main()
