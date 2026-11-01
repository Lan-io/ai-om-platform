# Analysis

## Purpose

`src/aion/analysis/` turns one day of collected files into a single `analysis.json` object: health score, risk rows, device roster, charts and a cross-day trend block. It reads `data/YYYY-MM-DD/`, `backups/`, the inventory and yesterday's `analysis.json`. It never opens SSH and never calls a model. Two callers run it: the report CLI (writes the file) and the registration CLI (in memory, only when the day's `analysis.json` is missing). The cockpit reads the written file, not this package.

## Pipeline

```mermaid
flowchart LR
    D["data/YYYY-MM-DD/"] --> L["load_day"]
    I["device-inventory.json"] --> L
    B["backups/*/id.cfg"] --> BC["apply_backup_continuity"]
    L --> BC
    BC -->|"DaySnapshot"| R["analyze_day<br/>collect_risks per device"]
    R --> T["apply_day_trends"]
    P["reports/yesterday/analysis.json"] --> T
    T --> A["apply_risk_age"]
    A --> O["analysis dict<br/>+ parse_warnings"]
```

| Step | Module | Adds |
| --- | --- | --- |
| 1. Load | `load_day.py` | `DaySnapshot`: inventory, `basic`/`standard` `ProfileBatch`, one `DeviceRecord` per device, parse warnings. Missing day directory raises `DayLoadError` (CLI exit 2). [Day loading](day-loading.md) |
| 2. Backup status | `backup_continuity.py` | `backup_status` per record, comparing today's `.cfg` with the newest earlier one. [Trends, age and backup](trends.md) |
| 3. Score | `risk_engine.py`, `alarm_text.py` | Risk rows, `healthy_devices` / `healthy_rate`, `risk_level`, roster (`inspected`, with `device_score`), counts, charts, top CPU/memory, recommendations. [Risk engine](risk-engine.md) |
| 4. Trend | `day_trends.py` | `trend` (new / continuing / resolved), `consecutive_days`, CPU and memory deltas |
| 5. Age | `risk_age.py` | Age labels, `device_recorded_time`, `clock_unreliable` flags and note |

The report CLI then adds `parse_warnings` from `collect_parse_warnings(snapshot)` and writes the file. Rules are authoritative in `docs/reporting.md`; user-facing summary: [Risk detection](../../features/risk-detection.md).

## Design rules

- **Honest gaps.** A missing or damaged input is a parse warning or an "incomplete" batch, never a healthy empty value.
- **Parse warnings never score.** They set `outcome = parse_warning` only when the device has no risk.
- **Age from the report chain.** Device clocks never decide trend or age; an unsynced device only hides its device-recorded time.
- **Backup changes are visible, not scored.** Only `backup_missing` deducts.

## Entry points for modification

- New input field: `DeviceRecord` and `_build_device` in `load_day.py`, then use it in `collect_risks`.
- New risk rule: `collect_risks` with a `DEDUCTION_*` constant, plus `docs/reporting.md` in the same change.
- New alarm kind: `classify_kind`, `_KIND_COPY`, `_KIND_SCORE` in `alarm_text.py`.
- Tests: `tests/test_daily_report.py` (end to end), `tests/test_lan123_regression.py`, `tests/test_lan125_regression.py`, `tests/test_lan146_regression.py`, `tests/test_thresholds.py`.

## Key source files

| File | Lines | Role |
| --- | ---: | --- |
| `load_day.py` | 1,002 | Day directory to `DaySnapshot`, section warnings |
| `risk_engine.py` | 696 | Rules, score, roster, `analyze_day` |
| `alarm_text.py` | 558 | Alarm/log line parsing, filters, merge, operator text |
| `day_trends.py` | 396 | Cross-day classification and deltas |
| `backup_continuity.py` | 264 | Backup normalization and status |
| `risk_age.py` | 236 | Age labels, device clock handling |
