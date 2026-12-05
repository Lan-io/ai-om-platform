"""LAN-158 publish_demo: offline only. A scripted executor stands in for aiom and the cloud."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.demo import publish  # noqa: E402
from aion.demo.publish import (  # noqa: E402
    EXIT_LEAK,
    EXIT_OK,
    EXIT_REMOTE,
    EXIT_USAGE,
    Layout,
    Options,
    PublishError,
    Publisher,
    Result,
    SshExecutor,
    allowed_prune_path,
    parse_options,
    recheck_output,
    script_switch,
)

NOW = datetime(2026, 12, 4, 10, 0, 0)
STAMP = "20261204-100000"
LAST_DAY = "2026-12-03"
GATE_SHA = "a" * 64
PUBLIC = "https://198.51.100.7/"
CSP: tuple[str, str] = ("Content-Security-Policy", "default-src 'self'")
HttpAnswer = tuple[int, list[tuple[str, str]], bytes]

INVENTORY = [
    {
        "id": "dev-01",
        "hostname": "HQ-9F-Core-S12700E-stack",
        "management_ip": "172.16.102.8",
        "vendor": "Huawei",
        "model": "S12700E-8",
        "role": "core",
        "site": "HQBLDG",
        "username": "nmclaw",
        "ssh_key": "nmclaw_rsa",
        "notes": "rack B3 next to Finance",
        "tags": ["core"],
    },
    {"id": "dev-02", "hostname": "BR-2F-Access-S5120-1", "management_ip": "172.16.255.6", "site": "BR", "notes": ""},
]


def _tgz(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, text in files.items():
            data = text.encode("utf-8")
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _clean_dataset() -> dict[str, str]:
    return {
        "./DEMO_MANIFEST.json": json.dumps({"dataset": "demo", "sanitized": True, "last_day": LAST_DAY}),
        "./docs/device-inventory.json": json.dumps(
            [{"id": "dev-01", "hostname": "SITE-A-CORE-S12700E-8-01", "management_ip": "198.18.10.1", "vendor": "Huawei"}]
        ),
        "./reports/2026-12-03/daily_inspection.html": "<p>SITE-A-CORE-S12700E-8-01 198.18.10.1 172.16.102.80</p>",
    }


def _days_json(mode: str = "demo", last_day: str = LAST_DAY) -> str:
    body = json.dumps({"days": [], "dataset": {"mode": mode, "last_day": last_day}}).encode("utf-8")
    return base64.b64encode(body).decode("ascii")


GATE_PAGE = base64.b64encode("<title>夜巡</title><p>演示环境 · 脱敏数据 · 请输入门禁码</p>".encode("utf-8")).decode("ascii")


def _label(host: str, command: str, stdin: str | None) -> str:
    if host == "aiom":
        script = base64.b64decode(command.rsplit(" ", 1)[1]).decode("utf-16-le")
        return "aiom-build" if "build_demo_dataset.py" in script else "aiom-cleanup"
    text = stdin or ""
    markers = (
        ("rollback_rc=", "rollback"),
        ('echo "upload_dir=$UP"', "preflight"),
        ("VICTIMS=(", "prune-delete"),
        ("keep_unknown=", "prune-list"),
        ("cockpit_up=", "selfcheck"),
        ("data_link=", "switch"),
        ("sha256sum -c", "stage"),
        ('cleaned=$UP', "cleanup"),
    )
    for marker, name in markers:
        if marker in text:
            return name
    return "unknown"


class FakeExecutor:
    def __init__(self, dataset: dict[str, str] | None = None) -> None:
        self.calls: list[tuple[str, str]] = []
        self.scripts: dict[str, str] = {}
        self.tgz = _tgz(dataset or _clean_dataset())
        self.responses: dict[str, Result] = {
            "aiom-build": Result(
                0,
                "head=abc1234\nout=C:\\T\\aion-demo-x\n[ok] demo root built\nbuild_rc=0\n"
                f"tgz=C:\\T\\aion-demo-x.tgz\ntgz_sha={hashlib.sha256(self.tgz).hexdigest()}\n",
            ),
            "aiom-cleanup": Result(0, "cleaned=x\n"),
            "preflight": Result(
                0,
                f"app_kind=dir\ndata_target=/srv/aion-demo/20261101\nsite=1\nvenv=1\ngate_sha={GATE_SHA}\n"
                f"upload_dir=/tmp/aion-publish-{STAMP}\n",
            ),
            "stage": Result(0, "batch=x\nrelease=x\nvenv=unchanged\n"),
            "switch": Result(0, "data_link=x\n"),
            "selfcheck": Result(
                0,
                "cockpit_up=1\ngate_up=1\n"
                f"days_b64={_days_json()}\ngate_page_b64={GATE_PAGE}\n"
                f"index_served={'b' * 64}\nindex_package={'b' * 64}\ngate_sha={GATE_SHA}\n"
                f"app_now=/opt/aion/releases/{STAMP}\ndata_now=/srv/aion-demo/{STAMP}\n",
            ),
            "prune-list": Result(
                0,
                f"delete=/opt/aion/app.pre-release-{STAMP}\ndelete=/srv/aion-demo/20261101\n"
                f"delete=/var/backups/aion-publish/{STAMP}\n",
            ),
            "prune-delete": Result(0, "deleted=x\n"),
            "rollback": Result(0, "rollback_rc=0\n"),
            "cleanup": Result(0, "cleaned=x\n"),
        }

    def run(self, host: str, command: str, *, stdin: str | None = None, timeout: float = 600) -> Result:
        label = _label(host, command, stdin)
        self.calls.append(("run", label))
        self.scripts[label] = stdin or command
        if host == "cloud":
            assert command == Layout().shell, command
        return self.responses.get(label, Result(99, "", f"unexpected {label}"))

    def put(self, host: str, local: Path, remote: str) -> Result:
        self.calls.append(("put", Path(remote).name))
        return Result(0)

    def get(self, host: str, remote: str, local: Path) -> Result:
        self.calls.append(("get", host))
        local.write_bytes(self.tgz)
        return Result(0)

    def close(self) -> None:
        return None

    def labels(self) -> list[str]:
        return [f"{kind}:{label}" for kind, label in self.calls]


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / "repo"
        (self.repo / "docs").mkdir(parents=True)
        (self.repo / "docs" / "device-inventory.json").write_text(json.dumps(INVENTORY), encoding="utf-8")
        self.http_calls: list[str] = []
        self.http_answers: dict[str, tuple[int, list[tuple[str, str]], bytes]] = {
            "/api/days": (401, [CSP], b""),
            "/_gate/": (200, [CSP], b""),
        }
        self.lines: list[str] = []

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def git(self, args: list[str]) -> tuple[int, str]:
        if args[0] == "archive":
            Path(args[args.index("-o") + 1]).write_bytes(_tgz({"src/x.py": ""}))
            return 0, ""
        if args[0] == "rev-parse":
            return 0, "abc1234\n"
        return 0, ""

    def http(self, url: str) -> tuple[int, list[tuple[str, str]], bytes]:
        self.http_calls.append(url)
        path = "/" + url.split("/", 3)[3]
        return self.http_answers[path]

    def publisher(self, ex: Any, now: datetime = NOW, **kw: Any) -> Publisher:
        opts = Options(repo=self.repo, public_url=PUBLIC, **kw)
        return Publisher(opts, ex, now=now, git=self.git, http=self.http, out=self.lines.append)


class TestParseOptions(unittest.TestCase):
    def test_defaults(self) -> None:
        opts = parse_options([], Path("."))
        self.assertEqual((opts.aiom_host, opts.cloud_host, opts.days), ("aiom", "cloud", 30))
        self.assertFalse(opts.with_app or opts.migrate_app_dir or opts.dry_run or opts.force_window)

    def test_bad_arguments_exit_2(self) -> None:
        for argv in (["--migrate-app-dir"], ["--days", "0"], ["--bogus"], ["--cloud-host", "a b"], ["--days", "x"]):
            with self.subTest(argv=argv), patch("sys.stderr", io.StringIO()):
                with self.assertRaises(PublishError) as ctx:
                    parse_options(argv, Path("."))
                self.assertEqual(ctx.exception.code, EXIT_USAGE)

    def test_main_returns_2_on_bad_arguments(self) -> None:
        with patch("sys.stderr", io.StringIO()):
            self.assertEqual(publish.main(["--migrate-app-dir"]), EXIT_USAGE)


class TestRecheck(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.inv = self.base / "inventory.json"
        self.inv.write_text(json.dumps(INVENTORY), encoding="utf-8")
        self.out = self.base / "out"
        self.out.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_clean_output_passes(self) -> None:
        (self.out / "a.json").write_text(
            # model / vendor / role / tags are kept by design; a longer IP is not the real one
            '{"vendor": "Huawei", "model": "S12700E-8", "role": "core", "ip": "172.16.102.80", "site": "SITE-A"}',
            encoding="utf-8",
        )
        self.assertEqual(recheck_output(self.out, self.inv), [])

    def test_rejects_real_values_without_printing_them(self) -> None:
        cases = {
            "host.txt": "seen hq-9f-core-s12700e-stack here",
            "ip.txt": "peer 172.16.255.6.",
            "site.txt": "HQBLDG",
            "user.txt": "login NMCLAW ok",
            "key.txt": "nmclaw_rsa",
            "notes.txt": "rack B3 next to Finance",
            "short_site.txt": "x BR y",
        }
        for name, text in cases.items():
            (self.out / name).write_text(text, encoding="utf-8")
        hits = recheck_output(self.out, self.inv)
        self.assertEqual({h.split(":")[0] for h in hits}, set(cases))
        joined = "\n".join(hits)
        for secret in ("HQ-9F", "172.16", "HQBLDG", "nmclaw", "Finance"):
            self.assertNotIn(secret, joined)

    def test_short_site_is_case_sensitive_and_bounded(self) -> None:
        (self.out / "a.txt").write_text("BRANCH br Br", encoding="utf-8")
        self.assertEqual(recheck_output(self.out, self.inv), [])


class TestDryRunAndWindow(_Base):
    def test_dry_run_makes_no_remote_call(self) -> None:
        ex = FakeExecutor()
        rc = self.publisher(ex, with_app=True, migrate_app_dir=True, dry_run=True).run()
        self.assertEqual(rc, EXIT_OK)
        self.assertEqual(ex.calls, [])
        self.assertEqual(self.http_calls, [])
        self.assertTrue(any("[dry-run] no remote call made" in line for line in self.lines))
        self.assertTrue(any(f"pre-release-{STAMP}" in line for line in self.lines))

    def test_main_dry_run_never_opens_ssh(self) -> None:
        with patch.object(publish, "ssh_executor", side_effect=AssertionError("ssh opened")), patch(
            "sys.stdout", io.StringIO()
        ):
            rc = publish.main(["--dry-run", "--public-url", PUBLIC], repo=self.repo)
        self.assertEqual(rc, EXIT_OK)

    def test_batch_window_refused(self) -> None:
        for hhmm in ((2, 30), (3, 15), (4, 29)):
            ex = FakeExecutor()
            rc = self.publisher(ex, now=NOW.replace(hour=hhmm[0], minute=hhmm[1])).run()
            self.assertEqual(rc, EXIT_USAGE, hhmm)
            self.assertEqual(ex.calls, [])

    def test_window_edges_and_force(self) -> None:
        ex = FakeExecutor()
        self.assertEqual(self.publisher(ex, now=NOW.replace(hour=4, minute=30), dry_run=True).run(), EXIT_OK)
        self.assertEqual(self.publisher(ex, now=NOW.replace(hour=3), dry_run=True, force_window=True).run(), EXIT_OK)
        self.assertEqual(ex.calls, [])

    def test_with_app_needs_clean_tree_on_origin_main(self) -> None:
        def dirty(args: list[str]) -> tuple[int, str]:
            return (0, " M x\n") if args[0] == "status" else (0, "")

        def off_main(args: list[str]) -> tuple[int, str]:
            return (1, "") if args[0] == "merge-base" else (0, "")

        for git in (dirty, off_main):
            ex = FakeExecutor()
            pub = Publisher(Options(repo=self.repo, public_url=PUBLIC, with_app=True), ex, now=NOW, git=git, out=self.lines.append)
            self.assertEqual(pub.run(), EXIT_USAGE)
            self.assertEqual(ex.calls, [])


class TestPublishFlow(_Base):
    def test_full_publish_order_with_migration(self) -> None:
        ex = FakeExecutor()
        rc = self.publisher(ex, with_app=True, migrate_app_dir=True).run()
        self.assertEqual(rc, EXIT_OK, "\n".join(self.lines))
        self.assertEqual(
            ex.labels(),
            [
                "run:aiom-build",
                "get:aiom",
                "run:aiom-cleanup",
                "run:preflight",
                "put:data.tgz",
                "put:app.tgz",
                "run:stage",
                "run:switch",
                "run:selfcheck",
                "run:prune-list",
                "run:prune-delete",
                "run:cleanup",
            ],
        )
        self.assertEqual([u.split("/", 3)[3] for u in self.http_calls], ["api/days", "_gate/"])
        switch = ex.scripts["switch"]
        self.assertIn("MIGRATE=1", switch)
        self.assertIn(f"STAMP={STAMP}", switch)
        self.assertIn("--rerender-reports", base64.b64decode(ex.scripts["aiom-build"].rsplit(" ", 1)[1]).decode("utf-16-le"))
        # The real inventory never leaves the dev machine.
        self.assertNotIn("device-inventory", "".join(n for k, n in ex.calls if k == "put"))

    def test_data_only_publish_restarts_cockpit_only(self) -> None:
        ex = FakeExecutor()
        ex.responses["preflight"] = Result(0, ex.responses["preflight"].out.replace("app_kind=dir", "app_kind=link"))
        ex.responses["prune-list"] = Result(0, "delete=/srv/aion-demo/20261101\n")
        rc = self.publisher(ex).run()
        self.assertEqual(rc, EXIT_OK, "\n".join(self.lines))
        self.assertNotIn("put:app.tgz", ex.labels())
        self.assertIn("WITH_APP=0", ex.scripts["switch"])
        self.assertIn("systemctl restart aion-cockpit.service\n", ex.scripts["switch"])

    def test_plain_app_dir_without_migrate_is_refused(self) -> None:
        ex = FakeExecutor()
        rc = self.publisher(ex, with_app=True).run()
        self.assertEqual(rc, EXIT_USAGE)
        self.assertNotIn("run:stage", ex.labels())
        self.assertNotIn("run:switch", ex.labels())
        self.assertEqual(ex.labels()[-1], "run:cleanup")

    def test_aiom_leak_stops_before_the_cloud(self) -> None:
        ex = FakeExecutor()
        ex.responses["aiom-build"] = Result(3, "build_rc=3\n", "[error] 2 identifier(s) survived")
        rc = self.publisher(ex, with_app=True, migrate_app_dir=True).run()
        self.assertEqual(rc, EXIT_LEAK)
        self.assertEqual(ex.labels(), ["run:aiom-build", "run:aiom-cleanup"])

    def test_aiom_leak_values_are_not_relayed(self) -> None:
        ex = FakeExecutor()
        ex.responses["aiom-build"] = Result(
            3,
            "build_rc=3\n",
            "[error] 3 identifier(s) survived sanitizing; output removed:\n"
            "  reports/2026-12-03/analysis.json: hostname:HQ-9F-Core-S12700E-stack\n"
            "  data/2026-12-03/x.json: ip-outside-demo-range:172.16.255.6\n"
            "  data/2026-12-03/y.json: windows-path\n",
        )
        self.assertEqual(self.publisher(ex).run(), EXIT_LEAK)
        text = "\n".join(self.lines)
        self.assertNotIn("HQ-9F-Core", text)
        self.assertNotIn("172.16.255.6", text)
        self.assertIn("reports/2026-12-03/analysis.json: hostname:<redacted>", text)
        self.assertIn("data/2026-12-03/y.json: windows-path", text)

    def test_default_clock_is_site_time(self) -> None:
        pub = Publisher(Options(repo=self.repo, public_url=PUBLIC), FakeExecutor(), git=self.git)
        offset = pub.now.utcoffset()
        self.assertIsNotNone(offset)
        assert offset is not None
        self.assertEqual(offset.total_seconds(), 8 * 3600)

    def test_local_recheck_leak_stops_before_the_cloud(self) -> None:
        dataset = _clean_dataset()
        dataset["./reports/2026-12-03/daily_inspection.html"] = "<p>HQ-9F-Core-S12700E-stack</p>"
        ex = FakeExecutor(dataset)
        rc = self.publisher(ex).run()
        self.assertEqual(rc, EXIT_LEAK)
        self.assertEqual(ex.labels(), ["run:aiom-build", "get:aiom", "run:aiom-cleanup"])

    def test_unsanitized_tarball_is_refused(self) -> None:
        dataset = _clean_dataset()
        del dataset["./DEMO_MANIFEST.json"]
        ex = FakeExecutor(dataset)
        self.assertEqual(self.publisher(ex).run(), EXIT_LEAK)
        self.assertNotIn("run:preflight", ex.labels())

    def test_nginx_test_failure_rolls_back(self) -> None:
        ex = FakeExecutor()
        ex.responses["switch"] = Result(5, "nginx=restored\n", "nginx: [emerg] bad")
        rc = self.publisher(ex, with_app=True, migrate_app_dir=True).run()
        self.assertEqual(rc, EXIT_REMOTE)
        labels = ex.labels()
        self.assertEqual(labels[labels.index("run:switch") + 1], "run:rollback")
        self.assertNotIn("run:prune-list", labels)
        self.assertNotIn("run:prune-delete", labels)
        self.assertEqual(labels[-1], "run:cleanup")

    def test_selfcheck_failure_rolls_back_and_deletes_nothing(self) -> None:
        broken = {
            "last_day": ("days_b64=" + _days_json(), "days_b64=" + _days_json(last_day="2026-11-01")),
            "mode": ("days_b64=" + _days_json(), "days_b64=" + _days_json(mode="local")),
            "gate hash": (f"gate_sha={GATE_SHA}", f"gate_sha={'c' * 64}"),
            "index": (f"index_served={'b' * 64}", f"index_served={'d' * 64}"),
            "cockpit down": ("cockpit_up=1", "cockpit_up=0"),
        }
        for name, (old, new) in broken.items():
            with self.subTest(name):
                ex = FakeExecutor()
                ex.responses["selfcheck"] = Result(0, ex.responses["selfcheck"].out.replace(old, new))
                rc = self.publisher(ex, with_app=True, migrate_app_dir=True).run()
                self.assertEqual(rc, EXIT_REMOTE)
                self.assertIn("run:rollback", ex.labels())
                self.assertNotIn("run:prune-delete", ex.labels())
                rollback = ex.scripts["rollback"]
                self.assertIn("PREV_DATA=/srv/aion-demo/20261101", rollback)
                self.assertIn("WITH_APP=1", rollback)

    def test_public_checks_401_and_single_csp(self) -> None:
        cases: list[tuple[str, HttpAnswer]] = [
            ("/api/days", (200, [CSP], b"{}")),
            ("/api/days", (401, [CSP, CSP], b"")),
            ("/_gate/", (200, [], b"")),
        ]
        for path, answer in cases:
            with self.subTest(path=path, answer=answer[0]):
                self.http_answers = {"/api/days": (401, [CSP], b""), "/_gate/": (200, [CSP], b"")}
                self.http_answers[path] = answer
                ex = FakeExecutor()
                self.assertEqual(self.publisher(ex).run(), EXIT_REMOTE)
                self.assertIn("run:rollback", ex.labels())

    def test_prune_refuses_unexpected_paths(self) -> None:
        ex = FakeExecutor()
        ex.responses["prune-list"] = Result(0, "delete=/srv/aion-demo-v3\ndelete=/srv/aion-demo/20261101\n")
        rc = self.publisher(ex).run()
        self.assertEqual(rc, EXIT_REMOTE)
        self.assertNotIn("run:prune-delete", ex.labels())
        self.assertNotIn("run:rollback", ex.labels())  # the new version is live and healthy

    def test_prune_deletes_exactly_the_listed_paths(self) -> None:
        ex = FakeExecutor()
        self.assertEqual(self.publisher(ex, with_app=True, migrate_app_dir=True).run(), EXIT_OK)
        delete = ex.scripts["prune-delete"]
        self.assertIn(
            f"VICTIMS=(/opt/aion/app.pre-release-{STAMP} /srv/aion-demo/20261101 /var/backups/aion-publish/{STAMP})",
            delete,
        )
        self.assertTrue(any("delete=/srv/aion-demo/20261101" in line for line in self.lines))

    def test_existing_target_is_refused(self) -> None:
        ex = FakeExecutor()
        ex.responses["preflight"] = Result(0, ex.responses["preflight"].out + f"exists=/srv/aion-demo/{STAMP}\n")
        self.assertEqual(self.publisher(ex).run(), EXIT_REMOTE)
        self.assertNotIn("run:stage", ex.labels())


    def test_preflight_mkdir_failure_never_cleans_the_existing_path(self) -> None:
        """LAN-172: a pre-existing /tmp path makes mkdir fail; it is not ours to delete."""
        ex = FakeExecutor()
        out = ex.responses["preflight"].out.replace(f"upload_dir=/tmp/aion-publish-{STAMP}\n", "")
        ex.responses["preflight"] = Result(1, out, "mkdir: cannot create directory: File exists")
        self.assertEqual(self.publisher(ex).run(), EXIT_REMOTE)
        self.assertNotIn("run:cleanup", ex.labels())

    def test_preflight_failure_after_mkdir_still_cleans_up(self) -> None:
        ex = FakeExecutor()
        ex.responses["preflight"] = Result(1, ex.responses["preflight"].out, "chown failed")
        self.assertEqual(self.publisher(ex).run(), EXIT_REMOTE)
        self.assertEqual(ex.labels()[-1], "run:cleanup")

    def test_unexpected_error_after_switch_rolls_back(self) -> None:
        """LAN-172: only PublishError rolled back; any other error left the links switched."""
        def boom(url: str) -> HttpAnswer:
            raise RuntimeError("unexpected")

        ex = FakeExecutor()
        opts = Options(repo=self.repo, public_url=PUBLIC)
        pub = Publisher(opts, ex, now=NOW, git=self.git, http=boom, out=self.lines.append)
        self.assertEqual(pub.run(), EXIT_REMOTE)
        labels = ex.labels()
        self.assertIn("run:rollback", labels)
        self.assertEqual(labels[-1], "run:cleanup")

    def test_bad_base64_in_selfcheck_rolls_back(self) -> None:
        ex = FakeExecutor()
        ex.responses["selfcheck"] = Result(0, ex.responses["selfcheck"].out.replace(f"gate_page_b64={GATE_PAGE}", "gate_page_b64=%%%"))
        self.assertEqual(self.publisher(ex).run(), EXIT_REMOTE)
        self.assertIn("run:rollback", ex.labels())

    def test_ctrl_c_after_switch_rolls_back_and_reraises(self) -> None:
        def interrupt(url: str) -> HttpAnswer:
            raise KeyboardInterrupt

        ex = FakeExecutor()
        opts = Options(repo=self.repo, public_url=PUBLIC)
        pub = Publisher(opts, ex, now=NOW, git=self.git, http=interrupt, out=self.lines.append)
        with self.assertRaises(KeyboardInterrupt):
            pub.run()
        labels = ex.labels()
        self.assertIn("run:rollback", labels)
        self.assertEqual(labels[-1], "run:cleanup")

class TestScripts(unittest.TestCase):
    def test_switch_order_and_atomic_links(self) -> None:
        s = script_switch(Layout(), STAMP, with_app=True, migrate=True)
        order = [
            'mv -T "$APP" "$FALLBACK"',
            'ln -sfn "$REL" "$APP.new-$STAMP"',
            'mv -T "$APP.new-$STAMP" "$APP"',
            'cp -p "$UNITDIR/$u" "$BK/$u"',
            "systemctl daemon-reload",
            'cp -p "$SITE" "$BK/site"',
            "if nginx -t; then",
            "systemctl reload nginx",
            'cp -p "$BK/site" "$SITE"',
            'ln -sfn "$BATCH" "$DATA/current.new-$STAMP"',
            'mv -T "$DATA/current.new-$STAMP" "$DATA/current"',
            "systemctl restart aion-cockpit.service aion-gate.service",
        ]
        positions = [s.index(x) for x in order]
        self.assertEqual(positions, sorted(positions))

    def test_upload_dir_is_never_taken_over(self) -> None:
        pre = publish.script_preflight(Layout(), STAMP)
        self.assertIn('mkdir -m 0700 "$UP"', pre)
        self.assertNotIn('install -d -m 0700 -o', pre)

    def test_aiom_cleanup_fails_when_a_path_is_left(self) -> None:
        script = publish.aiom_cleanup_script(STAMP)
        self.assertTrue(script.startswith("$ErrorActionPreference = 'Stop'"))
        self.assertIn('"left=$p"; exit 1', script)

    def test_scripts_never_touch_the_gate_secrets(self) -> None:
        lay = Layout()
        scripts = [
            publish.script_preflight(lay, STAMP),
            publish.script_stage(lay, STAMP, "a" * 64, "b" * 64),
            script_switch(lay, STAMP, with_app=True, migrate=True),
            publish.script_selfcheck(lay, STAMP),
            publish.script_rollback(lay, STAMP, with_app=True, prev_app="", prev_data="/srv/aion-demo/x"),
            publish.script_prune_list(lay, STAMP),
            publish.script_prune_delete(lay, STAMP, ["/srv/aion-demo/20261101"]),
        ]
        for s in scripts:
            for forbidden in ("set-code", "revoke", "/var/lib/aion-gate", "cat \"$GATE\"", "aqunta", "8090", "app-v3"):
                self.assertNotIn(forbidden, s)
            # gate.json is only ever hashed
            for line in s.splitlines():
                if re.search(r"\$GATE(?![A-Z])", line) and not line.startswith("GATE="):
                    self.assertIn('sha256sum "$GATE"', line)

    def test_allowed_prune_paths(self) -> None:
        lay = Layout()
        good = [
            f"/opt/aion/releases/{STAMP}",
            f"/opt/aion/app.pre-release-{STAMP}",
            "/srv/aion-demo/20261101",
            f"/srv/aion-demo/{STAMP}",
            f"/var/backups/aion-publish/{STAMP}",
        ]
        bad = [
            "/opt/aion/app",
            "/opt/aion/app-v3",
            "/srv/aion-demo/current",
            "/srv/aion-demo-v3/20261101",
            "/srv/aion-demo/../etc",
            "/opt/aion/releases/latest",
            "/etc/nginx/sites-available/aqunta-demo",
            "/",
        ]
        for p in good:
            self.assertTrue(allowed_prune_path(p, lay), p)
        for p in bad:
            self.assertFalse(allowed_prune_path(p, lay), p)


class TestSshExecutor(unittest.TestCase):
    def test_every_call_uses_the_control_connection(self) -> None:
        seen: list[list[str]] = []

        def runner(argv: list[str], **_: Any) -> subprocess.CompletedProcess[bytes]:
            seen.append(argv)
            return subprocess.CompletedProcess(argv, 0, b"ok", b"")

        ex = SshExecutor(Path("/tmp/aion-cm-test"), runner=runner)
        ex.run("cloud", "sudo -n bash -s", stdin="echo hi")
        ex.put("cloud", Path("/x/data.tgz"), "/tmp/up/data.tgz")
        ex.get("aiom", "C:/T/x.tgz", Path("/x/x.tgz"))
        ex.run("aiom", "pwsh -NoProfile")
        ex.close()
        calls, closes = seen[:4], seen[4:]
        for argv in calls:
            self.assertIn(argv[0], ("ssh", "scp"))
            self.assertIn("ControlMaster=auto", argv)
            self.assertIn("ControlPath=/tmp/aion-cm-test/%C", argv)
            self.assertTrue(any(a.startswith("ControlPersist=") for a in argv))
            self.assertIn("BatchMode=yes", argv)
        self.assertEqual(sorted(c[-1] for c in closes), ["aiom", "cloud"])
        for argv in closes:
            self.assertEqual(argv[:4], ["ssh", "-o", "ControlPath=/tmp/aion-cm-test/%C", "-O"])

    def test_runner_errors_become_results(self) -> None:
        def runner(argv: list[str], **_: Any) -> subprocess.CompletedProcess[bytes]:
            raise subprocess.TimeoutExpired(argv, 1)

        res = SshExecutor(Path("/tmp/x"), runner=runner).run("cloud", "true")
        self.assertEqual(res.rc, 255)


class TestCloudDemoTemplates(unittest.TestCase):
    DEPLOY = _ROOT / "deploy" / "cloud-demo"

    def test_v3_preview_templates_are_gone(self) -> None:
        self.assertFalse((self.DEPLOY / "aion-cockpit-v3.service").exists())
        self.assertFalse((self.DEPLOY / "nginx-aion-demo-v3.conf").exists())
        for path in self.DEPLOY.iterdir():
            self.assertNotIn("8443", path.read_text(encoding="utf-8"), path.name)
            self.assertNotIn("8768", path.read_text(encoding="utf-8"), path.name)

    def test_fail2ban_ports_are_http_https_only(self) -> None:
        text = (self.DEPLOY / "fail2ban-aion-gate.local").read_text(encoding="utf-8")
        ports = [line.split("=", 1)[1].strip() for line in text.splitlines() if line.startswith("port")]
        self.assertEqual(ports, ["http,https"])

    def test_health_check_units(self) -> None:
        service = (self.DEPLOY / "aion-healthcheck.service").read_text(encoding="utf-8")
        timer = (self.DEPLOY / "aion-healthcheck.timer").read_text(encoding="utf-8")
        script = (self.DEPLOY / "aion-healthcheck.sh").read_text(encoding="utf-8")
        for line in ("Type=oneshot", "User=aion-hc", "NoNewPrivileges=yes", "IPAddressAllow=localhost", "CapabilityBoundingSet="):
            self.assertIn(line, service)
        # A DynamicUser cannot reach the system D-Bus: `systemctl is-active` would report nothing.
        self.assertNotIn("\nDynamicUser=", service)
        self.assertNotIn("User=root", service)
        self.assertIn("/opt/aion/app/deploy/cloud-demo/aion-healthcheck.sh", service)
        self.assertIn("OnCalendar=*-*-* 09:00:00", timer)
        self.assertIn("Persistent=true", timer)
        for unit in ("aion-cockpit", "aion-gate", "nginx", "fail2ban"):
            self.assertIn(unit, script)
        for needle in ("/_gate/", "/api/days", '"401"', '"200"', "-checkend", "<3>ALERT"):
            self.assertIn(needle, script)
        for forbidden in ("aqunta", "8090", "8790", "0.0.0.0", "gate.json"):
            self.assertNotIn(forbidden, script + service)
        self.assertNotIn(b"\r\n", (self.DEPLOY / "aion-healthcheck.sh").read_bytes())


if __name__ == "__main__":
    unittest.main()
