# Report rendering

Active contributors: LanPZ, Lan-io

## Purpose

The report package turns one day of on-disk results into the formal daily deliverables: `reports/YYYY-MM-DD/analysis.json` and `reports/YYYY-MM-DD/daily_inspection.html`. It can also write `daily_inspection.md`, which is a debug copy only. It reads `data/YYYY-MM-DD/` and the device inventory. It never connects to a device and never calls a model.

The risk and health-score logic lives in the analysis package, not here. See [Analysis pipeline](analysis/index.md). The nightly sequence that runs the report is described in [Daily inspection workflow](../features/daily-inspection-workflow.md).

## Key abstractions

| Name | Where | Role |
| --- | --- | --- |
| `generate_daily_report` | `src/aion/report/cli.py` | Orchestrates `load_day`, `analyze_day`, file writes. Returns `ReportOutputs` (analysis, html, optional markdown paths). |
| `ReportError` | `src/aion/report/cli.py` | Raised when the day's data directory is missing. Maps to exit code 2. |
| `render_html` | `src/aion/report/renderer.py` | Fills defaults for missing keys, builds charts, renders the jinja2 template. |
| `render_markdown` | `src/aion/report/renderer.py` | Short debug markdown: batch table, risks, trend, recommendations, parse warnings. |
| `pie_svg`, `bar_svg` | `src/aion/report/renderer.py` | Inline SVG charts, no chart library. |
| `daily_report.html`, `styles.css` | `src/aion/report/templates/` | The single template and its stylesheet. The CSS is inlined into the HTML. |

## How it works

1. `main` loads settings, calls `enforce_license`, then `generate_daily_report`.
2. `generate_daily_report` resolves the data root (`--root`, else the resolved data root). It calls `load_day`. A `DayLoadError` becomes a `ReportError`.
3. Thresholds come from `get_thresholds` (see [Platform services](platform-services.md)). `analyze_day` produces the analysis dict. The CLI adds `parse_warnings` from `collect_parse_warnings`.
4. `write_json` writes `analysis.json` atomically. `render_html` output goes to `daily_inspection.html`. Markdown is written unless `--no-markdown` is set.

`render_html` is tolerant. It supplies empty defaults for `charts`, `inspected`, `backup_summary`, `parse_warnings`, `trend` and `clock_unreliable_note`. A missing `summary_*.json` or per-device JSON therefore degrades one section instead of failing the run.

### Report sections

The template `src/aion/report/templates/daily_report.html` renders these sections, in order. The Chinese headings are the real ones.

| Section heading | Content |
| --- | --- |
| Masthead (每日网络巡检报告) | Date, inventory total, generated time. KPIs: health score, risk level, basic success rate, standard success rate. |
| Summary cards | Counts: collection failures, devices with active alarms, high resource use, NTP unsynced. |
| 当日巡检成果 | Pie chart of outcomes, bar chart of risk count by severity, backup summary line. Counts only devices actually inspected that day. |
| 跨日趋势 | Compares with the previous day's `analysis.json`: new, continuing, resolved. CPU and memory change table. If no previous file exists, a note is shown and the report still renders. |
| 解析提示 | Only shown when there are parse warnings. P3, no score impact. |
| 巡检设备一览 | Inspected device table: hostname, management address, vendor and role, basic, standard, backup, conclusion. |
| 风险设备 | Risks ordered P0 to P3 with problem, impact, recommendation, a trend column and deduction. |
| 资源 TOP | Top CPU and memory tables. Only shown when data exists. |
| 网络健康 | Active alarms with the full alarm text and recorded time, then NTP unsynced devices. |
| 批次执行记录 | One row per profile: status, eligible, succeeded, failed, skipped, time window. |
| 运维建议 | Recommendation list. |

Tables name each device by hostname plus management address. The risk and trend tables carry both so an engineer can act without a lookup.

### Print layout

`src/aion/report/templates/styles.css` sets `@page { size: A4 portrait; }` and uses `print-color-adjust: exact` in the print media block. The footer tells the reader to print to PDF from a browser. There is no PDF library.

## Integration points

- Input: `data/YYYY-MM-DD/`, `docs/device-inventory.json`, previous day's `analysis.json` for trends.
- Output consumers: [Registration](registration.md) reads the day's `analysis.json`. The cockpit index also reads it.
- Writers use `write_json` from `src/aion/storage.py`.
- Exit codes: `0` formal files written (missing JSON sections degrade); `2` invalid arguments, `ConfigError` (including license failure), `ReportError` (no `data/YYYY-MM-DD`), or `OSError`.

CLI usage:

```text
python scripts/generate_daily_report.py [--date YYYY-MM-DD] [--root PATH] [--no-markdown]
```

## Entry points for modification

- New section or column: edit `src/aion/report/templates/daily_report.html`. Put derived values in `render_html`.
- Chart changes: `pie_svg` and `bar_svg` in `src/aion/report/renderer.py`.
- Print or visual style: `src/aion/report/templates/styles.css`.
- Risk wording, scoring, trend data: the analysis package, not the template.
- Do not call a model or collect from the report path. Keep `analysis.json` and the HTML as the formal outputs.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/report/cli.py` | Argument parsing, orchestration, exit codes. |
| `src/aion/report/renderer.py` | HTML and markdown rendering, SVG charts. |
| `src/aion/report/__init__.py` | Re-exports `main`. |
| `src/aion/report/templates/daily_report.html` | Report template. |
| `src/aion/report/templates/styles.css` | Screen and A4 print styles. |
| `scripts/generate_daily_report.py` | Thin command-line wrapper around `aion.report.main`. |
