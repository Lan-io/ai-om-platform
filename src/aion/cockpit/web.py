"""Local read-only cockpit HTTP server (stdlib http.server).

Binds 127.0.0.1. First screen is a four-block NOC page. History HTML/xlsx
downloads live on /history. Never returns raw/ or backup bodies.
Never SSH, never calls a model, never runs collect in a request.
"""

from __future__ import annotations

import argparse
import html
import json
import mimetypes
import sqlite3
import sys
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from aion.config import PROJECT_ROOT
from aion.cockpit.day_payload import build_day_payload
from aion.cockpit.index import connect_index, parse_iso_date, rebuild_index
from aion.cockpit.queries import list_day_rows
from aion.paths import (
    cockpit_index_file,
    daily_inspection_html_file,
    registration_xlsx_file,
)

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
_EXPORT_NAMES = {
    "daily_inspection.html": daily_inspection_html_file,
    "registration.xlsx": registration_xlsx_file,
}
_STATIC_ROOT = Path(__file__).resolve().parent / "static"
_STATIC_MIME = {
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/plain; charset=utf-8",
}
_SECTION_TITLES = ("今日健康环", "告警设备", "近 14 日趋势", "等级分布")


def ensure_index(root: Path) -> Path:
    """Rebuild the index when the sqlite file is missing. Startup only."""
    path = cockpit_index_file(root)
    if not path.is_file():
        rebuild_index(root, all_days=True)
    return path


def _json_for_script(payload: dict[str, Any]) -> str:
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c")


def _lvl_class(level: str) -> str:
    if level in {"P0", "P1", "P2", "P3"}:
        return f"lvl lvl-{level}"
    return "lvl lvl-fail"


def _export_link(day: str, kind: str, available: bool) -> str:
    day_esc = html.escape(day)
    if kind == "html":
        label = "导出日报"
        href = f"/export/{day_esc}/daily_inspection.html"
    else:
        label = "导出登记表"
        href = f"/export/{day_esc}/registration.xlsx"
    if available:
        return f'<a class="btn primary" href="{href}">{label}</a>'
    return f'<span class="btn muted">{label}</span>'


def render_page(payload: dict[str, Any]) -> str:
    day = str(payload.get("day") or "")
    day_esc = html.escape(day)
    sentence = html.escape(str(payload.get("health_sentence") or ""))
    exports = payload.get("exports") or {}
    alerts = list(payload.get("alerts") or [])
    if alerts:
        rows: list[str] = []
        for item in alerts:
            host = html.escape(str(item.get("hostname") or item.get("device_id") or ""))
            level = str(item.get("level") or "")
            summary = html.escape(str(item.get("summary") or ""))
            rows.append(
                "<tr>"
                f"<td>{host}</td>"
                f'<td class="{_lvl_class(level)}">{html.escape(level)}</td>'
                f'<td class="summary">{summary}</td>'
                "</tr>"
            )
        alert_body = (
            "<table><thead><tr><th>设备</th><th>等级</th><th>摘要</th></tr></thead>"
            "<tbody>"
            + "".join(rows)
            + "</tbody></table>"
        )
    else:
        alert_body = '<p class="empty">当日无 P0–P2</p>'

    sections = "".join(
        f"<section class='card'><h2>{title}</h2>"
        + (
            f'<div class="alerts">{alert_body}</div>'
            if title == "告警设备"
            else f'<div class="chart" id="{_chart_id(title)}"></div>'
        )
        + "</section>"
        for title in _SECTION_TITLES
    )
    data_json = _json_for_script(payload)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>AI-OM 驾驶舱 {day_esc}</title>
  <link rel="stylesheet" href="/static/css/cockpit.css">
</head>
<body>
  <div class="shell">
    <header class="topbar">
      <div class="brand">
        <div class="brand-row">
          <span class="mark" aria-hidden="true"></span>
          <h1>AI-OM 驾驶舱</h1>
        </div>
        <div class="meta">
          <form class="toolbar" method="get" action="/">
            <label>日期
              <input type="date" name="date" value="{day_esc}" required>
            </label>
            <button type="submit">查看</button>
          </form>
          <span class="health">{sentence}</span>
        </div>
      </div>
      <div class="exports">
        {_export_link(day, "html", bool(exports.get("html")))}
        {_export_link(day, "xlsx", bool(exports.get("xlsx")))}
        <a class="btn ghost" href="/history">历史导出</a>
      </div>
    </header>
    <div class="grid">
      {sections}
    </div>
  </div>
  <script type="application/json" id="day-data">{data_json}</script>
  <script src="/static/js/echarts.min.js"></script>
  <script src="/static/js/cockpit.js"></script>
</body>
</html>
"""


def _chart_id(title: str) -> str:
    return {
        "今日健康环": "chart-ring",
        "近 14 日趋势": "chart-trend",
        "等级分布": "chart-levels",
    }.get(title, "chart")


def render_history(rows: list[dict[str, Any]]) -> str:
    if not rows:
        body = '<p class="empty">尚无索引日期。</p>'
    else:
        lines: list[str] = []
        for item in rows:
            key = html.escape(str(item.get("day") or ""))
            if item.get("has_daily_inspection_html"):
                html_cell = (
                    f'<a href="/export/{key}/daily_inspection.html">'
                    "下载 HTML</a>"
                )
            else:
                html_cell = "无"
            if item.get("has_registration_xlsx"):
                xlsx_cell = (
                    f'<a href="/export/{key}/registration.xlsx" '
                    'download="registration.xlsx">下载 xlsx</a>'
                )
            else:
                xlsx_cell = "无"
            lines.append(
                f"<tr><td>{key}</td><td>{html_cell}</td><td>{xlsx_cell}</td></tr>"
            )
        body = (
            "<table><thead><tr><th>日期</th><th>日报 HTML</th><th>登记表 xlsx</th>"
            "</tr></thead><tbody>"
            + "".join(lines)
            + "</tbody></table>"
            + '<p class="empty">下载已有原文件，不重新生成。</p>'
        )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>历史导出 · AI-OM 驾驶舱</title>
  <link rel="stylesheet" href="/static/css/cockpit.css">
</head>
<body>
  <div class="page">
    <p><a href="/">返回驾驶舱</a></p>
    <h1>历史导出</h1>
    {body}
  </div>
</body>
</html>
"""


def _parse_port(value: str) -> int:
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid port {value!r}, expected 1-65535"
        ) from exc
    if port < 1 or port > 65535:
        raise argparse.ArgumentTypeError(
            f"Invalid port {value!r}, expected 1-65535"
        )
    return port


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="run_cockpit.py",
        description=(
            "Serve the local read-only cockpit at http://127.0.0.1:<port>. "
            "Does not call a model. Does not collect."
        ),
        epilog=(
            "Exit codes: 0 = server stopped; 2 = invalid arguments. "
            "Default bind 127.0.0.1:8765."
        ),
    )
    parser.add_argument(
        "--port",
        type=_parse_port,
        default=DEFAULT_PORT,
        help=f"TCP port (default: {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Project root containing data/ and reports/ (default: inferred)",
    )
    return parser


class CockpitHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler: type[BaseHTTPRequestHandler],
        *,
        root: Path,
    ) -> None:
        self.root = root
        super().__init__(server_address, handler)


class CockpitHandler(BaseHTTPRequestHandler):
    server: CockpitHTTPServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: object) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), format % args))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        try:
            if path in ("/", "/index.html"):
                self._serve_page(parse_qs(parsed.query))
                return
            if path == "/api/day":
                self._serve_api_day(parse_qs(parsed.query))
                return
            if path == "/history":
                self._serve_history()
                return
            if path.startswith("/static/"):
                self._serve_static(path)
                return
            if path.startswith("/export/"):
                self._serve_export(path)
                return
            self._send_error_page(404, "未找到")
        except (OSError, sqlite3.Error, ValueError):
            self._send_error_page(500, "读取失败")

    def _root(self) -> Path:
        return self.server.root

    def _selected_day(self, query: dict[str, list[str]]) -> date | None:
        raw_date = (query.get("date") or [""])[0].strip()
        if raw_date:
            try:
                return parse_iso_date(raw_date)
            except ValueError:
                return None
        return date.today()

    def _payload_for(self, selected: date) -> dict[str, Any]:
        conn = connect_index(cockpit_index_file(self._root()))
        try:
            return build_day_payload(conn, self._root(), selected.isoformat())
        finally:
            conn.close()

    def _serve_page(self, query: dict[str, list[str]]) -> None:
        selected = self._selected_day(query)
        if selected is None:
            self._send_error_page(400, "日期须为 YYYY-MM-DD")
            return
        body = render_page(self._payload_for(selected))
        self._send_bytes(200, "text/html; charset=utf-8", body.encode("utf-8"))

    def _serve_api_day(self, query: dict[str, list[str]]) -> None:
        selected = self._selected_day(query)
        if selected is None:
            self._send_error_page(400, "日期须为 YYYY-MM-DD")
            return
        payload = self._payload_for(selected)
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(200, "application/json; charset=utf-8", data)

    def _serve_history(self) -> None:
        conn = connect_index(cockpit_index_file(self._root()))
        try:
            rows = list_day_rows(conn)
        finally:
            conn.close()
        body = render_history(rows)
        self._send_bytes(200, "text/html; charset=utf-8", body.encode("utf-8"))

    def _serve_static(self, path: str) -> None:
        rel = path[len("/static/") :]
        target = _safe_static_file(rel)
        if target is None:
            self._send_error_page(404, "未找到")
            return
        data = target.read_bytes()
        suffix = target.suffix.lower()
        ctype = _STATIC_MIME.get(suffix)
        if ctype is None:
            guessed, _ = mimetypes.guess_type(target.name)
            ctype = guessed or "application/octet-stream"
        if target.name in {"LICENSE", "NOTICE"}:
            ctype = "text/plain; charset=utf-8"
        extra = None
        if suffix == ".woff2":
            extra = {"Cache-Control": "public, max-age=86400"}
        self._send_bytes(200, ctype, data, extra=extra)

    def _serve_export(self, path: str) -> None:
        parts = path.strip("/").split("/")
        # export / YYYY-MM-DD / filename
        if len(parts) != 3:
            self._send_error_page(404, "未找到")
            return
        _, day_text, name = parts
        if name not in _EXPORT_NAMES:
            self._send_error_page(404, "未找到")
            return
        try:
            day = parse_iso_date(day_text)
        except ValueError:
            self._send_error_page(404, "未找到")
            return
        locator = _EXPORT_NAMES[name]
        target = locator(day, self._root())
        reports_root = (self._root() / "reports").resolve()
        try:
            resolved = target.resolve()
        except OSError:
            self._send_error_page(404, "未找到")
            return
        try:
            resolved.relative_to(reports_root)
        except ValueError:
            self._send_error_page(404, "未找到")
            return
        if not resolved.is_file():
            self._send_error_page(404, "未找到")
            return
        data = resolved.read_bytes()
        ctype, _ = mimetypes.guess_type(name)
        if name.endswith(".xlsx"):
            ctype = (
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            )
        if not ctype:
            ctype = "application/octet-stream"
        extra = {
            "Content-Disposition": f'attachment; filename="{name}"',
        }
        if name.endswith(".html"):
            extra = {}
        self._send_bytes(200, ctype, data, extra=extra)

    def _send_bytes(
        self,
        code: int,
        content_type: str,
        data: bytes,
        extra: dict[str, str] | None = None,
    ) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if extra is None or "Cache-Control" not in extra:
            self.send_header("Cache-Control", "no-store")
        if extra:
            for key, value in extra.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def _send_error_page(self, code: int, message: str) -> None:
        body = (
            "<!DOCTYPE html><html lang='zh-CN'><meta charset='utf-8'>"
            f"<title>{code}</title><p>{html.escape(message)}</p></html>"
        ).encode("utf-8")
        self._send_bytes(code, "text/html; charset=utf-8", body)


def _safe_static_file(rel: str) -> Path | None:
    if not rel or rel.startswith("/") or "\\" in rel:
        return None
    parts = rel.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    root = _STATIC_ROOT.resolve()
    target = root.joinpath(*parts).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        return None
    if not target.is_file():
        return None
    return target


def make_server(root: Path, *, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> CockpitHTTPServer:
    ensure_index(root)
    return CockpitHTTPServer((host, port), CockpitHandler, root=root)


def serve_main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        if code in (0, 2):
            return int(code or 0)
        return 2

    root = args.root.resolve() if args.root is not None else PROJECT_ROOT
    if args.root is not None and not root.is_dir():
        print(f"[error] --root is not a directory: {root}", file=sys.stderr)
        return 2

    try:
        httpd = make_server(root, host=DEFAULT_HOST, port=args.port)
    except OSError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2

    host, port = httpd.server_address[:2]
    index_path = cockpit_index_file(root)
    print(f"[ok] cockpit http://{host}:{port}")
    print(f"[ok] index={index_path}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[ok] stopped")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(serve_main())
