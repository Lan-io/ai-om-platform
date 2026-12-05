"""One-command cloud demo publish (LAN-158).

Runs on the dev machine. Builds a fresh sanitized dataset on the collector (``aiom``), pulls only
the sanitized output back, rechecks it locally against the repo inventory, then replaces the cloud
demo's data (and, with ``--with-app``, its program package) and keeps only the newest version.

Order (``--dry-run`` prints this and makes no remote call)::

    local    window check (02:30-04:30 refused) · with --with-app: clean tree, HEAD on origin/main
    aiom     build_demo_dataset.py --rerender-reports into a temp dir (leak -> exit 3) · tar
    local    pull the tarball · delete the aiom temp dir · extract · inventory recheck (exit 3)
    local    with --with-app: git archive HEAD <package paths>
    cloud    preflight: app dir kind, current targets, gate.json sha256 (never its content)
    cloud    upload · stage /srv/aion-demo/<stamp> (root:aion, o=) and /opt/aion/releases/<stamp>
    cloud    switch: [migrate plain /opt/aion/app] · app symlink · units / nginx site (backup,
             nginx -t, restore on failure) · data ``current`` symlink · restart services
    cloud    self-check (+ public 401 / single CSP) -> on failure roll back, delete nothing, exit 4
    cloud    list old releases / batches / backups, then delete exactly those

Every ``ssh`` / ``scp`` goes through one control connection per host (the cloud's port 22 is
rate-limited by ufw ``LIMIT``). Each cloud phase is one ``sudo -n bash -s`` call.

The gate is never touched: ``/etc/aion-gate`` and ``/var/lib/aion-gate`` are not written, the code
is never set or revoked; the only access is ``sha256sum gate.json`` before and after.

Exit codes: 0 published / 2 bad arguments or refused precondition / 3 leak found / 4 remote failure.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import shlex
import shutil
import ssl
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Protocol, cast

from aion.demo import DEMO_MANIFEST

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_LEAK = 3
EXIT_REMOTE = 4

# Daily chain on aiom: basic 02:30 -> registration 04:15 (PROGRESS.md section 3), in aiom's
# local time (China Standard Time, no DST), whatever the dev machine's timezone is.
BATCH_WINDOW = (time(2, 30), time(4, 30))
SITE_TZ = timezone(timedelta(hours=8), "CST")

# docs/ops-cloud-demo.md "第二步": the only paths that go to the cloud.
APP_PACKAGE_PATHS = (
    "src",
    "scripts/serve_cockpit_api.py",
    "scripts/demo_gate.py",
    "frontend/dist",
    "requirements.txt",
    "deploy/cloud-demo",
)
SYNCED_UNITS = ("aion-cockpit.service", "aion-gate.service")
SITE_TEMPLATE = "deploy/cloud-demo/nginx-aion-demo.conf"
DEMO_GATE_MARKERS = ("演示环境 · 脱敏数据", "夜巡")

# Inventory fields that identify a device or its access. vendor / model / role / device_type /
# tags / id / dates are kept in the demo by design, so they are not searched for.
RECHECK_FIELDS = ("hostname", "management_ip", "site", "username", "ssh_key", "notes")

_STAMP_RE = re.compile(r"^\d{8}-\d{6}$")
_LEAK_VALUE = re.compile(r"^(\s*\S+: [a-z0-9-]+):.*$")
_KV_RE = re.compile(r"^([a-z][a-z0-9_]*)=(.*)$")


class PublishError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


# ------------------------------------------------------------------ executors


@dataclass
class Result:
    rc: int
    out: str = ""
    err: str = ""


class Executor(Protocol):
    def run(self, host: str, command: str, *, stdin: str | None = None, timeout: float = 600) -> Result: ...

    def put(self, host: str, local: Path, remote: str) -> Result: ...

    def get(self, host: str, remote: str, local: Path) -> Result: ...

    def close(self) -> None: ...


Runner = Callable[..., "subprocess.CompletedProcess[bytes]"]


class SshExecutor:
    """System ``ssh`` / ``scp``; every call carries the same ControlMaster options."""

    def __init__(self, control_dir: Path, *, runner: Runner | None = None, persist: str = "15m") -> None:
        self.control_dir = control_dir
        self.persist = persist
        self._runner: Runner = runner or cast(Runner, subprocess.run)
        self._hosts: set[str] = set()

    @property
    def control_path(self) -> str:
        return f"{self.control_dir.as_posix()}/%C"

    def options(self) -> list[str]:
        return [
            "-o", "ControlMaster=auto",
            "-o", f"ControlPath={self.control_path}",
            "-o", f"ControlPersist={self.persist}",
            "-o", "BatchMode=yes",
            "-o", "ServerAliveInterval=15",
        ]  # fmt: skip

    def _call(self, argv: list[str], stdin: str | None, timeout: float) -> Result:
        try:
            proc = self._runner(
                argv,
                input=stdin.encode("utf-8") if stdin is not None else None,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return Result(255, "", f"{type(exc).__name__}: {exc}")
        out = proc.stdout.decode("utf-8", errors="replace") if proc.stdout else ""
        err = proc.stderr.decode("utf-8", errors="replace") if proc.stderr else ""
        return Result(proc.returncode, out, err)

    def run(self, host: str, command: str, *, stdin: str | None = None, timeout: float = 600) -> Result:
        self._hosts.add(host)
        return self._call(["ssh", *self.options(), host, command], stdin, timeout)

    def put(self, host: str, local: Path, remote: str) -> Result:
        self._hosts.add(host)
        return self._call(["scp", "-q", *self.options(), str(local), f"{host}:{remote}"], None, 1800)

    def get(self, host: str, remote: str, local: Path) -> Result:
        self._hosts.add(host)
        return self._call(["scp", "-q", *self.options(), f"{host}:{remote}", str(local)], None, 1800)

    def close(self) -> None:
        for host in sorted(self._hosts):
            self._call(["ssh", "-o", f"ControlPath={self.control_path}", "-O", "exit", host], None, 30)
        self._hosts.clear()


@contextmanager
def ssh_executor() -> Iterator[SshExecutor]:
    # A short socket directory: unix socket paths are limited to ~104 bytes on macOS.
    base = "/tmp" if Path("/tmp").is_dir() else None
    control_dir = Path(tempfile.mkdtemp(prefix="aion-cm-", dir=base))
    control_dir.chmod(0o700)
    executor = SshExecutor(control_dir)
    try:
        yield executor
    finally:
        executor.close()
        shutil.rmtree(control_dir, ignore_errors=True)


# --------------------------------------------------------------------- layout


@dataclass(frozen=True)
class Layout:
    """Cloud paths (docs/ops-cloud-demo.md); overridable so the scripts can be rehearsed in a sandbox."""

    app: str = "/opt/aion/app"
    releases: str = "/opt/aion/releases"
    pip: str = "/opt/aion/venv/bin/pip"
    data: str = "/srv/aion-demo"
    data_group: str = "aion"
    site: str = "/etc/nginx/sites-available/aion-demo"
    unit_dir: str = "/etc/systemd/system"
    backups: str = "/var/backups/aion-publish"
    gate_config: str = "/etc/aion-gate/gate.json"
    upload_base: str = "/tmp"
    cockpit_url: str = "http://127.0.0.1:8766"
    gate_page_url: str = "https://127.0.0.1/_gate/"
    # Remote shell for every cloud phase, and an optional PATH prefix (sandbox rehearsal stubs).
    shell: str = "sudo -n bash -s"
    path_prefix: str = ""


def _header(layout: Layout, stamp: str, *, strict: bool = True) -> str:
    values = {
        "STAMP": stamp,
        "APP": layout.app,
        "RELEASES": layout.releases,
        "PIP": layout.pip,
        "DATA": layout.data,
        "GROUP": layout.data_group,
        "SITE": layout.site,
        "UNITDIR": layout.unit_dir,
        "BACKUPS": layout.backups,
        "GATE": layout.gate_config,
        "UP": f"{layout.upload_base}/aion-publish-{stamp}",
        "COCKPIT": layout.cockpit_url,
        "GATEPAGE": layout.gate_page_url,
    }
    lines = ["set -euo pipefail" if strict else "set -uo pipefail", "shopt -s nullglob"]
    if layout.path_prefix:
        lines.append(f"export PATH={shlex.quote(layout.path_prefix)}:\"$PATH\"")
    lines += [f"{k}={shlex.quote(v)}" for k, v in values.items()]
    lines += ['REL="$RELEASES/$STAMP"', 'BATCH="$DATA/$STAMP"', 'BK="$BACKUPS/$STAMP"', 'FALLBACK="$APP.pre-release-$STAMP"']
    return "\n".join(lines) + "\n"


def script_preflight(layout: Layout, stamp: str) -> str:
    return _header(layout, stamp) + r"""
if [ -L "$APP" ]; then echo "app_kind=link"; echo "app_target=$(readlink "$APP")"
elif [ -d "$APP" ]; then echo "app_kind=dir"
else echo "app_kind=missing"; fi
if [ -L "$DATA/current" ]; then echo "data_target=$(readlink "$DATA/current")"; else echo "data_target="; fi
if [ -f "$SITE" ]; then echo "site=1"; else echo "site=0"; fi
if [ -x "$PIP" ]; then echo "venv=1"; else echo "venv=0"; fi
for x in "$REL" "$BATCH" "$FALLBACK"; do if [ -e "$x" ]; then echo "exists=$x"; fi; done
echo "gate_sha=$(sha256sum "$GATE" | cut -c1-64)"
# Never take over a pre-existing path in /tmp: mkdir fails if anything is there already.
mkdir -m 0700 "$UP"
# Report the dir as ours before anything else can fail: only then may cleanup remove it.
echo "upload_dir=$UP"
chown "${SUDO_USER:-root}" "$UP"
"""


def script_stage(layout: Layout, stamp: str, data_sha: str, app_sha: str | None) -> str:
    s = _header(layout, stamp) + f"""
DATA_SHA={shlex.quote(data_sha)}
APP_SHA={shlex.quote(app_sha or "")}
""" + r"""
echo "$DATA_SHA  $UP/data.tgz" | sha256sum -c --quiet -
[ ! -e "$BATCH" ]
mkdir -m 0750 "$BATCH"
tar -xzf "$UP/data.tgz" -C "$BATCH" --no-same-owner
test -f "$BATCH/DEMO_MANIFEST.json"
chown -R "root:$GROUP" "$BATCH"
chmod -R u=rwX,g=rX,o= "$BATCH"
echo "batch=$BATCH"
if [ -n "$APP_SHA" ]; then
  echo "$APP_SHA  $UP/app.tgz" | sha256sum -c --quiet -
  install -d -m 0755 "$RELEASES"
  [ ! -e "$REL" ]
  mkdir -m 0755 "$REL"
  tar -xzf "$UP/app.tgz" -C "$REL" --no-same-owner
  chown -R root:root "$REL"
  chmod -R u=rwX,go=rX "$REL"
  echo "release=$REL"
  if [ -f "$APP/requirements.txt" ] && cmp -s "$REL/requirements.txt" "$APP/requirements.txt"; then
    echo "venv=unchanged"
  else
    "$PIP" install --disable-pip-version-check --quiet -r "$REL/requirements.txt"
    echo "venv=updated"
  fi
fi
"""
    return s


def script_switch(layout: Layout, stamp: str, *, with_app: bool, migrate: bool) -> str:
    units = " ".join(shlex.quote(u) for u in SYNCED_UNITS)
    restart = "aion-cockpit.service aion-gate.service" if with_app else "aion-cockpit.service"
    return _header(layout, stamp) + f"""
WITH_APP={1 if with_app else 0}
MIGRATE={1 if migrate else 0}
UNITS=({units})
""" + r"""
install -d -m 0700 "$BK"
if [ "$WITH_APP" = 1 ]; then
  # 1. program: a plain directory is renamed once (kept as the rollback copy), then the symlink flips.
  if [ -L "$APP" ]; then :
  elif [ -d "$APP" ]; then
    if [ "$MIGRATE" != 1 ]; then echo "error=app-is-a-directory" >&2; exit 6; fi
    [ ! -e "$FALLBACK" ]
    mv -T "$APP" "$FALLBACK"
    echo "migrated=$FALLBACK"
  fi
  ln -sfn "$REL" "$APP.new-$STAMP"
  mv -T "$APP.new-$STAMP" "$APP"
  echo "app_link=$REL"
  # 2. systemd units: only when different from the template; back up first.
  reload=0
  for u in "${UNITS[@]}"; do
    src="$REL/deploy/cloud-demo/$u"
    if ! cmp -s "$src" "$UNITDIR/$u"; then
      if [ -f "$UNITDIR/$u" ]; then cp -p "$UNITDIR/$u" "$BK/$u"; fi
      install -m 0644 "$src" "$UNITDIR/$u"
      echo "unit_updated=$u"
      reload=1
    fi
  done
  if [ "$reload" = 1 ]; then systemctl daemon-reload; fi
  # 3. nginx site aion-demo only: back up, replace, nginx -t, reload; restore the backup on failure.
  src="$REL/deploy/cloud-demo/nginx-aion-demo.conf"
  if ! cmp -s "$src" "$SITE"; then
    cp -p "$SITE" "$BK/site"
    install -m 0644 "$src" "$SITE"
    if nginx -t; then
      systemctl reload nginx
      echo "nginx=updated"
    else
      cp -p "$BK/site" "$SITE"
      echo "nginx=restored"
      exit 5
    fi
  else
    echo "nginx=unchanged"
  fi
fi
# 4. data: ln -sfn to a temporary name, then an atomic rename over "current".
ln -sfn "$BATCH" "$DATA/current.new-$STAMP"
mv -T "$DATA/current.new-$STAMP" "$DATA/current"
echo "data_link=$BATCH"
# 5. the cockpit resolves its data root once at start-up: always restart it.
""" + f"systemctl restart {restart}\necho restarted={restart.replace(' ', ',')}\n"


def script_selfcheck(layout: Layout, stamp: str) -> str:
    return _header(layout, stamp, strict=False) + r"""
up=0
for _ in $(seq 1 30); do
  if curl -sf -o /dev/null --max-time 3 "$COCKPIT/api/days"; then up=1; break; fi
  sleep 1
done
echo "cockpit_up=$up"
up=0
for _ in $(seq 1 30); do
  code=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 3 "$GATEPAGE")
  if [ "$code" = 200 ]; then up=1; break; fi
  sleep 1
done
echo "gate_up=$up"
echo "days_b64=$(curl -s --max-time 10 "$COCKPIT/api/days" | base64 | tr -d '\n')"
echo "gate_page_b64=$(curl -sk --max-time 10 "$GATEPAGE" | base64 | tr -d '\n')"
echo "index_served=$(curl -s --max-time 10 "$COCKPIT/" | sha256sum | cut -c1-64)"
echo "index_package=$(sha256sum "$APP/frontend/dist/index.html" | cut -c1-64)"
echo "gate_sha=$(sha256sum "$GATE" | cut -c1-64)"
echo "app_now=$(readlink "$APP" || true)"
echo "data_now=$(readlink "$DATA/current" || true)"
"""


def script_rollback(layout: Layout, stamp: str, *, with_app: bool, prev_app: str, prev_data: str) -> str:
    units = " ".join(shlex.quote(u) for u in SYNCED_UNITS)
    restart = "aion-cockpit.service aion-gate.service" if with_app else "aion-cockpit.service"
    return _header(layout, stamp, strict=False) + f"""
WITH_APP={1 if with_app else 0}
PREV_APP={shlex.quote(prev_app)}
PREV_DATA={shlex.quote(prev_data)}
UNITS=({units})
""" + r"""
rc=0
if [ "$WITH_APP" = 1 ]; then
  if [ -d "$FALLBACK" ] && [ ! -L "$FALLBACK" ]; then
    if [ -L "$APP" ]; then rm -f "$APP"; fi
    if [ ! -e "$APP" ]; then mv -T "$FALLBACK" "$APP" || rc=1; else rc=1; fi
    echo "app_restored=$APP (directory)"
  elif [ -n "$PREV_APP" ]; then
    { ln -sfn "$PREV_APP" "$APP.rollback-$STAMP" && mv -T "$APP.rollback-$STAMP" "$APP"; } || rc=1
    echo "app_restored=$PREV_APP"
  fi
  rm -f "$APP.new-$STAMP"
  reload=0
  for u in "${UNITS[@]}"; do
    if [ -f "$BK/$u" ]; then cp -p "$BK/$u" "$UNITDIR/$u" || rc=1; reload=1; echo "unit_restored=$u"; fi
  done
  if [ "$reload" = 1 ]; then systemctl daemon-reload || rc=1; fi
  if [ -f "$BK/site" ]; then
    if ! cmp -s "$BK/site" "$SITE"; then cp -p "$BK/site" "$SITE" || rc=1; fi
    if nginx -t; then systemctl reload nginx || rc=1; else rc=1; fi
    echo "nginx_restored=1"
  fi
fi
if [ -n "$PREV_DATA" ]; then
  { ln -sfn "$PREV_DATA" "$DATA/current.rollback-$STAMP" && mv -T "$DATA/current.rollback-$STAMP" "$DATA/current"; } || rc=1
  echo "data_restored=$PREV_DATA"
fi
rm -f "$DATA/current.new-$STAMP"
""" + f"systemctl restart {restart} || rc=1\n" + 'echo "rollback_rc=$rc"\nexit "$rc"\n'


def script_prune_list(layout: Layout, stamp: str) -> str:
    return _header(layout, stamp) + r"""
cur_app=$(readlink -f "$APP")
cur_data=$(readlink -f "$DATA/current")
if [ -z "$cur_app" ] || [ -z "$cur_data" ]; then echo "error=no-current" >&2; exit 7; fi
for d in "$RELEASES"/*; do
  n=$(basename "$d")
  if [ -L "$d" ] || [ ! -d "$d" ] || [[ ! $n =~ ^[0-9]{8}-[0-9]{6}$ ]]; then continue; fi
  if [ "$(readlink -f "$d")" = "$cur_app" ]; then continue; fi
  echo "delete=$d"
done
for d in "$APP".pre-release-*; do
  if [ -d "$d" ] && [ ! -L "$d" ]; then echo "delete=$d"; fi
done
for d in "$DATA"/*; do
  n=$(basename "$d")
  if [ -L "$d" ] || [ ! -d "$d" ]; then continue; fi
  if [[ ! $n =~ ^[0-9]{8}(-[0-9]{6})?$ ]]; then echo "keep_unknown=$d"; continue; fi
  if [ "$(readlink -f "$d")" = "$cur_data" ]; then continue; fi
  echo "delete=$d"
done
for d in "$BACKUPS"/*; do
  n=$(basename "$d")
  if [ -d "$d" ] && [ ! -L "$d" ] && [[ $n =~ ^[0-9]{8}-[0-9]{6}$ ]]; then echo "delete=$d"; fi
done
"""


def allowed_prune_path(path: str, layout: Layout) -> bool:
    """Only the shapes ``script_prune_list`` can produce; anything else is refused."""
    if "/../" in path or path.endswith("/..") or "\n" in path:
        return False
    parent, _, name = path.rpartition("/")
    if parent == layout.releases or parent == layout.backups:
        return bool(_STAMP_RE.fullmatch(name))
    if parent == layout.data:
        return bool(re.fullmatch(r"\d{8}(-\d{6})?", name))
    if path.startswith(layout.app + ".pre-release-"):
        return bool(_STAMP_RE.fullmatch(path[len(layout.app + ".pre-release-") :]))
    return False


def script_prune_delete(layout: Layout, stamp: str, victims: Sequence[str]) -> str:
    quoted = " ".join(shlex.quote(v) for v in victims)
    return _header(layout, stamp) + f"VICTIMS=({quoted})\n" + r"""
cur_app=$(readlink -f "$APP")
cur_data=$(readlink -f "$DATA/current")
for v in "${VICTIMS[@]}"; do
  r=$(readlink -f "$v")
  if [ "$r" = "$cur_app" ] || [ "$r" = "$cur_data" ]; then echo "error=refuse-current:$v" >&2; exit 7; fi
done
for v in "${VICTIMS[@]}"; do
  rm -rf --one-file-system -- "$v"
  echo "deleted=$v"
done
"""


def script_cleanup_upload(layout: Layout, stamp: str) -> str:
    return _header(layout, stamp, strict=False) + 'rm -rf -- "$UP"\necho "cleaned=$UP"\n'


def aiom_build_script(aiom_root: str, stamp: str, days: int) -> str:
    root = aiom_root.replace("'", "''")
    return f"""$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
Set-Location -LiteralPath '{root}'
$out = Join-Path $env:TEMP 'aion-demo-{stamp}'
"head=" + (git rev-parse HEAD)
"out=$out"
& '{root}\\.venv\\Scripts\\python.exe' scripts\\build_demo_dataset.py --out $out --days {days} --rerender-reports
$rc = $LASTEXITCODE
"build_rc=$rc"
if ($rc -eq 0) {{
  tar.exe -czf "$out.tgz" -C $out .
  if ($LASTEXITCODE -ne 0) {{ "tar_rc=$LASTEXITCODE"; exit 4 }}
  "tgz=$out.tgz"
  "tgz_sha=" + (Get-FileHash -LiteralPath "$out.tgz" -Algorithm SHA256).Hash.ToLower()
}}
exit $rc
"""


def aiom_cleanup_script(stamp: str) -> str:
    # LAN-172: Remove-Item errors are non-terminating by default, so a locked file left
    # the exit code at 0. Stop on error and re-check that both paths are gone.
    return f"""$ErrorActionPreference = 'Stop'
$out = Join-Path $env:TEMP 'aion-demo-{stamp}'
foreach ($p in $out, "$out.tgz") {{ if (Test-Path -LiteralPath $p) {{ Remove-Item -LiteralPath $p -Recurse -Force }} }}
foreach ($p in $out, "$out.tgz") {{ if (Test-Path -LiteralPath $p) {{ "left=$p"; exit 1 }} }}
"cleaned=$out"
"""


def pwsh_command(script: str) -> str:
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    return f"pwsh -NoProfile -NonInteractive -EncodedCommand {encoded}"


# --------------------------------------------------------------- local checks


def in_batch_window(now: datetime) -> bool:
    start, end = BATCH_WINDOW
    return start <= now.time() < end


def recheck_tokens(inventory: list[dict[str, Any]]) -> list[tuple[str, re.Pattern[bytes]]]:
    tokens: list[tuple[str, re.Pattern[bytes]]] = []
    seen: set[tuple[str, str]] = set()
    for row in inventory:
        for key in RECHECK_FIELDS:
            value = row.get(key)
            if not isinstance(value, str):
                continue
            text = value.strip()
            if len(text) < 2 or (key, text) in seen:
                continue
            seen.add((key, text))
            raw = re.escape(text.encode("utf-8"))
            if key == "management_ip":
                pattern = re.compile(rb"(?<![\d.])" + raw + rb"(?!\d|\.\d)")
            else:
                flags = re.IGNORECASE if len(text) >= 4 else 0
                pattern = re.compile(rb"(?<![A-Za-z0-9])" + raw + rb"(?![A-Za-z0-9])", flags)
            tokens.append((f"{key}#{row.get('id', '?')}", pattern))
    return tokens


def recheck_output(out_dir: Path, inventory_path: Path) -> list[str]:
    """Byte-search every file under ``out_dir`` for identifying inventory values.

    Independent of the sanitizer's own scan: reads the repo inventory directly. Hits name the
    file and the field (``hostname#dev-01``), never the value itself.
    """
    try:
        loaded = json.loads(inventory_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PublishError(EXIT_USAGE, f"cannot read inventory {inventory_path}: {exc}") from exc
    if not isinstance(loaded, list) or not loaded:
        raise PublishError(EXIT_USAGE, f"inventory is empty or not a list: {inventory_path}")
    inventory = [cast(dict[str, Any], row) for row in cast(list[Any], loaded) if isinstance(row, dict)]
    tokens = recheck_tokens(inventory)
    hits: list[str] = []
    for path in sorted(p for p in out_dir.rglob("*") if p.is_file()):
        data = path.read_bytes()
        rel = path.relative_to(out_dir).as_posix()
        for label, pattern in tokens:
            if pattern.search(data):
                hits.append(f"{rel}: {label}")
    return hits


def parse_kv(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for line in text.splitlines():
        m = _KV_RE.match(line.strip())
        if m:
            out.setdefault(m.group(1), []).append(m.group(2))
    return out


def first(kv: dict[str, list[str]], key: str, default: str = "") -> str:
    values = kv.get(key)
    return values[0] if values else default


GitRunner = Callable[[list[str]], tuple[int, str]]


def _git(repo: Path) -> GitRunner:
    def run(args: list[str]) -> tuple[int, str]:
        proc = subprocess.run(["git", *args], cwd=repo, capture_output=True, check=False)
        return proc.returncode, (proc.stdout or b"").decode("utf-8", errors="replace")

    return run


HttpGet = Callable[[str], tuple[int, list[tuple[str, str]], bytes]]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


def http_get(url: str) -> tuple[int, list[tuple[str, str]], bytes]:
    opener = urllib.request.build_opener(
        _NoRedirect(), urllib.request.HTTPSHandler(context=ssl.create_default_context())
    )
    request = urllib.request.Request(url, headers={"User-Agent": "aion-publish"})
    try:
        with opener.open(request, timeout=15) as resp:
            return int(resp.status), list(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as exc:
        return int(exc.code), list(exc.headers.items()), exc.read()


def public_url_from_ssh(host: str) -> str:
    """``https://<HostName>/`` from the local ssh config (no connection is made)."""
    proc = subprocess.run(["ssh", "-G", host], capture_output=True, check=False)
    for line in (proc.stdout or b"").decode("utf-8", errors="replace").splitlines():
        key, _, value = line.partition(" ")
        if key.lower() == "hostname" and value.strip():
            return f"https://{value.strip()}/"
    raise PublishError(EXIT_USAGE, f"cannot resolve the HostName of ssh host {host!r}; pass --public-url")


# ------------------------------------------------------------------- publish


@dataclass
class Options:
    repo: Path
    aiom_host: str = "aiom"
    cloud_host: str = "cloud"
    aiom_root: str = r"C:\ai-om-platform"
    days: int = 30
    with_app: bool = False
    migrate_app_dir: bool = False
    dry_run: bool = False
    force_window: bool = False
    public_url: str | None = None


@dataclass
class State:
    stamp: str
    app_kind: str = ""
    prev_app: str = ""
    prev_data: str = ""
    gate_sha: str = ""
    last_day: str = ""
    upload_created: bool = False
    log: list[str] = field(default_factory=lambda: [])


class Publisher:
    def __init__(
        self,
        opts: Options,
        executor: Executor,
        *,
        layout: Layout | None = None,
        now: datetime | None = None,
        git: GitRunner | None = None,
        http: HttpGet | None = None,
        out: Callable[[str], None] | None = None,
        workdir: Path | None = None,
    ) -> None:
        self.opts = opts
        self.ex = executor
        self.layout = layout or Layout()
        self.now = now or datetime.now(SITE_TZ)
        self.git = git or _git(opts.repo)
        self.http = http or http_get
        self._out = out or (lambda line: print(line, flush=True))
        self.workdir = workdir
        self.state = State(stamp=self.now.strftime("%Y%m%d-%H%M%S"))

    # ------------------------------------------------------------- helpers

    def say(self, line: str) -> None:
        self.state.log.append(line)
        self._out(line)

    def cloud(self, script: str, what: str, *, timeout: float = 900) -> Result:
        res = self.ex.run(self.opts.cloud_host, self.layout.shell, stdin=script, timeout=timeout)
        for line in res.out.splitlines():
            if line.startswith(("days_b64=", "gate_page_b64=")):
                continue
            self.say(f"  {line}")
        if res.rc != 0:
            for line in res.err.strip().splitlines()[-15:]:
                self.say(f"  ! {line}")
            self.say(f"[error] cloud {what} failed (rc={res.rc})")
        return res

    # --------------------------------------------------------------- steps

    def check_preconditions(self) -> None:
        if in_batch_window(self.now) and not self.opts.force_window:
            raise PublishError(
                EXIT_USAGE,
                f"{self.now:%H:%M} is inside the daily batch window 02:30-04:30; rerun later or pass --force-window",
            )
        if self.opts.with_app:
            rc, status = self.git(["status", "--porcelain"])
            if rc != 0 or status.strip():
                raise PublishError(EXIT_USAGE, "--with-app needs a clean working tree (git status is not empty)")
            rc, _ = self.git(["merge-base", "--is-ancestor", "HEAD", "origin/main"])
            if rc != 0:
                raise PublishError(EXIT_USAGE, "--with-app needs HEAD on origin/main (merge and pull first)")
        inventory = self.opts.repo / "docs" / "device-inventory.json"
        if not inventory.is_file():
            raise PublishError(EXIT_USAGE, f"repo inventory not found for the local recheck: {inventory}")
        if self.opts.public_url is None:
            self.opts.public_url = public_url_from_ssh(self.opts.cloud_host)
        if not re.fullmatch(r"https://[^/\s]+/?", self.opts.public_url):
            raise PublishError(EXIT_USAGE, f"--public-url must be https://<host>/: {self.opts.public_url!r}")

    def plan(self) -> list[str]:
        o, lay, st = self.opts, self.layout, self.state.stamp
        steps = [
            f"[plan] stamp {st} · aiom={o.aiom_host} cloud={o.cloud_host} ({o.public_url}) · days={o.days}"
            + (" · with-app" if o.with_app else "")
            + (" · migrate-app-dir" if o.migrate_app_dir else ""),
            f"[plan] aiom: build_demo_dataset.py --days {o.days} --rerender-reports -> %TEMP%\\aion-demo-{st} (leak -> exit 3)",
            "[plan] local: pull the sanitized tarball, delete the aiom temp dir, recheck against docs/device-inventory.json",
        ]
        if o.with_app:
            steps.append(f"[plan] local: git archive HEAD {' '.join(APP_PACKAGE_PATHS)}")
        steps += [
            f"[plan] cloud: preflight (app kind, current targets, sha256 of {lay.gate_config})",
            f"[plan] cloud: upload to {lay.upload_base}/aion-publish-{st}; stage {lay.data}/{st} (root:{lay.data_group}, o=)",
        ]
        if o.with_app:
            steps += [
                f"[plan] cloud: stage {lay.releases}/{st}; pip install -r only if requirements.txt changed",
                (f"[plan] cloud: rename plain {lay.app} -> {lay.app}.pre-release-{st} (rollback copy); " if o.migrate_app_dir else "[plan] cloud: ")
                + f"{lay.app} -> {lay.releases}/{st} (ln -sfn + mv -T)",
                f"[plan] cloud: sync {', '.join(SYNCED_UNITS)} and site {lay.site} from the release "
                "(backup; nginx -t before reload, restore on failure)",
            ]
        steps += [
            f"[plan] cloud: {lay.data}/current -> {lay.data}/{st} (ln -sfn + mv -T); restart aion-cockpit"
            + (" + aion-gate" if o.with_app else ""),
            "[plan] check: /api/days dataset.mode=demo + last_day, /_gate/ 200 with demo copy, public /api/days 401, "
            "one CSP header, index.html = package, gate.json sha256 unchanged",
            "[plan] on failure: roll back links, units and site; delete nothing; exit 4",
            f"[plan] on success: list then delete older {lay.releases}/<stamp>, {lay.app}.pre-release-*, "
            f"{lay.data}/<batch> other than current, {lay.backups}/<stamp>",
        ]
        return steps

    def build_on_aiom(self, work: Path) -> Path:
        o, st = self.opts, self.state.stamp
        self.say(f"[step] aiom: building the sanitized dataset ({o.days} days)")
        res = self.ex.run(o.aiom_host, pwsh_command(aiom_build_script(o.aiom_root, st, o.days)), timeout=3600)
        kv = parse_kv(res.out)
        leak = first(kv, "build_rc") == "3" or res.rc == 3
        for line in res.out.splitlines():
            if line.startswith(("[ok]", "[warn]", "[error]")):
                self.say(f"  {line}")
        for line in res.err.strip().splitlines()[-40:]:
            # The builder lists leaks as "  <file>: <kind>:<original value>"; never relay the value.
            shown = _LEAK_VALUE.sub(r"\1:<redacted>", line) if leak else line
            self.say(f"  ! {shown}")
        try:
            if leak:
                raise PublishError(EXIT_LEAK, "aiom leak scan failed: nothing was published")
            if res.rc != 0 or not first(kv, "tgz"):
                raise PublishError(EXIT_REMOTE, f"aiom build failed (rc={res.rc})")
            aiom_head = first(kv, "head")
            rc, local_head = self.git(["rev-parse", "HEAD"])
            if rc == 0 and aiom_head and aiom_head != local_head.strip():
                self.say(f"[warn] aiom program root is at {aiom_head[:7]}, local HEAD is {local_head.strip()[:7]}")
            local = work / "data.tgz"
            remote = first(kv, "tgz").replace("\\", "/")
            got = self.ex.get(o.aiom_host, remote, local)
            if got.rc != 0 or not local.is_file():
                raise PublishError(EXIT_REMOTE, f"pulling the dataset from aiom failed: {got.err.strip()[:300]}")
            if _sha256(local) != first(kv, "tgz_sha").lower():
                raise PublishError(EXIT_REMOTE, "dataset tarball sha256 differs after transfer")
            return local
        finally:
            clean = self.ex.run(o.aiom_host, pwsh_command(aiom_cleanup_script(st)), timeout=300)
            if clean.rc != 0:
                self.say(f"[warn] aiom temp dir cleanup failed (rc={clean.rc}); remove %TEMP%\\aion-demo-{st} by hand")
            else:
                self.say("[ok] aiom temp dir removed")

    def verify_local(self, tgz: Path, work: Path) -> None:
        dest = work / "demo"
        dest.mkdir()
        with tarfile.open(tgz, "r:gz") as tar:
            tar.extractall(dest, filter="data")
        manifest_path = dest / DEMO_MANIFEST
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise PublishError(EXIT_LEAK, f"{DEMO_MANIFEST} missing or unreadable: not a verified demo root") from exc
        if not isinstance(manifest, dict) or cast(dict[str, Any], manifest).get("sanitized") is not True:
            raise PublishError(EXIT_LEAK, f"{DEMO_MANIFEST} does not declare sanitized output")
        self.state.last_day = str(cast(dict[str, Any], manifest).get("last_day") or "")
        hits = recheck_output(dest, self.opts.repo / "docs" / "device-inventory.json")
        if hits:
            self.say(f"[error] local recheck: {len(hits)} inventory value(s) found in the sanitized output")
            for line in hits[:40]:
                self.say(f"  {line}")
            raise PublishError(EXIT_LEAK, "local inventory recheck failed: nothing was published")
        self.say(f"[ok] local recheck clean · last_day {self.state.last_day}")

    def package_app(self, work: Path) -> Path:
        target = work / "app.tgz"
        rc, _ = self.git(["archive", "--format=tar.gz", "-o", str(target), "HEAD", *APP_PACKAGE_PATHS])
        if rc != 0 or not target.is_file():
            raise PublishError(EXIT_REMOTE, "git archive failed")
        self.say(f"[ok] app package {target.stat().st_size} bytes")
        return target

    def preflight(self) -> None:
        self.say("[step] cloud: preflight")
        res = self.cloud(script_preflight(self.layout, self.state.stamp), "preflight")
        kv = parse_kv(res.out)
        st = self.state
        # LAN-172: the upload dir is ours only once preflight's mkdir reported it. A
        # pre-existing path in /tmp makes mkdir fail and must never be cleaned up.
        st.upload_created = bool(first(kv, "upload_dir"))
        if res.rc != 0:
            raise PublishError(EXIT_REMOTE, "cloud preflight failed")
        st.app_kind = first(kv, "app_kind")
        st.prev_app = first(kv, "app_target")
        st.prev_data = first(kv, "data_target")
        st.gate_sha = first(kv, "gate_sha")
        if kv.get("exists"):
            raise PublishError(EXIT_REMOTE, f"target already exists on the cloud: {', '.join(kv['exists'])}")
        if not re.fullmatch(r"[0-9a-f]{64}", st.gate_sha):
            raise PublishError(EXIT_REMOTE, "could not hash the gate config")
        if self.opts.with_app:
            if first(kv, "site") != "1" or first(kv, "venv") != "1":
                raise PublishError(EXIT_REMOTE, "nginx site aion-demo or the venv is missing on the cloud")
            if st.app_kind == "dir" and not self.opts.migrate_app_dir:
                raise PublishError(
                    EXIT_USAGE,
                    f"{self.layout.app} is a plain directory: pass --migrate-app-dir once to move to releases/",
                )
            if st.app_kind == "missing":
                raise PublishError(EXIT_REMOTE, f"{self.layout.app} does not exist on the cloud")
            if st.app_kind == "link" and self.opts.migrate_app_dir:
                self.say("[info] --migrate-app-dir: already a symlink, nothing to migrate")

    def upload_and_stage(self, data_tgz: Path, app_tgz: Path | None) -> None:
        up = f"{self.layout.upload_base}/aion-publish-{self.state.stamp}"
        self.say(f"[step] cloud: upload to {up}")
        for local, name in ((data_tgz, "data.tgz"), (app_tgz, "app.tgz")):
            if local is None:
                continue
            res = self.ex.put(self.opts.cloud_host, local, f"{up}/{name}")
            if res.rc != 0:
                raise PublishError(EXIT_REMOTE, f"upload of {name} failed: {res.err.strip()[:300]}")
        self.say("[step] cloud: stage")
        res = self.cloud(
            script_stage(self.layout, self.state.stamp, _sha256(data_tgz), _sha256(app_tgz) if app_tgz else None),
            "stage",
            timeout=1800,
        )
        if res.rc != 0:
            raise PublishError(EXIT_REMOTE, "cloud stage failed")

    def switch(self) -> None:
        self.say("[step] cloud: switch")
        res = self.cloud(
            script_switch(
                self.layout, self.state.stamp, with_app=self.opts.with_app, migrate=self.opts.migrate_app_dir
            ),
            "switch",
        )
        if res.rc != 0:
            raise PublishError(EXIT_REMOTE, "cloud switch failed" + (" (nginx -t failed; site restored)" if res.rc == 5 else ""))

    def selfcheck(self) -> None:
        self.say("[step] self-check")
        res = self.cloud(script_selfcheck(self.layout, self.state.stamp), "self-check", timeout=300)
        kv = parse_kv(res.out)
        failures: list[str] = []
        lay, st = self.layout, self.state
        if first(kv, "cockpit_up") != "1":
            failures.append("cockpit did not answer on 127.0.0.1:8766")
        if first(kv, "gate_up") != "1":
            failures.append("gate page did not return 200")
        try:
            days = json.loads(base64.b64decode(first(kv, "days_b64")).decode("utf-8"))
            dataset = cast(dict[str, Any], days.get("dataset") or {})
        except (ValueError, AttributeError):
            dataset = {}
        if dataset.get("mode") != "demo":
            failures.append(f"/api/days dataset.mode is {dataset.get('mode')!r}, not 'demo'")
        if dataset.get("last_day") != st.last_day:
            failures.append(f"/api/days last_day {dataset.get('last_day')!r} != new batch {st.last_day!r}")
        try:
            page = base64.b64decode(first(kv, "gate_page_b64") or "").decode("utf-8", errors="replace")
        except ValueError:
            page = ""
        for marker in DEMO_GATE_MARKERS:
            if marker not in page:
                failures.append(f"gate page lacks {marker!r}")
        served, package = first(kv, "index_served"), first(kv, "index_package")
        if not served or served != package:
            failures.append("served index.html differs from the package")
        if first(kv, "gate_sha") != st.gate_sha:
            failures.append("gate.json sha256 changed")
        if self.opts.with_app and first(kv, "app_now") != f"{lay.releases}/{st.stamp}":
            failures.append(f"{lay.app} does not point at the new release")
        if first(kv, "data_now") != f"{lay.data}/{st.stamp}":
            failures.append(f"{lay.data}/current does not point at the new batch")
        failures += self.public_checks()
        if failures:
            for line in failures:
                self.say(f"[fail] {line}")
            raise PublishError(EXIT_REMOTE, f"self-check failed ({len(failures)} item(s))")
        self.say(f"[ok] self-check passed · gate.json sha256 unchanged ({st.gate_sha[:12]}…)")

    def public_checks(self) -> list[str]:
        base = (self.opts.public_url or "").rstrip("/")
        failures: list[str] = []
        for path, want in (("/api/days", 401), ("/_gate/", 200)):
            try:
                status, headers, _ = self.http(base + path)
            except (OSError, ValueError) as exc:
                failures.append(f"public {path}: {type(exc).__name__}: {exc}")
                continue
            if status != want:
                failures.append(f"public {path} returned {status}, expected {want}")
            csp = [v for k, v in headers if k.lower() == "content-security-policy"]
            if len(csp) != 1:
                failures.append(f"public {path} has {len(csp)} Content-Security-Policy header(s), expected 1")
        return failures

    def rollback(self) -> None:
        st = self.state
        self.say("[step] cloud: rollback")
        res = self.cloud(
            script_rollback(
                self.layout, st.stamp, with_app=self.opts.with_app, prev_app=st.prev_app, prev_data=st.prev_data
            ),
            "rollback",
        )
        if res.rc == 0:
            self.say("[ok] rolled back to the previous version; nothing deleted")
        else:
            self.say("[error] rollback incomplete: check the cloud by hand (docs/ops-cloud-demo.md)")

    def prune(self) -> None:
        self.say("[step] cloud: older versions to delete")
        res = self.cloud(script_prune_list(self.layout, self.state.stamp), "prune list")
        if res.rc != 0:
            raise PublishError(EXIT_REMOTE, "listing older versions failed (published version is live)")
        victims = parse_kv(res.out).get("delete", [])
        bad = [v for v in victims if not allowed_prune_path(v, self.layout)]
        if bad:
            raise PublishError(EXIT_REMOTE, f"refusing to delete unexpected paths: {bad}")
        if not victims:
            self.say("[ok] nothing older to delete")
            return
        res = self.cloud(script_prune_delete(self.layout, self.state.stamp, victims), "prune delete")
        if res.rc != 0:
            raise PublishError(EXIT_REMOTE, "deleting older versions failed (published version is live)")
        self.say(f"[ok] {len(victims)} older path(s) deleted; only {self.state.stamp} is kept")

    # ----------------------------------------------------------------- run

    def run(self) -> int:
        try:
            self.check_preconditions()
            for line in self.plan():
                self.say(line)
            if self.opts.dry_run:
                self.say("[dry-run] no remote call made")
                return EXIT_OK
            return self._run_live()
        except PublishError as exc:
            self.say(f"[error] {exc}")
            return exc.code
        except Exception as exc:  # noqa: BLE001 - any other failure is a remote-step failure
            self.say(f"[error] {type(exc).__name__}: {exc}")
            return EXIT_REMOTE

    def _run_live(self) -> int:
        work = self.workdir or Path(tempfile.mkdtemp(prefix="aion-publish-"))
        try:
            data_tgz = self.build_on_aiom(work)
            self.verify_local(data_tgz, work)
            app_tgz = self.package_app(work) if self.opts.with_app else None
            self.preflight()
            self.upload_and_stage(data_tgz, app_tgz)
            try:
                self.switch()
                self.selfcheck()
            except BaseException:
                # LAN-172: Ctrl-C or any unexpected error after the switch must also roll
                # back; only PublishError did before, leaving the links switched.
                try:
                    self.rollback()
                except Exception as exc:  # noqa: BLE001 - keep the original error
                    self.say(f"[error] rollback raised {type(exc).__name__}: {exc}")
                raise
            self.prune()
            self.say(f"[ok] published {self.state.stamp} (last_day {self.state.last_day})")
            return EXIT_OK
        finally:
            if self.state.upload_created:
                self.cloud(script_cleanup_upload(self.layout, self.state.stamp), "upload cleanup")
            if self.workdir is None:
                shutil.rmtree(work, ignore_errors=True)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ------------------------------------------------------------------------ CLI


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="publish_demo.py",
        description="Publish a fresh sanitized dataset (and optionally the program) to the cloud demo.",
    )
    parser.add_argument("--with-app", action="store_true", help="Also publish the program package from HEAD")
    parser.add_argument(
        "--migrate-app-dir",
        action="store_true",
        help="One-time: turn a plain /opt/aion/app directory into a releases/ symlink (needs --with-app)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print the plan; make no remote call")
    parser.add_argument("--force-window", action="store_true", help="Allow running inside 02:30-04:30")
    parser.add_argument("--days", type=int, default=30, help="Most recent N days in the demo (default 30)")
    parser.add_argument("--aiom-host", default="aiom", help="ssh host of the collector (default aiom)")
    parser.add_argument("--cloud-host", default="cloud", help="ssh host of the cloud demo (default cloud)")
    parser.add_argument("--aiom-root", default=r"C:\ai-om-platform", help="Program root on the collector")
    parser.add_argument("--public-url", default=None, help="Public base URL (default https://<cloud HostName>/)")
    return parser


def parse_options(argv: Sequence[str] | None, repo: Path) -> Options:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        raise PublishError(EXIT_OK if exc.code == 0 else EXIT_USAGE, "usage") from exc
    if args.migrate_app_dir and not args.with_app:
        raise PublishError(EXIT_USAGE, "--migrate-app-dir needs --with-app")
    if args.days < 1:
        raise PublishError(EXIT_USAGE, "--days must be >= 1")
    for name in ("aiom_host", "cloud_host"):
        if not re.fullmatch(r"[A-Za-z0-9._@-]+", getattr(args, name)):
            raise PublishError(EXIT_USAGE, f"--{name.replace('_', '-')} is not a plain ssh host name")
    if "'" in args.aiom_root or "\n" in args.aiom_root:
        raise PublishError(EXIT_USAGE, "--aiom-root must not contain quotes or newlines")
    return Options(
        repo=repo,
        aiom_host=args.aiom_host,
        cloud_host=args.cloud_host,
        aiom_root=args.aiom_root,
        days=args.days,
        with_app=args.with_app,
        migrate_app_dir=args.migrate_app_dir,
        dry_run=args.dry_run,
        force_window=args.force_window,
        public_url=args.public_url,
    )


def main(argv: Sequence[str] | None = None, *, repo: Path | None = None) -> int:
    from aion.config import PROJECT_ROOT

    try:
        opts = parse_options(argv, repo or PROJECT_ROOT)
    except PublishError as exc:
        if exc.code != EXIT_OK and str(exc) != "usage":
            print(f"[error] {exc}", file=sys.stderr)
        return exc.code
    if opts.dry_run:
        return Publisher(opts, _NoRemote()).run()
    with ssh_executor() as executor:
        return Publisher(opts, executor).run()


class _NoRemote:
    """Executor for --dry-run: any remote call is a bug."""

    def run(self, host: str, command: str, *, stdin: str | None = None, timeout: float = 600) -> Result:
        raise AssertionError("dry-run made a remote call")

    def put(self, host: str, local: Path, remote: str) -> Result:
        raise AssertionError("dry-run made a remote call")

    def get(self, host: str, remote: str, local: Path) -> Result:
        raise AssertionError("dry-run made a remote call")

    def close(self) -> None:
        return None
