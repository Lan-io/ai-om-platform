"""LAN-74 offline license hook. No SSH, no live --all, no Node."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.cleanup import main as cleanup_main  # noqa: E402
from aion.cli import main as collect_main  # noqa: E402
from aion.cockpit.serve import main as serve_main  # noqa: E402
from aion.config import ConfigError, load_settings  # noqa: E402
from aion.license import (  # noqa: E402
    evaluate_license,
    enforce_license,
    license_file_path,
)
from aion.registration.cli import main as registration_main  # noqa: E402
from aion.report.cli import main as report_main  # noqa: E402

_TODAY = date(2026, 9, 18)
_SCRIPTS = _ROOT / "scripts"
_WRAPPERS = (
    "run_basic_all.ps1",
    "run_standard_all.ps1",
    "run_report_daily.ps1",
    "run_registration_daily.ps1",
    "run_cleanup.ps1",
    "run_cockpit_api.ps1",
)


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _license_json(
    path: Path,
    *,
    issued_to: object = "example-site",
    expires: object = "2099-12-31",
    note: object | None = None,
    extra: dict | None = None,
) -> Path:
    payload: dict = {"issued_to": issued_to, "expires": expires}
    if note is not None:
        payload["note"] = note
    if extra:
        payload.update(extra)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _settings_required(path: Path, required: object = True) -> Path:
    return _write(path, f"license:\n  required: {str(required).lower()}\n")


def _run(fn, argv: list[str]) -> tuple[int, str]:
    err = StringIO()
    with patch("sys.stderr", err):
        code = fn(argv)
    return code, err.getvalue()


def _missing_license_patch(path: Path | None = None):
    target = path if path is not None else Path(tempfile.mkdtemp()) / "license.json"
    return patch("aion.license.license_file_path", return_value=target)


class TestEvaluateLicense(unittest.TestCase):
    def test_required_false_missing_file_allows(self) -> None:
        missing = Path(tempfile.mkdtemp()) / "license.json"
        check = evaluate_license(
            required=False, license_file=missing, today=_TODAY
        )
        self.assertTrue(check.allowed)
        self.assertEqual(check.reason, "")

    def test_required_true_missing_file_denies(self) -> None:
        missing = Path(tempfile.mkdtemp()) / "license.json"
        check = evaluate_license(
            required=True, license_file=missing, today=_TODAY
        )
        self.assertFalse(check.allowed)
        self.assertIn("not found", check.reason)
        self.assertIn("license.required=true", check.reason)

    def test_valid_file_allows_on_expiry_day(self) -> None:
        path = _license_json(
            Path(tempfile.mkdtemp()) / "license.json",
            expires="2026-09-18",
        )
        check = evaluate_license(required=True, license_file=path, today=_TODAY)
        self.assertTrue(check.allowed)

    def test_expired_file_denies_even_if_not_required(self) -> None:
        path = _license_json(
            Path(tempfile.mkdtemp()) / "license.json",
            expires="2026-09-17",
        )
        check = evaluate_license(required=False, license_file=path, today=_TODAY)
        self.assertFalse(check.allowed)
        self.assertIn("expired", check.reason)

    def test_missing_issued_to_denies(self) -> None:
        path = Path(tempfile.mkdtemp()) / "license.json"
        _write(path, json.dumps({"expires": "2099-12-31"}))
        check = evaluate_license(required=True, license_file=path, today=_TODAY)
        self.assertFalse(check.allowed)
        self.assertIn("issued_to", check.reason)

    def test_blank_issued_to_denies(self) -> None:
        path = _license_json(
            Path(tempfile.mkdtemp()) / "license.json", issued_to="   "
        )
        check = evaluate_license(required=False, license_file=path, today=_TODAY)
        self.assertFalse(check.allowed)
        self.assertIn("issued_to", check.reason)

    def test_bad_expires_denies(self) -> None:
        path = _license_json(
            Path(tempfile.mkdtemp()) / "license.json", expires="2026/09/18"
        )
        check = evaluate_license(required=True, license_file=path, today=_TODAY)
        self.assertFalse(check.allowed)
        self.assertIn("YYYY-MM-DD", check.reason)

    def test_non_json_denies(self) -> None:
        path = _write(Path(tempfile.mkdtemp()) / "license.json", "not-json")
        check = evaluate_license(required=False, license_file=path, today=_TODAY)
        self.assertFalse(check.allowed)
        self.assertIn("JSON", check.reason)

    def test_note_optional_and_ignored(self) -> None:
        path = _license_json(
            Path(tempfile.mkdtemp()) / "license.json",
            note="ops copy",
        )
        check = evaluate_license(required=True, license_file=path, today=_TODAY)
        self.assertTrue(check.allowed)

    def test_note_non_string_denies(self) -> None:
        path = _license_json(
            Path(tempfile.mkdtemp()) / "license.json", note=123
        )
        check = evaluate_license(required=True, license_file=path, today=_TODAY)
        self.assertFalse(check.allowed)
        self.assertIn("note", check.reason)


class TestEnforceLicense(unittest.TestCase):
    def test_default_settings_missing_file_passes(self) -> None:
        missing = Path(tempfile.mkdtemp()) / "license.json"
        enforce_license({}, license_file=missing, today=_TODAY)

    def test_required_true_missing_raises_config_error(self) -> None:
        missing = Path(tempfile.mkdtemp()) / "license.json"
        with self.assertRaises(ConfigError) as ctx:
            enforce_license(
                {"license": {"required": True}},
                license_file=missing,
                today=_TODAY,
            )
        self.assertIn("not found", str(ctx.exception))

    def test_required_non_bool_raises(self) -> None:
        with self.assertRaises(ConfigError) as ctx:
            enforce_license({"license": {"required": "yes"}}, license_file=Path("x"))
        self.assertIn("boolean", str(ctx.exception))


class TestLoadSettingsLicense(unittest.TestCase):
    def test_example_settings_default_not_required(self) -> None:
        loaded = load_settings(_ROOT / "config" / "settings.example.yaml")
        self.assertIs(loaded["license"]["required"], False)

    def test_missing_section_defaults_false(self) -> None:
        path = _write(Path(tempfile.mkdtemp()) / "settings.yaml", "ssh: {}\n")
        loaded = load_settings(path)
        self.assertIs(loaded["license"]["required"], False)

    def test_required_non_bool_raises(self) -> None:
        path = _write(
            Path(tempfile.mkdtemp()) / "settings.yaml",
            "license:\n  required: 1\n",
        )
        with self.assertRaises(ConfigError) as ctx:
            load_settings(path)
        self.assertIn("license.required", str(ctx.exception))

    def test_license_not_mapping_raises(self) -> None:
        path = _write(
            Path(tempfile.mkdtemp()) / "settings.yaml",
            "license: true\n",
        )
        with self.assertRaises(ConfigError) as ctx:
            load_settings(path)
        self.assertIn("license must be a mapping", str(ctx.exception))


class TestCollectCliLicense(unittest.TestCase):
    def test_default_reaches_existing_arg_check(self) -> None:
        missing = Path(tempfile.mkdtemp()) / "license.json"
        with _missing_license_patch(missing):
            code, err = _run(collect_main, ["--profile", "basic"])
        self.assertEqual(code, 2)
        self.assertIn("exactly one of --device-id or --all", err)
        self.assertNotIn("license", err.lower())

    def test_required_true_missing_file_exit_2_before_collect(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        cfg = _settings_required(tmp / "settings.yaml")
        missing = tmp / "license.json"
        with _missing_license_patch(missing):
            with patch("aion.cli.collect_one") as collect_one:
                code, err = _run(
                    collect_main,
                    [
                        "--profile",
                        "basic",
                        "--device-id",
                        "dev-02",
                        "--config",
                        str(cfg),
                    ],
                )
        self.assertEqual(code, 2)
        self.assertIn("not found", err)
        collect_one.assert_not_called()

    def test_valid_file_allows_collect_entry(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        cfg = _settings_required(tmp / "settings.yaml")
        path = _license_json(tmp / "license.json")
        fake = MagicMock()
        fake.success = True
        fake.exit_hint = 0
        fake.device_id = "dev-02"
        fake.message = "OK"
        fake.meta = {"commands": [], "raw_dir": "raw/x", "data_dir": "data/x"}
        with _missing_license_patch(path):
            with patch("aion.cli.collect_one", return_value=fake) as collect_one:
                code, err = _run(
                    collect_main,
                    [
                        "--profile",
                        "basic",
                        "--device-id",
                        "dev-02",
                        "--config",
                        str(cfg),
                    ],
                )
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        collect_one.assert_called_once()

    def test_required_false_bad_file_exit_2(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        cfg = _write(tmp / "settings.yaml", "license:\n  required: false\n")
        path = _write(tmp / "license.json", "{")
        with _missing_license_patch(path):
            with patch("aion.cli.collect_one") as collect_one:
                code, err = _run(
                    collect_main,
                    [
                        "--profile",
                        "basic",
                        "--device-id",
                        "dev-02",
                        "--config",
                        str(cfg),
                    ],
                )
        self.assertEqual(code, 2)
        self.assertIn("JSON", err)
        collect_one.assert_not_called()

    def test_expired_file_exit_2(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        cfg = _settings_required(tmp / "settings.yaml")
        path = _license_json(tmp / "license.json", expires="2020-01-01")
        with _missing_license_patch(path):
            with patch("aion.cli.collect_one") as collect_one:
                code, err = _run(
                    collect_main,
                    [
                        "--profile",
                        "basic",
                        "--device-id",
                        "dev-02",
                        "--config",
                        str(cfg),
                    ],
                )
        self.assertEqual(code, 2)
        self.assertIn("expired", err)
        collect_one.assert_not_called()


class TestReportCliLicense(unittest.TestCase):
    def test_default_reaches_missing_data_dir(self) -> None:
        root = Path(tempfile.mkdtemp())
        missing = root / "license.json"
        with _missing_license_patch(missing):
            code, err = _run(
                report_main, ["--date", "2099-01-01", "--root", str(root)]
            )
        self.assertEqual(code, 2)
        self.assertNotIn("license", err.lower())
        self.assertFalse((root / "reports" / "2099-01-01" / "analysis.json").exists())

    def test_required_true_missing_file_exit_2_no_output(self) -> None:
        root = Path(tempfile.mkdtemp())
        (root / "data" / "2026-01-02").mkdir(parents=True)
        missing = root / "license.json"
        with patch(
            "aion.report.cli.load_settings",
            return_value={"license": {"required": True}},
        ):
            with _missing_license_patch(missing):
                code, err = _run(
                    report_main, ["--date", "2026-01-02", "--root", str(root)]
                )
        self.assertEqual(code, 2)
        self.assertIn("not found", err)
        self.assertFalse((root / "reports" / "2026-01-02" / "analysis.json").exists())

    def test_valid_file_allows_report_entry(self) -> None:
        root = Path(tempfile.mkdtemp())
        (root / "data" / "2026-01-02").mkdir(parents=True)
        path = _license_json(root / "license.json")
        with patch(
            "aion.report.cli.load_settings",
            return_value={"license": {"required": True}},
        ):
            with _missing_license_patch(path):
                code, err = _run(
                    report_main, ["--date", "2026-01-02", "--root", str(root)]
                )
        self.assertEqual(code, 0, err)
        self.assertTrue((root / "reports" / "2026-01-02" / "analysis.json").is_file())


class TestRegistrationCliLicense(unittest.TestCase):
    def test_required_true_missing_file_exit_2(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        cfg = _settings_required(tmp / "settings.yaml")
        missing = tmp / "license.json"
        with _missing_license_patch(missing):
            code, err = _run(
                registration_main,
                [
                    "--date",
                    "2026-08-20",
                    "--root",
                    str(tmp),
                    "--config",
                    str(cfg),
                ],
            )
        self.assertEqual(code, 2)
        self.assertIn("not found", err)
        self.assertFalse(
            (tmp / "reports" / "2026-08-20" / "registration.xlsx").exists()
        )


class TestServeCliLicense(unittest.TestCase):
    def test_default_reaches_port_check(self) -> None:
        missing = Path(tempfile.mkdtemp()) / "license.json"
        with _missing_license_patch(missing):
            code, err = _run(serve_main, ["--port", "0"])
        self.assertEqual(code, 2)
        self.assertIn("out of range", err)
        self.assertNotIn("license", err.lower())

    def test_required_true_missing_file_does_not_listen(self) -> None:
        missing = Path(tempfile.mkdtemp()) / "license.json"
        with patch(
            "aion.cockpit.serve.load_settings",
            return_value={"license": {"required": True}},
        ):
            with _missing_license_patch(missing):
                with patch("aion.cockpit.serve.serve") as serve:
                    code, err = _run(serve_main, ["--port", "8766"])
        self.assertEqual(code, 2)
        self.assertIn("not found", err)
        serve.assert_not_called()

    def test_valid_file_reaches_serve(self) -> None:
        path = _license_json(Path(tempfile.mkdtemp()) / "license.json")
        httpd = MagicMock()
        httpd.server_address = ("127.0.0.1", 8766)

        def _stop() -> None:
            raise KeyboardInterrupt

        httpd.serve_forever.side_effect = _stop
        with patch(
            "aion.cockpit.serve.load_settings",
            return_value={"license": {"required": True}},
        ):
            with _missing_license_patch(path):
                with patch("aion.cockpit.serve.serve", return_value=httpd) as serve:
                    with patch("aion.cockpit.serve.resolve_data_root", return_value=_ROOT):
                        code, _err = _run(serve_main, ["--port", "8766"])
        self.assertEqual(code, 0)
        serve.assert_called_once()
        httpd.server_close.assert_called_once()


class TestCleanupSkipsLicense(unittest.TestCase):
    def test_cleanup_source_does_not_call_license(self) -> None:
        text = (_SRC / "aion" / "cleanup.py").read_text(encoding="utf-8")
        self.assertNotIn("enforce_license", text)
        self.assertNotIn("aion.license", text)

    def test_required_true_still_runs_cleanup(self) -> None:
        root = Path(tempfile.mkdtemp())
        (root / "raw").mkdir()
        (root / "raw" / ".gitkeep").write_text("", encoding="utf-8")
        cfg = _write(
            root / "settings.yaml",
            "license:\n  required: true\nretention:\n  raw_days: 30\n",
        )
        missing = root / "no-license.json"
        with _missing_license_patch(missing):
            code, err = _run(
                cleanup_main,
                [
                    "--root",
                    str(root),
                    "--config",
                    str(cfg),
                    "--date-ref",
                    "2026-08-19",
                    "--dry-run",
                ],
            )
        self.assertEqual(code, 0, err)
        self.assertNotIn("license", err.lower())


class TestLicenseDocsAndIgnore(unittest.TestCase):
    def test_example_and_gitignore(self) -> None:
        example = _ROOT / "config" / "license.example.json"
        self.assertTrue(example.is_file())
        payload = json.loads(example.read_text(encoding="utf-8"))
        self.assertTrue(str(payload["issued_to"]).strip())
        self.assertRegex(str(payload["expires"]), r"^\d{4}-\d{2}-\d{2}$")
        gitignore = (_ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("config/license.json", gitignore)
        self.assertNotIn("config/license.example.json", gitignore.split("config/license.json")[0])

    def test_wrappers_do_not_parse_license_file(self) -> None:
        for name in _WRAPPERS:
            text = (_SCRIPTS / name).read_text(encoding="utf-8")
            self.assertNotIn("license.json", text, name)
            self.assertNotIn("evaluate_license", text, name)

    def test_default_path_is_program_root_config(self) -> None:
        self.assertEqual(
            license_file_path(_ROOT),
            _ROOT / "config" / "license.json",
        )


if __name__ == "__main__":
    unittest.main()
