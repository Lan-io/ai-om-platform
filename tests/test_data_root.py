"""LAN-72: program root vs data root. No SSH, no --all live collect."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import date
from io import StringIO
from pathlib import Path
from unittest.mock import patch

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.cli import main as collect_main  # noqa: E402
from aion.cleanup import main as cleanup_main  # noqa: E402
from aion.cockpit.cli import main as rebuild_main  # noqa: E402
from aion.cockpit.index import rebuild_index  # noqa: E402
from aion.config import (  # noqa: E402
    DATA_ROOT_ENV,
    PROJECT_ROOT,
    ConfigError,
    load_settings,
    resolve_data_root,
)
from aion.paths import (  # noqa: E402
    backups_device_file,
    cockpit_index_file,
    data_day_dir,
    data_device_dir,
    raw_device_dir,
    reports_day_dir,
)
from aion.report import generate_daily_report  # noqa: E402
from aion.storage import write_json  # noqa: E402

_SCRIPTS = _ROOT / "scripts"
_WRAPPERS = (
    "run_basic_all.ps1",
    "run_standard_all.ps1",
    "run_report_daily.ps1",
    "run_registration_daily.ps1",
    "run_cleanup.ps1",
    "run_cockpit_api.ps1",
)
_DAY = date(2099, 12, 31)
_MARKER = "lan-72-data-root-marker"


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _isolated_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k != DATA_ROOT_ENV}


class TestResolveDataRoot(unittest.TestCase):
    def test_default_matches_program_root(self) -> None:
        settings = {"paths": {"inventory": "docs/device-inventory.json", "data_root": ""}}
        resolved = resolve_data_root(
            settings, environ={}, program_root=PROJECT_ROOT
        )
        self.assertEqual(resolved, PROJECT_ROOT.resolve())
        missing = resolve_data_root(
            {"paths": {"inventory": "docs/device-inventory.json"}},
            environ={},
            program_root=PROJECT_ROOT,
        )
        self.assertEqual(missing, PROJECT_ROOT.resolve())
        none_key = resolve_data_root(
            {"paths": {"data_root": None}},
            environ={},
            program_root=PROJECT_ROOT,
        )
        self.assertEqual(none_key, PROJECT_ROOT.resolve())

    def test_default_path_helpers_match_explicit_program_root(self) -> None:
        settings = {"paths": {"data_root": ""}}
        with patch("aion.paths.resolve_data_root", return_value=PROJECT_ROOT):
            self.assertEqual(
                raw_device_dir("dev-01", _DAY),
                raw_device_dir("dev-01", _DAY, PROJECT_ROOT),
            )
            self.assertEqual(data_day_dir(_DAY), data_day_dir(_DAY, PROJECT_ROOT))
            self.assertEqual(
                backups_device_file("dev-01", _DAY),
                backups_device_file("dev-01", _DAY, PROJECT_ROOT),
            )
            self.assertEqual(
                reports_day_dir(_DAY), reports_day_dir(_DAY, PROJECT_ROOT)
            )
            self.assertEqual(
                cockpit_index_file(), cockpit_index_file(PROJECT_ROOT)
            )
        self.assertEqual(
            resolve_data_root(settings, environ={}, program_root=PROJECT_ROOT),
            PROJECT_ROOT.resolve(),
        )

    def test_settings_override_absolute_and_relative(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_root = Path(tmp) / "runtime"
            data_root.mkdir()
            settings = {"paths": {"data_root": str(data_root)}}
            self.assertEqual(
                resolve_data_root(settings, environ={}, program_root=PROJECT_ROOT),
                data_root,
            )
            relative = resolve_data_root(
                {"paths": {"data_root": "runtime-rel"}},
                environ={},
                program_root=Path(tmp),
            )
            self.assertEqual(relative, Path(tmp).resolve() / "runtime-rel")

    def test_env_overrides_settings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            from_settings = Path(tmp) / "from-settings"
            from_env = Path(tmp) / "from-env"
            from_settings.mkdir()
            from_env.mkdir()
            settings = {"paths": {"data_root": str(from_settings)}}
            resolved = resolve_data_root(
                settings,
                environ={DATA_ROOT_ENV: str(from_env)},
                program_root=PROJECT_ROOT,
            )
            self.assertEqual(resolved, from_env)

    def test_empty_env_does_not_override_settings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            from_settings = Path(tmp) / "from-settings"
            from_settings.mkdir()
            settings = {"paths": {"data_root": str(from_settings)}}
            resolved = resolve_data_root(
                settings,
                environ={DATA_ROOT_ENV: "   "},
                program_root=PROJECT_ROOT,
            )
            self.assertEqual(resolved, from_settings)

    def test_illegal_data_root_type_raises(self) -> None:
        cfg = Path(tempfile.mkdtemp()) / "bad.yaml"
        _write(cfg, "paths:\n  data_root: 1\n")
        with self.assertRaises(ConfigError) as ctx:
            load_settings(cfg)
        self.assertIn("data_root", str(ctx.exception))

        with self.assertRaises(ConfigError):
            resolve_data_root({"paths": {"data_root": ["nope"]}}, environ={})

    def test_example_settings_load_with_empty_data_root(self) -> None:
        loaded = load_settings(_ROOT / "config" / "settings.example.yaml")
        self.assertEqual(loaded["paths"]["data_root"], "")
        self.assertEqual(
            resolve_data_root(loaded, environ={}, program_root=PROJECT_ROOT),
            PROJECT_ROOT.resolve(),
        )


class TestCollectReportIndexUseDataRoot(unittest.TestCase):
    def test_helpers_write_only_under_data_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            program = Path(tmp) / "program"
            data_root = Path(tmp) / "data-root"
            program.mkdir()
            data_root.mkdir()
            settings = {"paths": {"data_root": str(data_root)}}
            resolved = resolve_data_root(
                settings, environ={}, program_root=program
            )
            self.assertEqual(resolved, data_root)

            raw = raw_device_dir("dev-01", _DAY, resolved)
            data_dir = data_device_dir("dev-01", _DAY, resolved)
            backup = backups_device_file("dev-01", _DAY, resolved)
            reports = reports_day_dir(_DAY, resolved)
            index = cockpit_index_file(resolved)
            for path in (raw, data_dir, backup.parent, reports):
                path.mkdir(parents=True, exist_ok=True)
            (raw / "display_version.txt").write_text(_MARKER, encoding="utf-8")
            write_json(data_dir / "identity.json", {"id": "dev-01"})
            backup.write_text(_MARKER, encoding="utf-8")
            write_json(reports / "analysis.json", {"healthy_rate": 100})

            self.assertTrue((data_root / "raw" / _DAY.isoformat() / "dev-01").is_dir())
            self.assertFalse((program / "raw").exists())
            self.assertFalse((program / "data").exists())
            self.assertFalse((program / "reports").exists())
            self.assertFalse((program / "backups").exists())
            self.assertEqual(index, data_root / "data" / "cockpit.sqlite")

            generate_daily_report(_DAY, root=resolved, write_markdown=False)
            self.assertTrue(
                (data_root / "reports" / _DAY.isoformat() / "daily_inspection.html").is_file()
            )
            self.assertFalse((program / "reports").exists())

            result = rebuild_index(resolved, day=_DAY)
            self.assertEqual(result.index_path, data_root / "data" / "cockpit.sqlite")
            self.assertTrue(result.index_path.is_file())
            self.assertFalse((program / "data").exists())

    def test_env_collect_batch_summary_uses_data_root(self) -> None:
        from aion.collect import CollectResult, collect_batch  # noqa: WPS433

        devices = [
            {
                "id": "dev-01",
                "hostname": "SW",
                "management_ip": "10.0.0.1",
                "vendor": "Huawei",
                "device_type": "switch",
                "enabled": True,
                "username": "nmclaw",
                "ssh_port": 22,
                "ssh_key": "nmclaw_rsa",
            }
        ]
        inv = Path(tempfile.mkdtemp()) / "inventory.json"
        inv.write_text(json.dumps(devices), encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            data_root = Path(tmp) / "data-root"
            data_root.mkdir()
            settings = {"ssh": {}, "paths": {"data_root": str(data_root)}}

            def fake_one(device_id: str, **_kwargs: object) -> CollectResult:
                return CollectResult(
                    success=True, device_id=device_id, exit_hint=0, message="OK"
                )

            with patch("aion.collect.collect_one", side_effect=fake_one):
                batch = collect_batch(
                    profile="basic",
                    inventory_path=inv,
                    settings=settings,
                    day=_DAY,
                    project_root=None,
                    fail_fast=False,
                )
            self.assertTrue(batch.success)
            summary = Path(batch.summary_path or "")
            self.assertTrue(summary.is_file())
            self.assertEqual(
                summary,
                data_root / "data" / _DAY.isoformat() / "summary_basic.json",
            )
            self.assertFalse((PROJECT_ROOT / "data" / _DAY.isoformat()).exists())

    def test_rebuild_cli_without_root_follows_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_root = Path(tmp)
            _write(
                data_root / "data" / _DAY.isoformat() / "dev-01" / "identity.json",
                "{}\n",
            )
            with patch.dict(os.environ, {DATA_ROOT_ENV: str(data_root)}):
                code = rebuild_main(["--date", _DAY.isoformat()])
            self.assertEqual(code, 0)
            self.assertTrue((data_root / "data" / "cockpit.sqlite").is_file())
            self.assertFalse(
                (PROJECT_ROOT / "data" / "cockpit.sqlite-lan-72-should-not-exist").exists()
            )


class TestIllegalDataRootExit2(unittest.TestCase):
    def test_collect_cli_illegal_data_root_exit_2(self) -> None:
        cfg = Path(tempfile.mkdtemp()) / "bad.yaml"
        _write(cfg, "paths:\n  data_root: [oops]\n")
        err = StringIO()
        with patch("sys.stderr", err):
            code = collect_main(
                ["--profile", "basic", "--all", "--config", str(cfg)]
            )
        self.assertEqual(code, 2)
        self.assertIn("data_root", err.getvalue())


class TestCleanupScansDataRoot(unittest.TestCase):
    def test_without_root_flag_only_touches_data_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_root = Path(tmp) / "data-root"
            decoy = Path(tmp) / "program"
            for root in (data_root, decoy):
                old = root / "raw" / "2026-06-01" / "dev-01"
                old.mkdir(parents=True)
                (old / "show.txt").write_text("x\n", encoding="utf-8")
                keep = root / "raw" / "2026-08-19" / "dev-01"
                keep.mkdir(parents=True)
                (keep / "show.txt").write_text("x\n", encoding="utf-8")
            with patch("aion.cleanup.resolve_data_root", return_value=data_root):
                with patch("aion.cleanup.load_settings", return_value={}):
                    code = cleanup_main(["--date-ref", "2026-08-19"])
            self.assertEqual(code, 0)
            self.assertFalse((data_root / "raw" / "2026-06-01").exists())
            self.assertTrue((data_root / "raw" / "2026-08-19").is_dir())
            self.assertTrue((decoy / "raw" / "2026-06-01").is_dir())


class TestWrapperScriptsUseSharedResolver(unittest.TestCase):
    def test_wrappers_dot_source_helper_and_log_under_data_root(self) -> None:
        helper = (_SCRIPTS / "_data_root.ps1").read_text(encoding="utf-8")
        self.assertIn("Get-AionDataRoot", helper)
        self.assertIn("_print_data_root.py", helper)
        self.assertNotIn("ConvertFrom-Yaml", helper)
        printer = (_SCRIPTS / "_print_data_root.py").read_text(encoding="utf-8")
        self.assertIn("resolve_data_root", printer)
        for name in _WRAPPERS:
            text = (_SCRIPTS / name).read_text(encoding="utf-8")
            self.assertIn("_data_root.ps1", text, name)
            self.assertIn("Get-AionDataRoot", text, name)
            self.assertIn('Join-Path $DataRoot "logs"', text, name)
            self.assertNotIn('Join-Path $RepoRoot "logs"', text, name)
            self.assertIn("Set-Location", text, name)
            self.assertNotIn("ConvertFrom-Yaml", text, name)
            self.assertNotIn("Register-ScheduledTask", text, name)

    def test_print_helper_unconfigured_is_program_root(self) -> None:
        import subprocess

        env = _isolated_env()
        proc = subprocess.run(
            [sys.executable, str(_SCRIPTS / "_print_data_root.py")],
            cwd=_ROOT,
            env=env,
            check=False,
            capture_output=True,
            text=True,
            errors="replace",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        printed = proc.stdout.strip()
        self.assertEqual(Path(printed).resolve(), PROJECT_ROOT.resolve())

    def test_print_helper_follows_env(self) -> None:
        import subprocess

        with tempfile.TemporaryDirectory() as tmp:
            env = _isolated_env()
            env[DATA_ROOT_ENV] = tmp
            proc = subprocess.run(
                [sys.executable, str(_SCRIPTS / "_print_data_root.py")],
                cwd=_ROOT,
                env=env,
                check=False,
                capture_output=True,
                text=True,
                errors="replace",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(Path(proc.stdout.strip()).resolve(), Path(tmp).resolve())


if __name__ == "__main__":
    unittest.main()
