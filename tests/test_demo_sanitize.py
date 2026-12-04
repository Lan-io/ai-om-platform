"""LAN-155 sanitized demo dataset: temp-dir fixtures only, no SSH, no collect."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.cockpit.api import dispatch  # noqa: E402
from aion.cockpit.deck import list_available_days, load_inventory_full  # noqa: E402
from aion.cockpit.read_model import load_inventory_meta  # noqa: E402
from aion.demo import DEMO_MANIFEST, is_demo_root  # noqa: E402
from aion.demo.sanitize import (  # noqa: E402
    DEMO_OWNER_NOTICE,
    SanitizeError,
    _OWNER_NOTICE,  # pyright: ignore[reportPrivateUsage]
    build_demo_dataset,
    build_plan,
    main,
    sanitize_text,
)

DAY = "2026-10-30"
SALT = bytes.fromhex("00112233445566778899aabbccddeeff")

SECRETS = (
    "HQ-9F-Core-S12700E-stack",
    "HQ-9F-Core-S12700E",
    "BR-2F-Access-S5120-1",
    "HQBLDG",
    "172.16.102.8",
    "172.16.255.6",
    "10.77.1.20",
    "fe80::1:2",
    "2001:4860:4860::8888",
    "00e0-fc12-3456",
    "00:1b:21:aa:bb:cc",
    "210305G08N10JB000043",
    "210305G08N10JB000044",
    "DPSN99887766",
    "nmclaw",
    "opsadmin",
    "To-Finance-Floor3",
    "D:\\field\\raw",
    # LAN-156: login names that only appear in device log phrasing
    "zhangsan01",
    "lisi.ops",
    "wangwu",
    "zhaoliu",
    "SSH user 11295",
    "某市示例单位",
    "13900001111",
)


def _write(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _field_root(root: Path) -> None:
    _write(
        root / "docs" / "device-inventory.json",
        [
            {
                "id": "dev-01",
                "hostname": "HQ-9F-Core-S12700E-stack",
                "management_ip": "172.16.102.8",
                "vendor": "Huawei",
                "model": "S12700E-8",
                "role": "core",
                "site": "HQBLDG",
                "enabled": True,
                "username": "nmclaw",
                "ssh_key": "nmclaw_rsa",
                "auth_method": "key",
                "ssh_port": 22,
                "notes": "rack B3 next to Finance",
                "tags": ["core", "stack"],
            },
            {
                "id": "dev-02",
                "hostname": "BR-2F-Access-S5120-1",
                "management_ip": "172.16.255.6",
                "vendor": "H3C",
                "model": "S5120-28C-EI",
                "role": "access",
                "site": "BR",
                "enabled": True,
                "username": "nmclaw",
            },
        ],
    )
    day = root / "data" / DAY
    _write(
        day / "summary_basic.json",
        {
            "profile": "basic",
            "eligible_count": 2,
            "attempted_count": 2,
            "succeeded_count": 2,
            "failed_count": 0,
            "devices": [
                {"device_id": "dev-01", "hostname": "HQ-9F-Core-S12700E-stack", "management_ip": "172.16.102.8", "status": "ok"},
                {"device_id": "dev-02", "hostname": "BR-2F-Access-S5120-1", "management_ip": "172.16.255.6", "status": "ok"},
            ],
        },
    )
    dev = day / "dev-01"
    _write(
        dev / "identity.json",
        {
            "hostname": "HQ-9F-Core-S12700E-stack",
            "model": "S12700E-8",
            "serial_number": "210305G08N10JB000043",
            "esns": ["210305G08N10JB000043", "210305G08N10JB000044"],
        },
    )
    _write(dev / "resources.json", {"cpu": {"system_cpu_usage_percent": 7.0}, "memory": {"memory_using_percent": 14.0}})
    _write(
        dev / "alarms.json",
        {
            "active_count": 1,
            "active_sample": [
                "1/Independent/2022-06-01 19:59:25+08:00/-/0xffdc2002/hwChassisFail/Critical/Start/ OID "
                "1.3.6.1.4.1.2011.5.25.219.2.1.3 The chassis partially failed."
            ],
            "recent_log_sample": [
                "Oct 29 2026 13:25:44+08:00 HQ-9F-Core-S12700E %%01SSH/5/LOGIN: User=opsadmin from 10.77.1.20 "
                "mac 00e0-fc12-3456 peer 00:1b:21:aa:bb:cc via fe80::1:2 dns 2001:4860:4860::8888 "
                "mask 255.255.255.0 wildcard 0.0.0.255 nmclaw sn: DPSN99887766 site HQBLDG.",
                "Oct 29 2026 13:25:42+08:00 neighbor BR-2F-Access-S5120-1 (172.16.255.6) up.",
                "SSHS/6/SSHS_CONNECT: SSH user zhangsan01 (IP: 10.77.1.21) connected.",
                "SSHS/6/SSHS_LOG: User lisi.ops logged out from 10.77.1.21.",
                "SHELL/4/SHELL_CMD_MATCHFAIL: -User=wangwu-IPAddr=10.77.1.21; Command display acl",
                "SSHS/6/SSHS_DISCONNECT: SSH user 11295 (IP: 10.77.1.21) disconnected.",
                "sshd: Change of username or service not allowed: (zhaoliu,ssh-connection)",
                "XMLCFG/6/WEB_AGENT_TIMEOUT: user zhangsan01 from 10.77.1.21, session timed out.",
                "IFNET: GE1/0/1 input 11295 packets; the user chose Y.",
            ],
        },
    )
    _write(
        dev / "interfaces.json",
        {"total": 2, "up": 1, "down": 1, "interfaces_sample": [{"name": "GE1/0/1", "description": "To-Finance-Floor3"}]},
    )
    _write(
        dev / "meta_basic.json",
        {
            "device_id": "dev-01",
            "hostname": "HQ-9F-Core-S12700E-stack",
            "management_ip": "172.16.102.8",
            "raw_dir": "D:\\field\\raw\\2026-10-30\\dev-01",
            "commands": [{"name": "version", "command": "display version", "ok": True, "raw_path": "D:\\field\\raw\\v.txt"}],
        },
    )
    _write(
        dev / "config_backup.json",
        {"bytes": 1234, "backup_path": "D:\\field\\backups\\dev-01.cfg", "status": "unchanged"},
    )
    _write(day / "dev-02" / "identity.json", {"hostname": "BR-2F-Access-S5120-1"})
    rep = root / "reports" / DAY
    _write(
        rep / "analysis.json",
        {
            "date": DAY,
            "healthy_devices": 1,
            "healthy_rate": 50,
            "risk_level": "LOW",
            "inspected_count": 2,
            "inventory_total": 2,
            "inspected": [
                {"device_id": "dev-01", "hostname": "HQ-9F-Core-S12700E-stack", "management_ip": "172.16.102.8", "basic_status": "ok", "cpu_percent": 7.0},
                {"device_id": "dev-02", "hostname": "BR-2F-Access-S5120-1", "management_ip": "172.16.255.6", "basic_status": "ok"},
            ],
            "risks": [
                {
                    "device_id": "dev-02",
                    "hostname": "BR-2F-Access-S5120-1",
                    "management_ip": "172.16.255.6",
                    "severity": "P3",
                    "code": "cpu_high",
                    "problem": "CPU 偏高",
                }
            ],
            "recommendations": ["BR-2F-Access-S5120-1（172.16.255.6）：检查 CPU。"],
        },
    )
    _write(
        rep / "daily_inspection.html",
        "<html><body>HQ-9F-Core-S12700E-stack 172.16.102.8 nmclaw last login zhangsan01"
        "<footer>© 某市示例单位信息中心　网络运维团队　联系电话：13900001111\n</footer></body></html>",
    )
    _write(rep / "registration.xlsx", "binary-not-published")
    _write(root / "raw" / DAY / "dev-01" / "display_version.txt", "RAW SECRET BODY")
    _write(root / "backups" / DAY / "dev-01.cfg", "CFG SECRET BODY")


def _all_text(root: Path) -> str:
    return "\n".join(p.read_bytes().decode("utf-8", errors="replace") for p in root.rglob("*") if p.is_file())


class TestBuildDemoDataset(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.src = base / "field"
        self.out = base / "demo"
        _field_root(self.src)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _build(self) -> None:
        report = build_demo_dataset(self.src, self.out, days=None, salt=SALT)
        self.assertEqual(report.leaks, [])

    def test_no_original_identifier_survives_anywhere(self) -> None:
        self._build()
        text = _all_text(self.out)
        for secret in SECRETS:
            self.assertNotIn(secret.lower(), text.lower(), secret)
        self.assertNotIn("RAW SECRET BODY", text)
        self.assertNotIn("CFG SECRET BODY", text)
        self.assertFalse((self.out / "raw").exists())
        self.assertFalse((self.out / "backups").exists())
        self.assertFalse((self.out / "reports" / DAY / "registration.xlsx").exists())
        self.assertTrue((self.out / "data" / "cockpit.sqlite").is_file())

    def test_results_and_technical_tokens_are_kept(self) -> None:
        self._build()
        res = json.loads((self.out / "data" / DAY / "dev-01" / "resources.json").read_text(encoding="utf-8"))
        self.assertEqual(res["cpu"]["system_cpu_usage_percent"], 7.0)
        alarms = json.loads((self.out / "data" / DAY / "dev-01" / "alarms.json").read_text(encoding="utf-8"))
        self.assertIn("1.3.6.1.4.1.2011.5.25.219.2.1.3", alarms["active_sample"][0])
        log = alarms["recent_log_sample"][0]
        self.assertIn("13:25:44+08:00", log)
        self.assertIn("255.255.255.0", log)
        self.assertIn("0.0.0.255", log)
        self.assertIn("User=***", log)
        analysis = json.loads((self.out / "reports" / DAY / "analysis.json").read_text(encoding="utf-8"))
        self.assertEqual((analysis["healthy_devices"], analysis["healthy_rate"]), (1, 50))
        self.assertEqual(analysis["risks"][0]["code"], "cpu_high")
        self.assertEqual(analysis["risks"][0]["problem"], "CPU 偏高")

    def test_log_accounts_masked_and_measurements_kept(self) -> None:
        self._build()
        alarms = json.loads((self.out / "data" / DAY / "dev-01" / "alarms.json").read_text(encoding="utf-8"))
        logs = alarms["recent_log_sample"]
        self.assertIn("SSH user operator (IP: 198.19.", logs[2])
        self.assertIn("User operator logged out", logs[3])
        self.assertIn("-User=operator-IPAddr=", logs[4])
        self.assertIn("SSH user operator (IP:", logs[5])
        self.assertIn("(operator,ssh-connection)", logs[6])
        self.assertIn("input 11295 packets; the user chose Y.", logs[8])
        html = (self.out / "reports" / DAY / "daily_inspection.html").read_text(encoding="utf-8")
        self.assertIn("last login operator", html)
        self.assertEqual(DEMO_OWNER_NOTICE, "© 夜巡 演示环境 · 脱敏数据")
        self.assertIsNotNone(_OWNER_NOTICE.fullmatch(DEMO_OWNER_NOTICE))
        # The footer line ends in a newline (CRLF on Windows), which must not leak into the match.
        self.assertIn(f"<footer>{DEMO_OWNER_NOTICE}\n</footer>", html)

    def test_scan_flags_account_left_in_log_phrasing(self) -> None:
        # Learning and masking disabled: the leak scan alone must still refuse to publish.
        demo = Path(self._tmp.name) / "demo4"
        with patch("aion.demo.sanitize._mask_account", lambda m: m.group(0)):
            with patch("aion.demo.sanitize._learn_accounts", lambda text, plan: None):
                report = build_demo_dataset(self.src, demo, days=None, salt=SALT)
        self.assertTrue(any(leak.endswith("account-in-log") for leak in report.leaks), report.leaks)
        self.assertFalse((demo / DEMO_MANIFEST).exists())

    def test_scan_flags_owner_notice_and_phone(self) -> None:
        demo = Path(self._tmp.name) / "demo5"
        with patch("aion.demo.sanitize.sanitize_text", lambda text, plan: text):
            report = build_demo_dataset(self.src, demo, days=None, salt=SALT)
        html_leaks = [leak for leak in report.leaks if leak.startswith(f"reports/{DAY}/daily_inspection.html")]
        self.assertIn(f"reports/{DAY}/daily_inspection.html: owner-notice", html_leaks)
        self.assertIn(f"reports/{DAY}/daily_inspection.html: phone", html_leaks)
        self.assertFalse((demo / DEMO_MANIFEST).exists())

    def test_phone_masked_only_in_context(self) -> None:
        plan = build_plan([], SALT)
        out = sanitize_text("联系电话：13900001111 Tel: +86 532-8888-6666 rx 13900001111 bytes", plan)
        self.assertEqual(out, "联系电话：*** Tel: *** rx 13900001111 bytes")

    def test_consistent_pseudonyms_and_inventory_allowlist(self) -> None:
        self._build()
        inv = json.loads((self.out / "docs" / "device-inventory.json").read_text(encoding="utf-8"))
        row = inv[0]
        self.assertNotIn("username", row)
        self.assertNotIn("ssh_key", row)
        self.assertNotIn("notes", row)
        self.assertTrue(row["hostname"].startswith("SITE-"))
        self.assertTrue(row["management_ip"].startswith("198.18."))
        ident = json.loads((self.out / "data" / DAY / "dev-01" / "identity.json").read_text(encoding="utf-8"))
        self.assertEqual(ident["hostname"], row["hostname"])
        self.assertTrue(ident["serial_number"].startswith("DEMO"))
        self.assertEqual(ident["esns"][0], ident["serial_number"])
        analysis = json.loads((self.out / "reports" / DAY / "analysis.json").read_text(encoding="utf-8"))
        dev02 = inv[1]
        self.assertIn(dev02["hostname"], analysis["recommendations"][0])
        self.assertIn(dev02["management_ip"], analysis["recommendations"][0])
        meta = json.loads((self.out / "data" / DAY / "dev-01" / "meta_basic.json").read_text(encoding="utf-8"))
        self.assertNotIn("raw_dir", meta)
        self.assertNotIn("raw_path", meta["commands"][0])
        iface = json.loads((self.out / "data" / DAY / "dev-01" / "interfaces.json").read_text(encoding="utf-8"))
        self.assertEqual(iface["interfaces_sample"][0]["description"], "")

    def test_same_salt_is_reproducible(self) -> None:
        self._build()
        first = (self.out / "docs" / "device-inventory.json").read_text(encoding="utf-8")
        other = Path(self._tmp.name) / "demo2"
        build_demo_dataset(self.src, other, days=None, salt=SALT)
        self.assertEqual(first, (other / "docs" / "device-inventory.json").read_text(encoding="utf-8"))

    def test_manifest_marks_dataset_and_api_reports_demo(self) -> None:
        self._build()
        manifest = json.loads((self.out / DEMO_MANIFEST).read_text(encoding="utf-8"))
        self.assertEqual(manifest["dataset"], "demo")
        self.assertTrue(manifest["sanitized"])
        self.assertEqual(manifest["last_day"], DAY)
        self.assertNotIn("salt", json.dumps(manifest))
        days = list_available_days(self.out)
        self.assertEqual(days["dataset"]["mode"], "demo")
        self.assertEqual(list_available_days(self.src)["dataset"]["mode"], "local")
        resp = dispatch(self.out, "GET", f"/api/fleet?date={DAY}", program_root=_ROOT)
        body = resp.body.decode("utf-8")
        self.assertEqual(resp.status, 200)
        for secret in SECRETS:
            self.assertNotIn(secret, body)

    def test_withheld_registration_is_reported_not_missing(self) -> None:
        self._build()
        row = next(r for r in list_available_days(self.out)["days"] if r["date"] == DAY)
        self.assertFalse(row["has_registration_xlsx"])
        self.assertEqual(row["withheld_exports"], ["registration.xlsx"])
        self.assertTrue(row["has_daily_inspection_html"])
        local = next(r for r in list_available_days(self.src)["days"] if r["date"] == DAY)
        self.assertEqual(local["withheld_exports"], [])
        export = dispatch(self.out, "GET", f"/export/daily_inspection.html?date={DAY}", program_root=_ROOT)
        self.assertEqual(export.status, 200)
        self.assertNotIn(b"172.16.", export.body)

    def test_demo_root_never_falls_back_to_program_inventory(self) -> None:
        self._build()
        (self.out / "docs" / "device-inventory.json").unlink()
        self.assertTrue(is_demo_root(self.out))
        self.assertEqual(load_inventory_meta(self.out, program_root=self.src), [])
        self.assertEqual(load_inventory_full(self.out, program_root=self.src), [])
        self.assertTrue(load_inventory_meta(self.src / "data", program_root=self.src))

    def test_leak_wipes_output_and_exits_3(self) -> None:
        with patch("aion.demo.sanitize.sanitize_text", lambda text, plan: text):
            report = build_demo_dataset(self.src, self.out, days=None, salt=SALT)
            self.assertTrue(report.leaks)
            self.assertFalse((self.out / DEMO_MANIFEST).exists())
            self.assertEqual([p for p in self.out.rglob("*") if p.is_file()], [])
            code = main(["--source", str(self.src), "--out", str(Path(self._tmp.name) / "demo3"), "--all-days"])
            self.assertEqual(code, 3)

    def test_refuses_unsafe_output_paths(self) -> None:
        self.assertEqual(main(["--source", str(self.src), "--out", str(self.src)]), 2)
        self.assertEqual(main(["--source", str(self.src), "--out", str(self.src / "data" / "demo")]), 2)
        busy = Path(self._tmp.name) / "busy"
        busy.mkdir()
        (busy / "keep.txt").write_text("x", encoding="utf-8")
        self.assertEqual(main(["--source", str(self.src), "--out", str(busy)]), 2)
        self.assertTrue((busy / "keep.txt").is_file())
        self.assertEqual(main(["--source", str(self.src), "--out", str(Path(self._tmp.name) / "x"), "--days", "0"]), 2)

    def test_days_window_takes_most_recent(self) -> None:
        older = self.src / "data" / "2026-10-01"
        older.mkdir(parents=True)
        report = build_demo_dataset(self.src, self.out, days=1, salt=SALT)
        self.assertEqual(report.days, [DAY])
        self.assertFalse((self.out / "data" / "2026-10-01").exists())


class TestSanitizeText(unittest.TestCase):
    def test_ip_boundaries(self) -> None:
        plan = build_plan([], SALT)
        out = sanitize_text("from 10.1.2.3. OID 1.3.6.1.4.1 v5.160 net 10.1.2.0/24", plan)
        self.assertNotIn("10.1.2.3", out)
        self.assertNotIn("10.1.2.0", out)
        self.assertIn("OID 1.3.6.1.4.1", out)
        self.assertIn("v5.160", out)
        self.assertTrue(out.startswith("from 198.19."))

    def test_unknown_hosts_get_generic_names(self) -> None:
        plan = build_plan([], SALT)
        self.assertTrue(plan.host("SomeRouter", None).startswith("HOST-"))
        self.assertEqual(date(2026, 10, 30).isoformat(), DAY)


class TestPlanLimits(unittest.TestCase):
    def test_too_many_management_addresses_fail_closed(self) -> None:
        rows = [
            {"id": f"dev-{i:03d}", "hostname": f"SW{i:03d}", "management_ip": f"10.9.{i // 200}.{i % 200 + 1}"}
            for i in range(255)
        ]
        with self.assertRaises(SanitizeError):
            build_plan(rows, SALT)
        plan = build_plan(rows[:254], SALT)
        self.assertEqual(len(plan.mgmt_ip), 254)
        self.assertTrue(all(ip.rsplit(".", 1)[1] != "255" for ip in plan.mgmt_ip.values()))


if __name__ == "__main__":
    unittest.main()


class TestRerenderReports(unittest.TestCase):
    """LAN-158 --rerender-reports: old days rendered with the current template, sanitized again."""

    BAD_DAY = "2026-10-29"

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.src = base / "field"
        self.out = base / "demo"
        _field_root(self.src)
        # The current renderer also reads the KPI counts block of a real analysis.json.
        good = self.src / "reports" / DAY / "analysis.json"
        payload = json.loads(good.read_text(encoding="utf-8"))
        payload["counts"] = {"fail_devices": 0, "alarm_devices": 1, "resource_high": 0, "ntp_unsync": 0}
        _write(good, payload)
        # A day whose analysis no longer fits the renderer (charts is not a mapping).
        rep = self.src / "reports" / self.BAD_DAY
        _write(rep / "analysis.json", {"date": self.BAD_DAY, "charts": "legacy-format"})
        _write(rep / "daily_inspection.html", "<html><body>OLD LAYOUT HQ-9F-Core-S12700E-stack 172.16.102.8</body></html>")
        _write(self.src / "data" / self.BAD_DAY / "summary_basic.json", {"profile": "basic", "devices": []})
        self.source_reports = {p: p.read_bytes() for p in (self.src / "reports").rglob("*") if p.is_file()}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_rerendered_with_current_template_and_sanitized(self) -> None:
        report = build_demo_dataset(self.src, self.out, days=None, salt=SALT, rerender_reports=True)
        self.assertEqual(report.leaks, [])
        self.assertEqual(report.rerendered, [DAY])
        html = (self.out / "reports" / DAY / "daily_inspection.html").read_text(encoding="utf-8")
        self.assertIn("拂晓简报", html)  # current template, not the fixture's bare page
        self.assertIn(DEMO_OWNER_NOTICE, html)
        for secret in SECRETS:
            self.assertNotIn(secret.lower(), html.lower(), secret)
        # The template's own footer (real owner and phone) never survives.
        self.assertNotIn("联系电话：1", html)

    def test_incompatible_day_falls_back_to_sanitized_original(self) -> None:
        report = build_demo_dataset(self.src, self.out, days=None, salt=SALT, rerender_reports=True)
        self.assertEqual([d for d, _ in report.rerender_fallback], [self.BAD_DAY])
        html = (self.out / "reports" / self.BAD_DAY / "daily_inspection.html").read_text(encoding="utf-8")
        self.assertIn("OLD LAYOUT", html)
        self.assertNotIn("HQ-9F-Core-S12700E-stack", html)
        self.assertNotIn("172.16.102.8", html)

    def test_source_reports_untouched(self) -> None:
        build_demo_dataset(self.src, self.out, days=None, salt=SALT, rerender_reports=True)
        after = {p: p.read_bytes() for p in (self.src / "reports").rglob("*") if p.is_file()}
        self.assertEqual(after, self.source_reports)

    def test_off_by_default_copies_sanitized_html(self) -> None:
        report = build_demo_dataset(self.src, self.out, days=None, salt=SALT)
        self.assertEqual((report.rerendered, report.rerender_fallback), ([], []))
        html = (self.out / "reports" / DAY / "daily_inspection.html").read_text(encoding="utf-8")
        self.assertNotIn("拂晓简报", html)

    def test_cli_flag_prints_fallback_days(self) -> None:
        import contextlib
        import io

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["--out", str(self.out), "--source", str(self.src), "--all-days", "--rerender-reports"])
        self.assertEqual(rc, 0)
        self.assertIn(f"[warn] {self.BAD_DAY}: kept the sanitized original report HTML", buf.getvalue())
