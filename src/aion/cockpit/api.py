"""Read-only cockpit HTTP API + static frontend/dist. stdlib only; bind 127.0.0.1.

Does not start collect, does not call a model, does not bind 0.0.0.0.
Export is limited to already-written daily_inspection.html / registration.xlsx.
Does not host raw/ / data/ / backups/ / reports/ as static files.
"""

from __future__ import annotations

import json
import mimetypes
import re
from dataclasses import dataclass
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from aion.cockpit.deck import (
    DEVICE_TREND_DEFAULT_DAYS,
    assemble_device_dossier,
    assemble_device_trend,
    assemble_fleet,
    assemble_timeline,
    list_available_days,
)
from aion.cockpit.index import parse_iso_date
from aion.cockpit.read_model import (
    assemble_device,
    assemble_device_history,
    assemble_history,
    assemble_overview,
    assemble_day,
    clamp_history_days,
)
from aion.paths import daily_inspection_html_file, registration_xlsx_file, reports_day_dir

BIND_HOST = "127.0.0.1"
DEFAULT_PORT = 8766
_DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_DEVICE_PATH_RE = re.compile(r"^/api/device/([A-Za-z0-9_-]+)(/history)?$")
_V2_DEVICE_PATH_RE = re.compile(r"^/api/v2/device/([A-Za-z0-9_-]+)(/trend)?$")
V2_PREFIX = "/v2"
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
FRONTEND_V2_DIST_REL = Path("frontend-v2") / "dist"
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


def frontend_dist(root: Path, dist_rel: Path = FRONTEND_DIST_REL) -> Path:
    return (root / dist_rel).resolve()


def _frontend_missing(dist_rel: Path = FRONTEND_DIST_REL) -> ApiResponse:
    if dist_rel != FRONTEND_DIST_REL:
        return _json_body(
            {
                "error": "frontend_missing",
                "message": (
                    f"{dist_rel.as_posix()} 不存在。驾驶舱 v2 页面随仓库提交；"
                    "请 git pull。采集机不要安装 Node，不要跑 npm。"
                ),
                "api": "/api/v2/days",
            }
        )
    return _json_body(
        {
            "error": "frontend_missing",
            "message": (
                "frontend/dist 不存在。工作台页面随仓库提交；"
                "请 git pull 检出含 frontend/dist 的提交。"
                "采集机不要安装 Node，不要跑 npm。"
                "JSON API 仍可用。"
            ),
            "hint": (
                "git pull（采集机不装 Node）。"
                "开发机改页面源码后：cd frontend && npm ci && npm run build，"
                "并把 frontend/dist 一并提交。"
            ),
            "api": "/api/overview",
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


def serve_frontend(
    root: Path, path: str, *, dist_rel: Path = FRONTEND_DIST_REL
) -> ApiResponse:
    """Serve a frontend dist. Missing dist is a structured 200, never 500.

    URL prefixes raw/ data/ backups/ reports/ logs/ temp/ are never hosted.
    """
    parts = [p for p in path.split("/") if p]
    if parts and parts[0] in _FORBIDDEN_STATIC_ROOTS:
        return _error(404, "not_found", "path not found", path=path)

    dist = frontend_dist(root, dist_rel)
    if not dist.is_dir():
        return _frontend_missing(dist_rel)

    rel = "/".join(parts)
    if rel == "":
        index = dist / "index.html"
        if index.is_file():
            return _file_response(index)
        return _frontend_missing(dist_rel)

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
    return _frontend_missing(dist_rel)


def _dispatch_v2(
    root: Path,
    path: str,
    query: dict[str, list[str]],
    *,
    today: date,
    program_root: Path,
) -> ApiResponse:
    """Cockpit v2 JSON (LAN-155). GET only; same date/days validation as v1."""
    if path == "/api/v2/days":
        return _json_body(list_available_days(root))

    day = _parse_date(_first(query, "date"), today=today)
    if isinstance(day, ApiResponse):
        return day

    if path == "/api/v2/fleet":
        return _json_body(assemble_fleet(root, day, program_root=program_root))

    if path == "/api/v2/timeline":
        days = _parse_days(_first(query, "days"))
        if isinstance(days, ApiResponse):
            return days
        return _json_body(assemble_timeline(root, day, days, program_root=program_root))

    match = _V2_DEVICE_PATH_RE.fullmatch(path)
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

    if path.startswith("/api/v2/"):
        return _dispatch_v2(
            root, path, query, today=today, program_root=program_root
        )

    if path == V2_PREFIX or path.startswith(V2_PREFIX + "/"):
        return serve_frontend(
            program_root, path[len(V2_PREFIX) :], dist_rel=FRONTEND_V2_DIST_REL
        )

    if path == "/api/overview":
        day = _parse_date(_first(query, "date"), today=today)
        if isinstance(day, ApiResponse):
            return day
        return _json_body(assemble_overview(root, day, program_root=program_root))

    if path == "/api/day":
        day = _parse_date(_first(query, "date"), today=today)
        if isinstance(day, ApiResponse):
            return day
        return _json_body(
            assemble_day(
                root, day, program_root=program_root, load_details=False
            ).to_dict()
        )

    if path == "/api/history":
        day = _parse_date(_first(query, "date"), today=today)
        if isinstance(day, ApiResponse):
            return day
        days = _parse_days(_first(query, "days"))
        if isinstance(days, ApiResponse):
            return days
        return _json_body(assemble_history(root, day, days, program_root=program_root))

    device_match = _DEVICE_PATH_RE.fullmatch(path)
    if device_match:
        device_id = device_match.group(1)
        if not _DEVICE_ID_RE.fullmatch(device_id):
            return _error(404, "not_found", "path not found", path=path)
        day = _parse_date(_first(query, "date"), today=today)
        if isinstance(day, ApiResponse):
            return day
        if device_match.group(2):
            days = _parse_days(_first(query, "days"))
            if isinstance(days, ApiResponse):
                return days
            payload = assemble_device_history(
                root, device_id, day, days, program_root=program_root
            )
            if payload is None:
                return _error(
                    404,
                    "unknown_device",
                    "device is not in inventory or index",
                    device_id=device_id,
                    date=day.isoformat(),
                )
            return _json_body(payload)
        item = assemble_device(
            root, day, device_id, program_root=program_root, load_details=True
        )
        if item is None:
            return _error(
                404,
                "unknown_device",
                "device is not in inventory or that day's read model",
                device_id=device_id,
                date=day.isoformat(),
            )
        return _json_body(item.to_dict())

    if path == "/api" or path.startswith("/api/"):
        return _error(404, "not_found", "path not found", path=path)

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
