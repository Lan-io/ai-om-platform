"""Read-only cockpit HTTP API. stdlib only; bind 127.0.0.1.

Does not serve HTML pages, does not start collect, does not call a model.
Export is limited to already-written daily_inspection.html / registration.xlsx.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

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
}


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


def dispatch(
    root: Path,
    method: str,
    raw_path: str,
    *,
    today: date | None = None,
) -> ApiResponse:
    today = today or date.today()
    parsed = urlparse(raw_path)
    path = unquote(parsed.path or "/")
    if ".." in path.split("/"):
        return _error(404, "not_found", "path not found", path=path)
    if method != "GET":
        return _error(405, "method_not_allowed", "only GET is supported")

    query = parse_qs(parsed.query, keep_blank_values=True)

    if path == "/api/overview":
        day = _parse_date(_first(query, "date"), today=today)
        if isinstance(day, ApiResponse):
            return day
        return _json_body(assemble_overview(root, day))

    if path == "/api/day":
        day = _parse_date(_first(query, "date"), today=today)
        if isinstance(day, ApiResponse):
            return day
        return _json_body(assemble_day(root, day).to_dict())

    if path == "/api/history":
        day = _parse_date(_first(query, "date"), today=today)
        if isinstance(day, ApiResponse):
            return day
        days = _parse_days(_first(query, "days"))
        if isinstance(days, ApiResponse):
            return days
        return _json_body(assemble_history(root, day, days))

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
            payload = assemble_device_history(root, device_id, day, days)
            if payload is None:
                return _error(
                    404,
                    "unknown_device",
                    "device is not in inventory or index",
                    device_id=device_id,
                    date=day.isoformat(),
                )
            return _json_body(payload)
        item = assemble_device(root, day, device_id)
        if item is None:
            return _error(
                404,
                "unknown_device",
                "device is not in inventory or that day's read model",
                device_id=device_id,
                date=day.isoformat(),
            )
        return _json_body(item.to_dict())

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

    return _error(404, "not_found", "path not found", path=path)


def make_handler(root: Path) -> type[BaseHTTPRequestHandler]:
    resolved_root = root.resolve()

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
            self._write(dispatch(resolved_root, "GET", self.path))

        def do_POST(self) -> None:  # noqa: N802
            self._write(dispatch(resolved_root, "POST", self.path))

    return CockpitAPIHandler


def serve(
    root: Path,
    *,
    host: str = BIND_HOST,
    port: int = DEFAULT_PORT,
) -> ThreadingHTTPServer:
    if host != BIND_HOST:
        raise ValueError(f"cockpit API binds {BIND_HOST} only, not {host}")
    handler = make_handler(root)
    return ThreadingHTTPServer((BIND_HOST, port), handler)
