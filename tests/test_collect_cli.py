"""Tests for unified collect CLI and sequential basic batch."""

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

from aion.cli import main as cli_main  # noqa: E402
from aion.collect import (  # noqa: E402
    BatchResult,
    CollectResult,
    basic_skip_reason,
    collect_basic,
    collect_batch,
    collect_standard,
    profile_skip_reason,
    require_profile,
    select_basic_devices,
)
from aion.inventory import InventoryError  # noqa: E402


def _device(
    device_id: str,
    *,
    vendor: str = "Huawei",
    enabled: bool = True,
    ssh_key: str | None = "nmclaw_rsa",
    hostname: str = "host",
    ip: str = "10.0.0.1",
    device_type: str = "switch",
) -> dict:
    row: dict = {
        "id": device_id,
        "hostname": hostname,
        "management_ip": ip,
        "vendor": vendor,
        "device_type": device_type,
        "enabled": enabled,
        "username": "nmclaw",
        "ssh_port": 22,
    }
    if ssh_key is not None:
        row["ssh_key"] = ssh_key
    return row


class TestProfileGuard(unittest.TestCase):
    def test_basic_ok(self) -> None:
        self.assertEqual(require_profile("basic"), "basic")

    def test_standard_ok(self) -> None:
        self.assertEqual(require_profile("standard"), "standard")

    def test_deep_rejected(self) -> None:
        with self.assertRaises(InventoryError) as ctx:
            require_profile("deep")
        self.assertIn("Unsupported profile", str(ctx.exception))
        self.assertIn("basic", str(ctx.exception))
        self.assertIn("standard", str(ctx.exception))


class TestBasicSelection(unittest.TestCase):
    def test_eligible_huawei_h3c_dptech(self) -> None:
        for vendor in ("Huawei", "H3C", "DPtech"):
            self.assertIsNone(basic_skip_reason(_device("dev-x", vendor=vendor)))

    def test_skip_disabled_missing_key_path_key_unknown_vendor(self) -> None:
        self.assertEqual(
            basic_skip_reason(_device("d1", enabled=False)),
            "disabled",
        )
        self.assertEqual(
            basic_skip_reason(_device("d2", ssh_key=None)),
            "missing ssh_key",
        )
        self.assertEqual(
            basic_skip_reason(_device("d3", ssh_key="")),
            "missing ssh_key",
        )
        self.assertEqual(
            basic_skip_reason(_device("d4", ssh_key="keys/nmclaw_rsa")),
            "ssh_key must be a filename only",
        )
        self.assertIn(
            "vendor='Cisco'",
            basic_skip_reason(_device("d5", vendor="Cisco")) or "",
        )

    def test_standard_skip_unsupported_vendor(self) -> None:
        self.assertIsNone(profile_skip_reason(_device("dev-02", vendor="Huawei"), "standard"))
        self.assertIsNone(profile_skip_reason(_device("dev-01", vendor="H3C"), "standard"))
        self.assertIsNone(
            profile_skip_reason(_device("dev-05", vendor="DPtech", device_type="switch"), "standard")
        )
        self.assertIsNone(
            profile_skip_reason(
                _device("dev-03", vendor="DPtech", device_type="loadbalancer"),
                "standard",
            )
        )
        self.assertIn(
            "DPtech",
            profile_skip_reason(
                _device("dev-x", vendor="DPtech", device_type="firewall"),
                "standard",
            )
            or "",
        )
        self.assertIn(
            "vendor='Cisco'",
            profile_skip_reason(_device("d5", vendor="Cisco"), "standard") or "",
        )

    def test_select_preserves_inventory_array_order(self) -> None:
        devices = [
            _device("dev-01", vendor="H3C"),
            _device("dev-02", enabled=False),
            _device("dev-03", vendor="DPtech"),
            _device("dev-99", vendor="Other"),
            _device("dev-04", vendor="Huawei"),
        ]
        eligible, skipped = select_basic_devices(devices)
        self.assertEqual([d["id"] for d in eligible], ["dev-01", "dev-03", "dev-04"])
        self.assertEqual([s.device_id for s in skipped], ["dev-02", "dev-99"])
        self.assertEqual(skipped[0].status, "skipped")
        self.assertEqual(skipped[1].status, "skipped")


class TestCollectBatch(unittest.TestCase):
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

    def test_continues_after_failure_and_writes_summary(self) -> None:
        devices = [
            _device("dev-01", vendor="H3C"),
            _device("skip-me", enabled=False),
            _device("dev-02", vendor="Huawei"),
        ]
        inv = self._inventory(devices)
        work = Path(tempfile.mkdtemp())

        def fake_one(device_id: str, **_kwargs: object) -> CollectResult:
            if device_id == "dev-01":
                return CollectResult(
                    success=False,
                    device_id=device_id,
                    exit_hint=1,
                    message="ssh timeout",
                )
            return CollectResult(
                success=True, device_id=device_id, exit_hint=0, message="OK"
            )

        with patch("aion.collect.collect_one", side_effect=fake_one):
            batch = collect_batch(
                profile="basic",
                inventory_path=inv,
                settings={"ssh": {}},
                day=date(2026, 8, 13),
                project_root=work,
                fail_fast=False,
            )

        self.assertFalse(batch.success)
        self.assertEqual(batch.exit_hint, 1)
        self.assertEqual(
            [o.device_id for o in batch.outcomes],
            ["dev-01", "skip-me", "dev-02"],
        )
        self.assertEqual(batch.outcomes[0].status, "fail")
        self.assertEqual(batch.outcomes[0].message, "ssh timeout")
        self.assertEqual(batch.outcomes[1].status, "skipped")
        self.assertEqual(batch.outcomes[2].status, "ok")
        self.assertIsNotNone(batch.summary_path)
        summary_path = Path(batch.summary_path or "")
        self.assertEqual(summary_path.name, "summary_basic.json")
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        self.assertEqual(summary["order"], "inventory-array")
        self.assertEqual(summary["profile"], "basic")
        self.assertEqual(summary["attempted_count"], 2)
        self.assertEqual(summary["succeeded_count"], 1)
        self.assertEqual(summary["failed_count"], 1)
        self.assertEqual(summary["skipped_count"], 1)
        last = work / "data" / "2026-08-13" / "summary.json"
        self.assertTrue(last.is_file())
        self.assertEqual(json.loads(last.read_text(encoding="utf-8"))["profile"], "basic")

    def test_fail_fast_stops_remaining_eligible(self) -> None:
        devices = [
            _device("dev-01"),
            _device("dev-02"),
            _device("dev-03"),
        ]
        inv = self._inventory(devices)
        work = Path(tempfile.mkdtemp())
        seen: list[str] = []

        def fake_one(device_id: str, **_kwargs: object) -> CollectResult:
            seen.append(device_id)
            return CollectResult(
                success=False,
                device_id=device_id,
                exit_hint=1,
                message="boom",
            )

        with patch("aion.collect.collect_one", side_effect=fake_one):
            batch = collect_batch(
                profile="basic",
                inventory_path=inv,
                settings={"ssh": {}},
                day=date(2026, 8, 13),
                project_root=work,
                fail_fast=True,
            )

        self.assertEqual(seen, ["dev-01"])
        self.assertEqual(batch.outcomes[0].status, "fail")
        self.assertEqual(batch.outcomes[1].status, "not_attempted")
        self.assertEqual(batch.outcomes[2].status, "not_attempted")
        self.assertEqual(batch.exit_hint, 1)

    def test_all_success_exit_0(self) -> None:
        inv = self._inventory([_device("dev-01"), _device("dev-02")])
        work = Path(tempfile.mkdtemp())

        with patch(
            "aion.collect.collect_one",
            side_effect=lambda device_id, **_k: CollectResult(
                success=True, device_id=device_id, exit_hint=0, message="OK"
            ),
        ):
            batch = collect_batch(
                profile="basic",
                inventory_path=inv,
                settings={"ssh": {}},
                day=date(2026, 8, 13),
                project_root=work,
            )
        self.assertTrue(batch.success)
        self.assertEqual(batch.exit_hint, 0)
        self.assertEqual(batch.attempted_count, 2)

    def test_unsupported_profile_raises_before_loop(self) -> None:
        inv = self._inventory([_device("dev-01")])
        with self.assertRaises(InventoryError):
            collect_batch(
                profile="deep",
                inventory_path=inv,
                settings={"ssh": {}},
            )

    def test_standard_batch_includes_adx_and_lsw(self) -> None:
        devices = [
            _device("dev-01", vendor="H3C"),
            _device("dev-02", vendor="Huawei"),
            _device("dev-03", vendor="DPtech", device_type="loadbalancer"),
            _device("dev-05", vendor="DPtech", device_type="switch"),
        ]
        inv = self._inventory(devices)
        work = Path(tempfile.mkdtemp())
        seen: list[str] = []

        def fake_one(device_id: str, **_kwargs: object) -> CollectResult:
            seen.append(device_id)
            return CollectResult(
                success=True, device_id=device_id, exit_hint=0, message="OK"
            )

        with patch("aion.collect.collect_one", side_effect=fake_one):
            batch = collect_batch(
                profile="standard",
                inventory_path=inv,
                settings={"ssh": {}},
                day=date(2026, 8, 14),
                project_root=work,
            )

        self.assertEqual(seen, ["dev-01", "dev-02", "dev-03", "dev-05"])
        self.assertTrue(batch.success)
        self.assertEqual(batch.outcomes[0].status, "ok")
        self.assertEqual(batch.outcomes[1].status, "ok")
        self.assertEqual(batch.outcomes[2].status, "ok")
        self.assertEqual(batch.outcomes[3].status, "ok")
        self.assertTrue((work / "data" / "2026-08-14" / "summary_standard.json").is_file())

    def test_basic_then_standard_summaries_coexist(self) -> None:
        devices = [_device("dev-02", vendor="Huawei")]
        inv = self._inventory(devices)
        work = Path(tempfile.mkdtemp())

        with patch(
            "aion.collect.collect_one",
            side_effect=lambda device_id, **_k: CollectResult(
                success=True, device_id=device_id, exit_hint=0, message="OK"
            ),
        ):
            collect_batch(
                profile="basic",
                inventory_path=inv,
                settings={"ssh": {}},
                day=date(2026, 8, 14),
                project_root=work,
            )
            collect_batch(
                profile="standard",
                inventory_path=inv,
                settings={"ssh": {}},
                day=date(2026, 8, 14),
                project_root=work,
            )

        day_dir = work / "data" / "2026-08-14"
        basic_s = json.loads((day_dir / "summary_basic.json").read_text(encoding="utf-8"))
        std_s = json.loads((day_dir / "summary_standard.json").read_text(encoding="utf-8"))
        last_s = json.loads((day_dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(basic_s["profile"], "basic")
        self.assertEqual(std_s["profile"], "standard")
        self.assertEqual(last_s["profile"], "standard")


class TestCliArgs(unittest.TestCase):
    def test_unsupported_profile_exit_2(self) -> None:
        self.assertEqual(cli_main(["--profile", "deep", "--all"]), 2)

    def test_standard_single_uses_collect_one(self) -> None:
        fake = CollectResult(
            success=True,
            device_id="dev-02",
            exit_hint=0,
            message="OK",
            meta={"commands": [], "raw_dir": "raw/x", "data_dir": "data/x"},
        )
        with patch("aion.cli.collect_one", return_value=fake) as mocked:
            code = cli_main(["--profile", "standard", "--device-id", "dev-02"])
        self.assertEqual(code, 0)
        mocked.assert_called_once()
        self.assertEqual(mocked.call_args.kwargs["profile"], "standard")

    def test_neither_target_exit_2(self) -> None:
        self.assertEqual(cli_main(["--profile", "basic"]), 2)

    def test_both_targets_exit_2(self) -> None:
        self.assertEqual(
            cli_main(["--profile", "basic", "--all", "--device-id", "dev-02"]),
            2,
        )

    def test_missing_profile_argparse_exits_2(self) -> None:
        with self.assertRaises(SystemExit) as ctx:
            cli_main(["--all"])
        self.assertEqual(ctx.exception.code, 2)

    def test_single_device_uses_collect_one(self) -> None:
        fake = CollectResult(
            success=True,
            device_id="dev-02",
            exit_hint=0,
            message="OK",
            meta={"commands": [], "raw_dir": "raw/x", "data_dir": "data/x"},
        )
        with patch("aion.cli.collect_one", return_value=fake) as mocked:
            code = cli_main(["--profile", "basic", "--device-id", "dev-02"])
        self.assertEqual(code, 0)
        mocked.assert_called_once()
        self.assertEqual(mocked.call_args.args[0], "dev-02")
        self.assertEqual(mocked.call_args.kwargs["profile"], "basic")

    def test_all_uses_collect_batch(self) -> None:
        fake = BatchResult(
            profile="basic",
            success=True,
            exit_hint=0,
            collection_date="2026-08-13",
            started_at="2026-08-13 00:00:00",
            finished_at="2026-08-13 00:01:00",
            fail_fast=False,
            outcomes=[],
            summary_path=None,
        )
        with patch("aion.cli.collect_batch", return_value=fake) as mocked:
            code = cli_main(["--profile", "basic", "--all"])
        self.assertEqual(code, 0)
        mocked.assert_called_once()
        self.assertEqual(mocked.call_args.kwargs["profile"], "basic")
        self.assertFalse(mocked.call_args.kwargs["fail_fast"])


class TestProfileMergeWrites(unittest.TestCase):
    """R2: one collect path; basic and standard still write different JSON."""

    def test_wrappers_write_profile_specific_json(self) -> None:
        inv = tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        )
        json.dump([_device("dev-08", vendor="Huawei", hostname="box")], inv)
        inv.close()
        self.addCleanup(lambda: Path(inv.name).unlink(missing_ok=True))
        work = Path(tempfile.mkdtemp())
        key = work / "nmclaw_rsa"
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

        day = date(2026, 8, 21)
        kwargs = {
            "inventory_path": Path(inv.name),
            "settings": {"ssh": {}},
            "day": day,
            "project_root": work,
        }
        with (
            patch("aion.collect.SSHClient", _FakeClient),
            patch("aion.collect.resolve_device_ssh_key", return_value=key),
        ):
            basic = collect_basic("dev-08", **kwargs)
            standard = collect_standard("dev-08", **kwargs)

        self.assertTrue(basic.success)
        self.assertTrue(standard.success)
        self.assertEqual(basic.exit_hint, 0)
        self.assertEqual(standard.exit_hint, 0)
        data = work / "data" / "2026-08-21" / "dev-08"
        for name in (
            "identity.json",
            "resources.json",
            "interfaces.json",
            "config_backup.json",
            "meta_basic.json",
        ):
            self.assertTrue((data / name).is_file(), name)
        for name in (
            "stack.json",
            "environment.json",
            "alarms.json",
            "clock.json",
            "meta_standard.json",
        ):
            self.assertTrue((data / name).is_file(), name)
        self.assertEqual(
            json.loads((data / "meta_basic.json").read_text(encoding="utf-8"))["profile"],
            "basic",
        )
        self.assertEqual(
            json.loads((data / "meta_standard.json").read_text(encoding="utf-8"))[
                "profile"
            ],
            "standard",
        )


if __name__ == "__main__":
    unittest.main()
