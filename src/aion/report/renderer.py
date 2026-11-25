"""Render analysis.json to standalone HTML (formal) and optional Markdown (debug)."""

from __future__ import annotations

import html
import math
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

_TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
_ROLE_LABELS = {
    "core": "核心",
    "aggregation": "汇聚",
    "border": "边界",
    "access": "接入",
}
_LEVEL_LABELS = {
    "CRITICAL": "紧急",
    "HIGH": "高",
    "MEDIUM": "中",
    "LOW": "低",
}


def role_label(role: Any) -> str:
    key = str(role or "").strip().lower()
    return _ROLE_LABELS.get(key, str(role or "—") or "—")


def _rate(profile: dict[str, Any]) -> dict[str, Any]:
    if not profile.get("present") and not profile.get("incomplete"):
        return {
            "rate_text": "—",
            "detail": "无该批次",
            "status": "未采集",
            "eligible": "—",
            "succeeded": "—",
            "failed": "—",
            "skipped": "—",
            "window": "—",
        }
    eligible = int(profile.get("eligible") or 0)
    succeeded = int(profile.get("succeeded") or 0)
    failed = int(profile.get("failed") or 0)
    skipped = int(profile.get("skipped") or 0)
    if eligible > 0:
        rate_text = f"{succeeded / eligible * 100:.0f}%"
    else:
        rate_text = "—"
    started = profile.get("started_at") or "—"
    finished = profile.get("finished_at") or "—"
    if profile.get("present"):
        source = profile.get("source") or ""
        detail = f"{succeeded}/{eligible}"
        if source:
            detail = f"{detail} · {source}"
        status = "已采集"
    else:
        detail = f"{succeeded}/{eligible} · 汇总未写出" if eligible > 0 else "汇总未写出"
        status = "批次未完成"
    return {
        "rate_text": rate_text,
        "detail": detail,
        "status": status,
        "eligible": eligible,
        "succeeded": succeeded,
        "failed": failed,
        "skipped": skipped,
        "window": f"{started} ~ {finished}",
    }


_PIE_COLORS = {
    "ok": "#166534",
    "fail": "#9f1239",
    "alarm": "#c2410c",
    "other": "#1d4ed8",
    "parse_warning": "#a16207",
}
_BAR_COLORS = {
    "P0": "#9f1239",
    "P1": "#c2410c",
    "P2": "#b45309",
    "P3": "#1d4ed8",
}


def _groups(analysis: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    risks = list(analysis.get("risks") or [])
    alarm_lines = list(analysis.get("alarm_lines") or [])
    if not alarm_lines:
        alarm_lines = [
            r for r in risks if str(r.get("code") or "").startswith("alarm_")
        ]
    return {
        "alarms": alarm_lines,
        "ntp": [r for r in risks if r.get("code") == "ntp_unsync"],
        "backup": [r for r in risks if r.get("code") == "backup_missing"],
    }


def _polar(cx: float, cy: float, radius: float, angle: float) -> tuple[float, float]:
    return (
        cx + radius * math.cos(angle),
        cy + radius * math.sin(angle),
    )


def pie_svg(slices: list[dict[str, Any]], *, size: int = 168) -> str:
    """Inline SVG pie. Empty series → one muted disk so the chart still exists."""
    cx = cy = size / 2
    radius = size * 0.38
    usable = [s for s in slices if int(s.get("value") or 0) > 0]
    total = sum(int(s.get("value") or 0) for s in usable)
    parts = [
        f'<svg class="chart-svg chart-pie" viewBox="0 0 {size} {size}" '
        f'width="{size}" height="{size}" role="img" aria-label="巡检结果构成">'
    ]
    if total <= 0:
        parts.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius:.1f}" fill="#d6d3d1"/>'
        )
        parts.append("</svg>")
        return "".join(parts)
    if len(usable) == 1:
        key = str(usable[0].get("key") or "")
        color = _PIE_COLORS.get(key, "#57534e")
        parts.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius:.1f}" fill="{color}"/>'
        )
        parts.append("</svg>")
        return "".join(parts)
    angle = -math.pi / 2
    for item in usable:
        value = int(item.get("value") or 0)
        sweep = value / total * 2 * math.pi
        start = angle
        end = angle + sweep
        x1, y1 = _polar(cx, cy, radius, start)
        x2, y2 = _polar(cx, cy, radius, end)
        large = 1 if sweep > math.pi else 0
        color = _PIE_COLORS.get(str(item.get("key") or ""), "#57534e")
        parts.append(
            f'<path d="M {cx:.2f} {cy:.2f} L {x1:.2f} {y1:.2f} '
            f'A {radius:.2f} {radius:.2f} 0 {large} 1 {x2:.2f} {y2:.2f} Z" '
            f'fill="{color}"/>'
        )
        angle = end
    parts.append("</svg>")
    return "".join(parts)


def bar_svg(bars: list[dict[str, Any]], *, width: int = 280, height: int = 168) -> str:
    """Inline SVG bar chart of P0–P3 counts."""
    pad_l, pad_r, pad_t, pad_b = 28, 8, 12, 28
    inner_w = width - pad_l - pad_r
    inner_h = height - pad_t - pad_b
    values = [int(b.get("value") or 0) for b in bars]
    peak = max(values) if values else 0
    peak = max(peak, 1)
    n = max(len(bars), 1)
    gap = 12
    bar_w = max(12.0, (inner_w - gap * (n - 1)) / n)
    parts = [
        f'<svg class="chart-svg chart-bar" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="风险等级条数">'
        f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t + inner_h}" '
        f'stroke="#a8a29e" stroke-width="1"/>'
        f'<line x1="{pad_l}" y1="{pad_t + inner_h}" x2="{width - pad_r}" '
        f'y2="{pad_t + inner_h}" stroke="#a8a29e" stroke-width="1"/>'
    ]
    for idx, item in enumerate(bars):
        value = int(item.get("value") or 0)
        h = inner_h * (value / peak)
        x = pad_l + idx * (bar_w + gap)
        y = pad_t + inner_h - h
        color = _BAR_COLORS.get(str(item.get("key") or ""), "#57534e")
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" '
            f'fill="{color}"/>'
        )
        parts.append(
            f'<text x="{x + bar_w / 2:.1f}" y="{y - 4:.1f}" text-anchor="middle" '
            f'class="chart-num">{value}</text>'
        )
        parts.append(
            f'<text x="{x + bar_w / 2:.1f}" y="{pad_t + inner_h + 14:.1f}" '
            f'text-anchor="middle" class="chart-axis">'
            f'{html.escape(str(item.get("label") or ""))}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _healthy(analysis: dict[str, Any]) -> dict[str, str]:
    """健康设备率 KPI text (LAN-159). Rate is a floored percent of inspected devices."""
    rate = analysis.get("healthy_rate")
    healthy = analysis.get("healthy_devices")
    inspected = analysis.get("inspected_count")
    rate_text = f"{rate}%" if isinstance(rate, int) and not isinstance(rate, bool) else "—"
    if isinstance(healthy, int) and isinstance(inspected, int) and inspected > 0:
        detail = f"{healthy}/{inspected} 台无 P0–P2 风险"
    else:
        detail = "当日无已巡检设备"
    return {"rate_text": rate_text, "detail": detail}


def _env() -> Environment:
    env = Environment(
        loader=FileSystemLoader(str(_TEMPLATE_DIR)),
        autoescape=select_autoescape(["html"]),
    )
    env.globals["role_label"] = role_label
    return env


def render_html(analysis: dict[str, Any]) -> str:
    styles = (_TEMPLATE_DIR / "styles.css").read_text(encoding="utf-8")
    profiles_raw = analysis.get("profiles") or {}
    profiles = {
        "basic": _rate(profiles_raw.get("basic") or {}),
        "standard": _rate(profiles_raw.get("standard") or {}),
    }
    if not analysis.get("charts"):
        analysis = dict(analysis)
        analysis["charts"] = {"outcome": [], "severity": []}
    analysis.setdefault("inspected", [])
    analysis.setdefault("backup_summary", "")
    analysis.setdefault("parse_warnings", [])
    analysis.setdefault("trend", {"available": False, "new": [], "continuing": [], "resolved": [], "counts": {}, "resources": []})
    analysis.setdefault("clock_unreliable_note", None)
    charts = analysis.get("charts") or {}
    html = _env().get_template("daily_report.html").render(
        analysis=analysis,
        styles=styles,
        profiles=profiles,
        healthy=_healthy(analysis),
        groups=_groups(analysis),
        pie_svg=pie_svg(list(charts.get("outcome") or [])),
        bar_svg=bar_svg(list(charts.get("severity") or [])),
        risk_level_label=_LEVEL_LABELS.get(
            str(analysis.get("risk_level") or ""), analysis.get("risk_level") or ""
        ),
    )
    if not html.endswith("\n"):
        html += "\n"
    return html


def _md_cell(value: Any) -> str:
    return str(value if value is not None else "").replace("|", "\\|").replace("\n", " ")


def _md_table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    lines = [
        "| " + " | ".join(_md_cell(h) for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_md_cell(v) for v in row) + " |")
    return lines


def render_markdown(analysis: dict[str, Any]) -> str:
    """Debug markdown. Hostname / IP first; not the formal deliverable."""
    date = analysis.get("date") or ""
    healthy = _healthy(analysis)
    lines = [
        f"# 每日巡检报告（调试） {date}",
        "",
        f"- 生成时间：{analysis.get('generated_at')}",
        f"- 健康设备率：{healthy['rate_text']}（{healthy['detail']}）"
        f"　风险等级：{analysis.get('risk_level')}",
        f"- 清单设备：{analysis.get('inventory_total')}",
        "",
        "> 正式交付是 `daily_inspection.html` 与 `analysis.json`。本文件仅供调试。",
        "",
        "## 批次",
        "",
    ]
    profiles = analysis.get("profiles") or {}
    batch_rows: list[list[Any]] = []
    for name in ("basic", "standard"):
        row = _rate(profiles.get(name) or {})
        batch_rows.append(
            [
                name,
                row["status"],
                row["eligible"],
                row["succeeded"],
                row["failed"],
                row["skipped"],
                row["window"],
            ]
        )
    lines.extend(
        _md_table(
            ["profile", "状态", "应采", "成功", "失败", "跳过", "时间"],
            batch_rows,
        )
    )
    lines.extend(["", "## 风险", ""])
    risks = list(analysis.get("risks") or [])
    if not risks:
        lines.append("无风险项。")
    else:
        lines.extend(
            _md_table(
                ["等级", "主机名", "管理地址", "角色", "问题", "建议"],
                [
                    [
                        r.get("severity"),
                        r.get("hostname"),
                        r.get("management_ip"),
                        role_label(r.get("role")),
                        r.get("problem"),
                        r.get("recommendation"),
                    ]
                    for r in risks
                ],
            )
        )
    trend = analysis.get("trend") or {}
    lines.extend(["", "## 跨日趋势", ""])
    if not trend.get("available"):
        lines.append("无昨日 analysis.json，本日不做趋势对比。")
    else:
        counts = trend.get("counts") or {}
        lines.append(
            f"- 对比 {trend.get('previous_date')}：新增 {counts.get('new', 0)}，"
            f"历史未恢复 {counts.get('continuing', 0)}，今日消失 {counts.get('resolved', 0)}"
        )
        for label, key in (("新增", "new"), ("历史未恢复", "continuing"), ("今日消失", "resolved")):
            for row in trend.get(key) or []:
                port = f" {row.get('port')}" if row.get("port") else ""
                days = row.get("consecutive_days")
                days_text = f" 连续 {days} 天" if days else ""
                lines.append(
                    f"- {label}{days_text} {row.get('hostname')}{port}：{row.get('problem')}"
                )
        for row in trend.get("resources") or []:
            cpu_d = row.get("cpu_delta")
            mem_d = row.get("memory_delta")
            parts: list[str] = []
            if cpu_d is not None:
                parts.append(f"CPU {cpu_d:+g}pp")
            if mem_d is not None:
                parts.append(f"内存 {mem_d:+g}pp")
            if parts:
                lines.append(f"- 资源 {row.get('hostname')}：{'，'.join(parts)}")
    lines.extend(["", "## 运维建议", ""])
    for item in analysis.get("recommendations") or []:
        lines.append(f"- {item}")
    warnings = list(analysis.get("parse_warnings") or [])
    if warnings:
        lines.extend(["", "## 解析提示（P3，不扣分）", ""])
        for row in warnings:
            host = row.get("hostname") or row.get("file") or ""
            msg = row.get("message") or ""
            lines.append(f"- {host} {msg}".strip())
    lines.extend(
        [
            "",
            "## 说明",
            "",
            "- 数据来自本地 JSON。",
            "- 本报告由脚本生成，未调用模型。",
            "- © 青岛市教育装备与信息技术中心　网络运维团队　开发建设及维护　联系电话：18678958207",
            "",
        ]
    )
    return "\n".join(lines)
