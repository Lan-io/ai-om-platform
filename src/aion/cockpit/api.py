"""Read-only cockpit HTTP API + static frontend/dist. stdlib only; bind 127.0.0.1.

Does not start collect, does not call a model, does not bind 0.0.0.0.
Export is limited to already-written daily_inspection.html / registration.xlsx, plus
(LAN-170) one config backup at a time via /export/backup/<day>/<id>.cfg, returned as
stored, never parsed, off on a demo data root.
Does not host raw/ / data/ / backups/ / reports/ as static files.
"""

from __future__ import annotations

import ipaddress
import json
import mimetypes
import re
import sys
from dataclasses import dataclass
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from aion.cockpit.backups import (
    DEVICE_ID_RE,
    assemble_backups,
    default_month,
    inventory_ids,
    open_backup_file,
    parse_month,
)
from aion.cockpit.deck import (
    DEVICE_TREND_DEFAULT_DAYS,
    assemble_device_dossier,
    assemble_device_trend,
    assemble_fleet,
    assemble_timeline,
    list_available_days,
)
from aion.cockpit.index import parse_iso_date
from aion.cockpit.read_model import clamp_history_days
from aion.paths import (
    daily_inspection_html_file,
    is_demo_root,
    registration_xlsx_file,
    reports_day_dir,
)

BIND_HOST = "127.0.0.1"
DEFAULT_PORT = 8766
_DEVICE_PATH_RE = re.compile(r"^/api/device/([A-Za-z0-9_-]+)(/trend)?$")
_BACKUP_EXPORT_PREFIX = "/export/backup/"
_BACKUP_DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_EXPORT_TYPES = {
    "daily_inspection.html": ("text/html; charset=utf-8", daily_inspection_html_file),
    "registration.xlsx": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        registration_xlsx_file,
    ),
}

_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'self'",
}
FRONTEND_DIST_REL = Path("frontend") / "dist"
_FORBIDDEN_STATIC_ROOTS = frozenset(
    {"raw", "data", "backups", "reports", "logs", "temp"}
)
_ASSET_SUFFIXES = frozenset(
    {
        ".js",
        ".css",
        ".map",
        ".json",
        ".svg",
        ".ico",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".woff",
        ".woff2",
        ".ttf",
        ".txt",
    }
)


@dataclass(frozen=True)
class ApiResponse:
    status: int
    body: bytes
    content_type: str = "application/json; charset=utf-8"
    extra_headers: tuple[tuple[str, str], ...] = ()
    # Set on a served config backup: (device_id, date, bytes) for the access log line.
    audit: tuple[str, str, int] | None = None


def _json_body(payload: dict[str, Any], *, status: int = 200) -> ApiResponse:
    raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    return ApiResponse(status=status, body=raw)


def _error(status: int, code: str, message: str, **extra: Any) -> ApiResponse:
    payload: dict[str, Any] = {"error": code, "message": message}
    payload.update(extra)
    return _json_body(payload, status=status)


def _parse_date(raw: str | None, *, today: date) -> date | ApiResponse:
    if raw is None or raw == "":
        return today
    try:
        return parse_iso_date(raw)
    except ValueError:
        return _error(400, "invalid_date", "date must be YYYY-MM-DD", date=raw)


def _parse_days(raw: str | None) -> int | ApiResponse:
    if raw is None or raw == "":
        return clamp_history_days(None)
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return _error(400, "invalid_days", "days must be an integer", days=raw)
    return clamp_history_days(value)


def _first(query: dict[str, list[str]], key: str) -> str | None:
    values = query.get(key)
    if not values:
        return None
    return values[0]


def resolve_export_file(root: Path, day: date, name: str) -> Path | None:
    """Return the archive file only if it is the named html/xlsx under reports/<day>/."""
    spec = _EXPORT_TYPES.get(name)
    if spec is None:
        return None
    _ctype, factory = spec
    reports_root = (root / "reports").resolve()
    day_dir = reports_day_dir(day, root).resolve()
    target = factory(day, root).resolve()
    try:
        day_dir.relative_to(reports_root)
        target.relative_to(day_dir)
    except ValueError:
        return None
    if target.name != name:
        return None
    if not target.is_file():
        return None
    return target


def _backup_not_found() -> ApiResponse:
    return _error(404, "not_found", "backup not found")


def export_backup(
    root: Path, path: str, *, program_root: Path | None = None
) -> ApiResponse:
    """``/export/backup/<YYYY-MM-DD>/<device-id>.cfg`` (LAN-170). ``path`` is unquoted.

    Order: demo root -> path shape -> calendar date -> id format + inventory ->
    ``aion.paths`` + symlink + resolve() containment -> regular non-empty file.
    Every refusal is a 404. The file is returned byte for byte.
    """
    if is_demo_root(root):
        return _error(
            404,
            "backup_download_disabled",
            "backup download is disabled on demo dataset",
        )
    if "\\" in path or "\x00" in path:
        return _backup_not_found()
    parts = path.split("/")
    # ["", "export", "backup", "<day>", "<id>.cfg"]
    if len(parts) != 5 or parts[0] or parts[1:3] != ["export", "backup"]:
        return _backup_not_found()
    raw_day, raw_file = parts[3], parts[4]
    if not _BACKUP_DAY_RE.fullmatch(raw_day) or not raw_file.endswith(".cfg"):
        return _backup_not_found()
    try:
        day = parse_iso_date(raw_day)
    except ValueError:
        return _backup_not_found()
    device_id = raw_file[: -len(".cfg")]
    if not DEVICE_ID_RE.fullmatch(device_id):
        return _backup_not_found()
    if device_id not in inventory_ids(root, program_root=program_root):
        return _backup_not_found()
    body = open_backup_file(root, day, device_id)
    if body is None:
        return _error(
            404,
            "export_missing",
            "backup file is not present for that date",
            date=day.isoformat(),
            device_id=device_id,
        )
    return ApiResponse(
        status=200,
        body=body,
        content_type="text/plain; charset=utf-8",
        extra_headers=(
            (
                "Content-Disposition",
                f'attachment; filename="{device_id}_{day.isoformat()}.cfg"',
            ),
            ("Cache-Control", "no-store"),
        ),
        audit=(device_id, day.isoformat(), len(body)),
    )


def backup_access_line(
    audit: tuple[str, str, int], client_ip: str, *, now: datetime | None = None
) -> str:
    """One access-log line per served backup. Never carries the file body."""
    device_id, day, size = audit
    stamp = (now or datetime.now()).replace(microsecond=0).isoformat(sep=" ")
    return (
        f"backup-download time={stamp} device={device_id} date={day} "
        f"ip={client_ip} bytes={size}"
    )


def _clean_ip(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def frontend_dist(root: Path) -> Path:
    return (root / FRONTEND_DIST_REL).resolve()


def _frontend_missing() -> ApiResponse:
    return _json_body(
        {
            "error": "frontend_missing",
            "message": (
                "frontend/dist 不存在。驾驶舱页面随仓库提交；"
                "请 git pull 检出含 frontend/dist 的提交。"
                "采集机不要安装 Node，不要跑 npm。"
                "JSON API 仍可用。"
            ),
            "hint": (
                "git pull（采集机不装 Node）。"
                "开发机改页面源码后：cd frontend && npm ci && npm run build，"
                "并把 frontend/dist 一并提交。"
            ),
            "api": "/api/days",
        }
    )


def _content_type_for(path: Path) -> str:
    suffix = path.suffix.lower()
    mapping = {
        ".html": "text/html; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml",
        ".ico": "image/x-icon",
        ".png": "image/png",
        ".woff": "font/woff",
        ".woff2": "font/woff2",
        ".map": "application/json",
    }
    if suffix in mapping:
        return mapping[suffix]
    guessed, _ = mimetypes.guess_type(str(path))
    return guessed or "application/octet-stream"


def _file_response(path: Path) -> ApiResponse:
    try:
        body = path.read_bytes()
    except OSError:
        return _error(404, "not_found", "path not found")
    return ApiResponse(status=200, body=body, content_type=_content_type_for(path))


def serve_frontend(root: Path, path: str) -> ApiResponse:
    """Serve a frontend dist. Missing dist is a structured 200, never 500.

    URL prefixes raw/ data/ backups/ reports/ logs/ temp/ are never hosted.
    """
    parts = [p for p in path.split("/") if p]
    if parts and parts[0] in _FORBIDDEN_STATIC_ROOTS:
        return _error(404, "not_found", "path not found", path=path)

    dist = frontend_dist(root)
    if not dist.is_dir():
        return _frontend_missing()

    rel = "/".join(parts)
    if rel == "":
        index = dist / "index.html"
        if index.is_file():
            return _file_response(index)
        return _frontend_missing()

    candidate = (dist / rel).resolve()
    try:
        candidate.relative_to(dist)
    except ValueError:
        return _error(404, "not_found", "path not found", path=path)

    if candidate.is_file():
        return _file_response(candidate)

    suffix = Path(rel).suffix.lower()
    if suffix in _ASSET_SUFFIXES:
        return _error(404, "not_found", "path not found", path=path)

    index = dist / "index.html"
    if index.is_file():
        return _file_response(index)
    return _frontend_missing()


def _dispatch_api(
    root: Path,
    path: str,
    query: dict[str, list[str]],
    *,
    today: date,
    program_root: Path,
) -> ApiResponse:
    """Cockpit JSON (LAN-155). GET only; date / days validated before any read."""
    if path == "/api/days":
        return _json_body(list_available_days(root))

    if path == "/api/backups":
        raw_month = _first(query, "month")
        if raw_month:
            month = parse_month(raw_month)
            if month is None:
                return _error(
                    400, "invalid_month", "month must be YYYY-MM", month=raw_month
                )
        else:
            month = default_month(root, today)
        return _json_body(
            assemble_backups(root, month, today=today, program_root=program_root)
        )

    day = _parse_date(_first(query, "date"), today=today)
    if isinstance(day, ApiResponse):
        return day

    if path == "/api/fleet":
        return _json_body(assemble_fleet(root, day, program_root=program_root))

    if path == "/api/timeline":
        days = _parse_days(_first(query, "days"))
        if isinstance(days, ApiResponse):
            return days
        return _json_body(assemble_timeline(root, day, days, program_root=program_root))

    match = _DEVICE_PATH_RE.fullmatch(path)
    if match:
        device_id = match.group(1)
        if match.group(2):
            raw_days = _first(query, "days")
            days = _parse_days(raw_days) if raw_days else DEVICE_TREND_DEFAULT_DAYS
            if isinstance(days, ApiResponse):
                return days
            trend = assemble_device_trend(
                root, device_id, day, days, program_root=program_root
            )
            if trend is None:
                return _error(
                    404,
                    "unknown_device",
                    "device is not in inventory or data",
                    device_id=device_id,
                )
            return _json_body(trend)
        dossier = assemble_device_dossier(
            root, day, device_id, program_root=program_root
        )
        if dossier is None:
            return _error(
                404,
                "unknown_device",
                "device is not in inventory or that day's read model",
                device_id=device_id,
                date=day.isoformat(),
            )
        return _json_body(dossier)

    return _error(404, "not_found", "path not found", path=path)


def dispatch(
    root: Path,
    method: str,
    raw_path: str,
    *,
    today: date | None = None,
    program_root: Path | None = None,
) -> ApiResponse:
    today = today or date.today()
    program_root = program_root or root
    parsed = urlparse(raw_path)
    path = unquote(parsed.path or "/")
    if ".." in path.split("/"):
        return _error(404, "not_found", "path not found", path=path)
    if method != "GET":
        return _error(405, "method_not_allowed", "only GET is supported")

    query = parse_qs(parsed.query, keep_blank_values=True)

    if path == "/api" or path.startswith("/api/"):
        return _dispatch_api(root, path, query, today=today, program_root=program_root)

    if path == "/export/backup" or path.startswith(_BACKUP_EXPORT_PREFIX):
        return export_backup(root, path, program_root=program_root)

    if path.startswith("/export/"):
        name = path[len("/export/") :]
        day = _parse_date(_first(query, "date"), today=today)
        if isinstance(day, ApiResponse):
            return day
        if name not in _EXPORT_TYPES:
            return _error(404, "not_found", "export not found", path=path)
        target = resolve_export_file(root, day, name)
        if target is None:
            return _error(
                404,
                "export_missing",
                "archive file is not present for that date",
                date=day.isoformat(),
                name=name,
            )
        try:
            body = target.read_bytes()
        except OSError:
            return _error(404, "export_missing", "archive file is not readable", name=name)
        ctype = _EXPORT_TYPES[name][0]
        return ApiResponse(
            status=200,
            body=body,
            content_type=ctype,
            extra_headers=(
                ("Content-Disposition", f'attachment; filename="{name}"'),
            ),
        )

    return serve_frontend(program_root, path)


def make_handler(
    root: Path, program_root: Path | None = None
) -> type[BaseHTTPRequestHandler]:
    resolved_root = root.resolve()
    resolved_program = (program_root or root).resolve()

    class CockpitAPIHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _write(self, response: ApiResponse) -> None:
            self.send_response(response.status)
            self.send_header("Content-Type", response.content_type)
            self.send_header("Content-Length", str(len(response.body)))
            for key, value in _SECURITY_HEADERS.items():
                self.send_header(key, value)
            for key, value in response.extra_headers:
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(response.body)
            if response.audit is not None:
                client_ip = _clean_ip(self.headers.get("X-Real-IP")) or str(
                    self.client_address[0]
                )
                try:
                    print(
                        backup_access_line(response.audit, client_ip),
                        file=sys.stderr,
                        flush=True,
                    )
                except (OSError, ValueError, AttributeError):
                    pass  # no usable stderr; the download itself already went out

        def do_GET(self) -> None:  # noqa: N802 — stdlib handler name
            self._write(
                dispatch(
                    resolved_root,
                    "GET",
                    self.path,
                    program_root=resolved_program,
                )
            )

        def do_POST(self) -> None:  # noqa: N802
            self._write(
                dispatch(
                    resolved_root,
                    "POST",
                    self.path,
                    program_root=resolved_program,
                )
            )

    return CockpitAPIHandler


def serve(
    root: Path,
    *,
    host: str = BIND_HOST,
    port: int = DEFAULT_PORT,
    program_root: Path | None = None,
) -> ThreadingHTTPServer:
    if host != BIND_HOST:
        raise ValueError(f"cockpit API binds {BIND_HOST} only, not {host}")
    handler = make_handler(root, program_root=program_root)
    return ThreadingHTTPServer((BIND_HOST, port), handler)
