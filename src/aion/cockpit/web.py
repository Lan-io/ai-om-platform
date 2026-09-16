"""Local read-only cockpit HTTP server (stdlib http.server).

Binds 127.0.0.1. Serves a single four-section page plus original
reports/ HTML and xlsx. Never returns raw/ or backup bodies.
Never SSH, never calls a model, never runs collect in a request.
"""

from __future__ import annotations

import argparse
import html
import mimetypes
import sqlite3
import sys
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from aion.config import PROJECT_ROOT
from aion.cockpit.index import connect_index, parse_iso_date, rebuild_index
from aion.cockpit.queries import (
    NetworkOverview,
    day_has_payload,
    list_day_rows,
    load_day,
    load_devices,
    load_overview,
)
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
_STYLES_CSS = (
    Path(__file__).resolve().parents[1] / "report" / "templates" / "styles.css"
)
_COCKPIT_CSS = """
.masthead .toolbar {
  margin-top: 12px;
}
.masthead .toolbar label {
  color: #e7e5e4;
  margin-right: 8px;
}
.masthead .toolbar input[type="date"],
.masthead .toolbar button {
  font-family: inherit;
  font-size: 13px;
}
.masthead .toolbar button {
  background: #f5f5f4;
  color: var(--header);
  border: 0;
  padding: 4px 10px;
  border-radius: 3px;
  font-weight: 650;
  cursor: pointer;
}
.status-ok { color: var(--ok); font-weight: 650; }
.status-fail { color: var(--critical); font-weight: 650; }
.empty {
  margin: 0;
  color: var(--muted);
}
"""


def ensure_index(root: Path) -> Path:
    """Rebuild the index when the sqlite file is missing. Startup only."""
    path = cockpit_index_file(root)
    if not path.is_file():
        rebuild_index(root, all_days=True)
    return path


def _fmt_count(value: Any) -> str:
    if value is None:
        return "—"
    return str(value)


def _fmt_flag(value: Any) -> str:
    return "有" if value else "无"


def _fmt_status(value: Any) -> str:
    text = "" if value is None else str(value).strip()
    if text == "ok":
        return '<span class="status-ok">成功</span>'
    if text == "fail":
        return '<span class="status-fail">失败</span>'
    if not text:
        return "—"
    return html.escape(text)


def _fmt_risk(value: Any) -> str:
    text = "" if value is None else str(value).strip().upper()
    if text in {"P0", "P1", "P2", "P3"}:
        return f'<span class="badge badge-{text}">{text}</span>'
    if not text:
        return "—"
    return html.escape(text)


def render_page(
    *,
    day: str,
    day_row: dict[str, Any] | None,
    devices: list[dict[str, Any]],
    overview: NetworkOverview,
    history_rows: list[dict[str, Any]],
    html_available: bool,
) -> str:
    missing = not day_has_payload(day_row)
    day_esc = html.escape(day)
    empty = '<p class="empty">无当日数据</p>'

    if missing:
        status_body = empty
        inspect_body = empty
    else:
        assert day_row is not None
        status_body = f"""
      <div class="cards" aria-label="basic 批次">
        <div class="card"><div class="label">basic eligible</div><div class="value">{html.escape(_fmt_count(day_row.get("basic_eligible")))}</div></div>
        <div class="card"><div class="label">basic attempted</div><div class="value">{html.escape(_fmt_count(day_row.get("basic_attempted")))}</div></div>
        <div class="card {'ok' if not day_row.get('basic_failed') else 'warn'}"><div class="label">basic succeeded</div><div class="value">{html.escape(_fmt_count(day_row.get("basic_succeeded")))}</div></div>
        <div class="card {'ok' if not day_row.get('basic_failed') else 'warn'}"><div class="label">basic failed</div><div class="value">{html.escape(_fmt_count(day_row.get("basic_failed")))}</div></div>
      </div>
      <div class="cards" aria-label="standard 批次">
        <div class="card"><div class="label">standard eligible</div><div class="value">{html.escape(_fmt_count(day_row.get("standard_eligible")))}</div></div>
        <div class="card"><div class="label">standard attempted</div><div class="value">{html.escape(_fmt_count(day_row.get("standard_attempted")))}</div></div>
        <div class="card {'ok' if not day_row.get('standard_failed') else 'warn'}"><div class="label">standard succeeded</div><div class="value">{html.escape(_fmt_count(day_row.get("standard_succeeded")))}</div></div>
        <div class="card {'ok' if not day_row.get('standard_failed') else 'warn'}"><div class="label">standard failed</div><div class="value">{html.escape(_fmt_count(day_row.get("standard_failed")))}</div></div>
      </div>
      <table>
        <thead><tr><th>产物</th><th>是否存在</th></tr></thead>
        <tbody>
          <tr><td>analysis.json</td><td>{html.escape(_fmt_flag(day_row.get("has_analysis_json")))}</td></tr>
          <tr><td>daily_inspection.html</td><td>{html.escape(_fmt_flag(day_row.get("has_daily_inspection_html")))}</td></tr>
          <tr><td>registration.xlsx</td><td>{html.escape(_fmt_flag(day_row.get("has_registration_xlsx")))}</td></tr>
        </tbody>
      </table>
"""
        if devices:
            rows_html = []
            for item in devices:
                device_id = html.escape(str(item.get("device_id") or ""))
                rows_html.append(
                    "<tr>"
                    f"<td>{device_id}</td>"
                    f"<td>{_fmt_status(item.get('basic_status'))}</td>"
                    f"<td>{_fmt_status(item.get('standard_status'))}</td>"
                    f"<td>{_fmt_risk(item.get('risk_level'))}</td>"
                    "</tr>"
                )
            device_table = (
                "<table><thead><tr>"
                "<th>id</th><th>basic</th><th>standard</th><th>风险</th>"
                "</tr></thead><tbody>"
                + "".join(rows_html)
                + "</tbody></table>"
            )
        else:
            device_table = '<p class="lead">当日无设备索引行。</p>'
        if html_available:
            report_link = (
                f'<p class="lead"><a href="/export/{day_esc}/daily_inspection.html">'
                "打开当日 daily_inspection.html</a></p>"
            )
        else:
            report_link = '<p class="lead">当日无 daily_inspection.html</p>'
        inspect_body = report_link + device_table

    ov_days = "、".join(html.escape(d) for d in overview.days) or "无"
    ov_rows = []
    for item in overview.day_rows:
        key = html.escape(str(item.get("day") or ""))
        fails = int(item.get("basic_failed") or 0) + int(
            item.get("standard_failed") or 0
        )
        ov_rows.append(
            f"<tr><td>{key}</td>"
            f"<td>{fails}</td>"
            f"<td>{html.escape(_fmt_flag(item.get('has_analysis_json')))}</td>"
            "</tr>"
        )
    ov_table = (
        "<table><thead><tr><th>日期</th><th>失败台次</th><th>analysis</th>"
        "</tr></thead><tbody>"
        + ("".join(ov_rows) or "<tr><td colspan='3'>无索引日</td></tr>")
        + "</tbody></table>"
    )
    network_body = f"""
      <p class="lead">索引近 {len(overview.days)} 日（{ov_days}）。不读 SNMP，不读 Zabbix。</p>
      <div class="cards" aria-label="近七日概况">
        <div class="card {'ok' if overview.fail_counts == 0 else 'warn'}"><div class="label">失败台次</div><div class="value">{overview.fail_counts}</div></div>
        <div class="card"><div class="label">有 analysis 的日数</div><div class="value">{overview.analysis_days}</div></div>
        <div class="card"><div class="label">P0 / P1</div><div class="value"><span class="badge badge-P0">{overview.p0}</span> <span class="badge badge-P1">{overview.p1}</span></div></div>
        <div class="card"><div class="label">P2 / P3</div><div class="value"><span class="badge badge-P2">{overview.p2}</span> <span class="badge badge-P3">{overview.p3}</span></div></div>
      </div>
      {ov_table}
"""

    hist_rows = []
    for item in history_rows:
        key = html.escape(str(item.get("day") or ""))
        if item.get("has_daily_inspection_html"):
            html_cell = (
                f'<a href="/export/{key}/daily_inspection.html" '
                'download="daily_inspection.html">下载 HTML</a>'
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
        hist_rows.append(
            f"<tr><td>{key}</td><td>{html_cell}</td><td>{xlsx_cell}</td></tr>"
        )
    if not hist_rows:
        history_body = '<p class="lead">尚无索引日期。</p>'
    else:
        history_body = (
            "<table><thead><tr><th>日期</th><th>日报 HTML</th><th>登记表 xlsx</th>"
            "</tr></thead><tbody>"
            + "".join(hist_rows)
            + "</tbody></table>"
            + '<p class="lead">下载已有原文件，不重新生成。</p>'
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>AI-OM 本机驾驶舱 {day_esc}</title>
  <link rel="stylesheet" href="/styles.css">
  <style>{_COCKPIT_CSS}</style>
</head>
<body>
  <div class="page">
    <header class="masthead">
      <p class="eyebrow">AI-OM-Platform · 只读 · 未调用模型</p>
      <h1>AI-OM 本机驾驶舱</h1>
      <p class="sub">日期 {day_esc} · 文件与 data/cockpit.sqlite 为真源/索引 · 本页只展示与导出</p>
      <form class="toolbar" method="get" action="/">
        <label>日期
          <input type="date" name="date" value="{day_esc}" required>
        </label>
        <button type="submit">查看</button>
      </form>
    </header>

    <section>
      <h2>系统运行状态</h2>
      {status_body}
    </section>

    <section>
      <h2>当日巡检</h2>
      {inspect_body}
    </section>

    <section>
      <h2>网络概况</h2>
      {network_body}
    </section>

    <section>
      <h2>历史与导出</h2>
      {history_body}
    </section>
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
            if path == "/styles.css":
                self._serve_styles()
                return
            if path.startswith("/export/"):
                self._serve_export(path)
                return
            self._send_error_page(404, "未找到")
        except (OSError, sqlite3.Error, ValueError):
            self._send_error_page(500, "读取失败")

    def _root(self) -> Path:
        return self.server.root

    def _serve_styles(self) -> None:
        if not _STYLES_CSS.is_file():
            self._send_error_page(404, "未找到")
            return
        data = _STYLES_CSS.read_bytes()
        self._send_bytes(200, "text/css; charset=utf-8", data)

    def _serve_page(self, query: dict[str, list[str]]) -> None:
        raw_date = (query.get("date") or [""])[0].strip()
        if raw_date:
            try:
                selected = parse_iso_date(raw_date)
            except ValueError:
                self._send_error_page(400, "日期须为 YYYY-MM-DD")
                return
        else:
            selected = date.today()
        day = selected.isoformat()
        conn = connect_index(cockpit_index_file(self._root()))
        try:
            day_row = load_day(conn, day)
            devices = load_devices(conn, day) if day_has_payload(day_row) else []
            overview = load_overview(conn, limit=7)
            history_rows = list_day_rows(conn)
        finally:
            conn.close()
        html_path = daily_inspection_html_file(selected, self._root())
        body = render_page(
            day=day,
            day_row=day_row,
            devices=devices,
            overview=overview,
            history_rows=history_rows,
            html_available=html_path.is_file(),
        )
        self._send_bytes(200, "text/html; charset=utf-8", body.encode("utf-8"))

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
