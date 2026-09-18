"""P3T6 / B8: inventory and settings errors map to CLI exit 2 (no live SSH)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import patch

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.cli import main as cli_main  # noqa: E402
from aion.collect import CollectResult  # noqa: E402
from aion.config import ConfigError, load_settings  # noqa: E402
from aion.inventory import InventoryError, get_device, load_inventory  # noqa: E402


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _device(
    device_id: str,
    *,
    ssh_port: object = 22,
    extra: dict | None = None,
) -> dict:
    row = {
        "id": device_id,
        "hostname": "host",
        "management_ip": "10.0.0.1",
        "vendor": "Huawei",
        "device_type": "switch",
        "enabled": True,
        "username": "nmclaw",
        "ssh_port": ssh_port,
        "ssh_key": "nmclaw_rsa",
    }
    if extra:
        row.update(extra)
    return row


def _inventory_file(devices: object) -> Path:
    tmp = tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".json",
        delete=False,
        encoding="utf-8",
    )
    if isinstance(devices, str):
        tmp.write(devices)
    else:
        json.dump(devices, tmp, ensure_ascii=False)
    tmp.close()
    return Path(tmp.name)


def _run_cli(argv: list[str]) -> tuple[int, str]:
    err = StringIO()
    with patch("sys.stderr", err):
        code = cli_main(argv)
    return code, err.getvalue()


class TestLoadInventory(unittest.TestCase):
    def tearDown(self) -> None:
        for path in getattr(self, "_tmp", []):
            Path(path).unlink(missing_ok=True)

    def _track(self, path: Path) -> Path:
        self._tmp = getattr(self, "_tmp", [])
        self._tmp.append(path)
        return path

    def test_bad_json_raises_inventory_error(self) -> None:
        path = self._track(_inventory_file("{not json"))
        with self.assertRaises(InventoryError) as ctx:
            load_inventory(path)
        msg = str(ctx.exception)
        self.assertIn(str(path), msg)
        self.assertIn("JSON", msg)

    def test_non_list_raises(self) -> None:
        path = self._track(_inventory_file({"id": "dev-01"}))
        with self.assertRaises(InventoryError) as ctx:
            load_inventory(path)
        self.assertIn("JSON array", str(ctx.exception))

    def test_item_not_dict_raises(self) -> None:
        path = self._track(_inventory_file(["dev-01"]))
        with self.assertRaises(InventoryError) as ctx:
            load_inventory(path)
        self.assertIn("not an object", str(ctx.exception))

    def test_missing_id_raises(self) -> None:
        row = _device("dev-01")
        del row["id"]
        path = self._track(_inventory_file([row]))
        with self.assertRaises(InventoryError) as ctx:
            load_inventory(path)
        self.assertIn("missing id", str(ctx.exception))

    def test_duplicate_id_raises(self) -> None:
        path = self._track(_inventory_file([_device("dev-01"), _device("dev-01")]))
        with self.assertRaises(InventoryError) as ctx:
            load_inventory(path)
        self.assertIn("Duplicate", str(ctx.exception))
        self.assertIn("dev-01", str(ctx.exception))

    def test_illegal_id_path_traversal_raises(self) -> None:
        path = self._track(_inventory_file([_device("../etc")]))
        with self.assertRaises(InventoryError) as ctx:
            load_inventory(path)
        self.assertIn("invalid", str(ctx.exception).lower())

    def test_live_inventory_still_loads(self) -> None:
        devices = load_inventory(_ROOT / "docs" / "device-inventory.json")
        self.assertEqual(len(devices), 22)
        self.assertEqual(devices[0]["id"], "dev-01")


class TestGetDevice(unittest.TestCase):
    def test_unknown_id_raises(self) -> None:
        path = _inventory_file([_device("dev-01")])
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        with self.assertRaises(InventoryError) as ctx:
            get_device(path, "dev-99")
        self.assertIn("not found", str(ctx.exception))

    def test_bad_ssh_port_raises(self) -> None:
        path = _inventory_file([_device("dev-01", ssh_port="abc")])
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        with self.assertRaises(InventoryError) as ctx:
            get_device(path, "dev-01")
        self.assertIn("ssh_port", str(ctx.exception))


class TestLoadSettings(unittest.TestCase):
    def test_explicit_missing_file_raises_config_error(self) -> None:
        missing = Path(tempfile.mkdtemp()) / "no-such-settings.yaml"
        with self.assertRaises(ConfigError) as ctx:
            load_settings(missing)
        self.assertIn("not found", str(ctx.exception).lower())
        self.assertIn(str(missing), str(ctx.exception))

    def test_yaml_syntax_error_raises(self) -> None:
        tmp = Path(tempfile.mkdtemp()) / "bad.yaml"
        _write(tmp, "ssh: [\n  unterminated")
        with self.assertRaises(ConfigError) as ctx:
            load_settings(tmp)
        self.assertIn("YAML", str(ctx.exception))
        self.assertIn(str(tmp), str(ctx.exception))

    def test_ssh_type_illegal_raises(self) -> None:
        tmp = Path(tempfile.mkdtemp()) / "ssh.yaml"
        _write(tmp, "ssh:\n  connect_timeout: not-a-number\n")
        with self.assertRaises(ConfigError) as ctx:
            load_settings(tmp)
        self.assertIn("connect_timeout", str(ctx.exception))

    def test_retention_type_illegal_raises(self) -> None:
        tmp = Path(tempfile.mkdtemp()) / "ret.yaml"
        _write(tmp, "retention: nope\n")
        with self.assertRaises(ConfigError) as ctx:
            load_settings(tmp)
        self.assertIn("retention", str(ctx.exception))

    def test_valid_example_settings_load(self) -> None:
        loaded = load_settings(_ROOT / "config" / "settings.example.yaml")
        self.assertEqual(loaded["ssh"]["connect_timeout"], 20)
        self.assertIs(loaded["ssh"]["allow_legacy_algorithms"], True)
        self.assertEqual(loaded["retention"]["raw_days"], 30)
        self.assertIs(loaded["license"]["required"], False)


class TestCollectCliExitCodes(unittest.TestCase):
    def test_bad_json_inventory_exit_2(self) -> None:
        path = _inventory_file("{not json")
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        code, err = _run_cli(
            ["--profile", "basic", "--all", "--inventory", str(path)]
        )
        self.assertEqual(code, 2)
        self.assertIn("[error]", err)
        self.assertIn("JSON", err)

    def test_duplicate_id_exit_2(self) -> None:
        path = _inventory_file([_device("dev-01"), _device("dev-01")])
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        code, err = _run_cli(
            ["--profile", "basic", "--all", "--inventory", str(path)]
        )
        self.assertEqual(code, 2)
        self.assertIn("Duplicate", err)

    def test_illegal_id_exit_2(self) -> None:
        path = _inventory_file([_device("../etc")])
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        code, err = _run_cli(
            ["--profile", "basic", "--all", "--inventory", str(path)]
        )
        self.assertEqual(code, 2)
        self.assertIn("invalid", err.lower())

    def test_non_list_inventory_exit_2(self) -> None:
        path = _inventory_file({"id": "dev-01"})
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        code, err = _run_cli(
            ["--profile", "basic", "--all", "--inventory", str(path)]
        )
        self.assertEqual(code, 2)
        self.assertIn("JSON array", err)

    def test_yaml_syntax_config_exit_2(self) -> None:
        cfg = Path(tempfile.mkdtemp()) / "bad.yaml"
        _write(cfg, "ssh: [\n  unterminated")
        code, err = _run_cli(
            ["--profile", "basic", "--all", "--config", str(cfg)]
        )
        self.assertEqual(code, 2)
        self.assertIn("YAML", err)

    def test_missing_config_file_exit_2(self) -> None:
        missing = Path(tempfile.mkdtemp()) / "missing-settings.yaml"
        code, err = _run_cli(
            [
                "--profile",
                "basic",
                "--all",
                "--config",
                str(missing),
            ]
        )
        self.assertEqual(code, 2)
        self.assertIn("[error]", err)
        self.assertIn("not found", err.lower())

    def test_unknown_device_id_exit_2(self) -> None:
        path = _inventory_file([_device("dev-01")])
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        code, err = _run_cli(
            [
                "--profile",
                "basic",
                "--device-id",
                "no-such-dev",
                "--inventory",
                str(path),
            ]
        )
        self.assertEqual(code, 2)
        self.assertIn("not found", err.lower())

    def test_valid_inventory_mocked_collect_exit_0(self) -> None:
        path = _inventory_file([_device("dev-01")])
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        fake = CollectResult(
            success=True,
            device_id="dev-01",
            exit_hint=0,
            message="OK",
            meta={"commands": []},
        )
        with patch("aion.cli.collect_one", return_value=fake):
            code, _err = _run_cli(
                [
                    "--profile",
                    "basic",
                    "--device-id",
                    "dev-01",
                    "--inventory",
                    str(path),
                ]
            )
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
