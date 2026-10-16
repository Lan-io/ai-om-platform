# Analysis

Active contributors: LanPZ, Lan-io

## Purpose

The analysis package turns one day of collected files into a single `analysis.json` object. It reads `data/YYYY-MM-DD/`, the device inventory and a few neighbouring days. It applies fixed rules and writes a health score, a list of risks, a device roster and a trend block. It never opens an SSH session and never calls a model. The renderer in [the report system](../report.md) and the cockpit read the same object.

The package lives in `src/aion/analysis/`. Three callers use it: `src/aion/report/cli.py` (daily report), `src/aion/registration/assemble.py` (registration workbook) and `src/aion/cockpit/read_model.py` (cockpit index).

## Key abstractions

| Name | Where | Role |
| --- | --- | --- |
| `DaySnapshot` | `src/aion/analysis/load_day.py` | Output of `load_day`: inventory, two `ProfileBatch` objects, one `DeviceRecord` per device |
| `DeviceRecord` | `src/aion/analysis/load_day.py` | Normalized facts for one device (status, CPU, memory, alarms, NTP, backup) |
| `ProfileBatch` | `src/aion/analysis/load_day.py` | Counts and rows for the `basic` or `standard` profile, from a summary file or from per-device meta |
| `collect_risks` | `src/aion/analysis/risk_engine.py` | Turns one `DeviceRecord` into risk rows and alarm lines |
| `analyze_day` | `src/aion/analysis/risk_engine.py` | Builds the full `analysis.json` dict and calls the trend steps |
| `AlarmFinding` | `src/aion/analysis/alarm_text.py` | One parsed alarm or log line with kind, severity, deduction and operator text |
| `apply_day_trends` | `src/aion/analysis/day_trends.py` | Adds the `trend` block by comparing with yesterday's report |
| `apply_risk_age` | `src/aion/analysis/risk_age.py` | Adds age labels and the device-recorded time, or a clock warning |
| `apply_backup_continuity` | `src/aion/analysis/backup_continuity.py` | Compares today's `.cfg` with the previous backup day |

## How it works

```mermaid
flowchart LR
    D["data/YYYY-MM-DD/"] -->|"read JSON"| L["load_day"]
    I["docs/device-inventory.json"] -->|"roster, role, tags"| L
    B["backups/"] -->|".cfg files"| BC["backup_continuity"]
    L -->|"DeviceRecord list"| BC
    BC -->|"backup_status"| R["risk_engine.analyze_day"]
    R -->|"risks, score, roster"| T["day_trends"]
    P["reports/yesterday/analysis.json"] -->|"previous risks"| T
    T -->|"trend, consecutive_days"| A["risk_age"]
    A -->|"analysis.json"| O["renderer and cockpit"]
```

1. `load_day(day, root=..., program_root=...)` checks that the day directory exists. It raises `DayLoadError` if not (the CLI maps this to exit code 2). It loads the inventory, loads a `ProfileBatch` for each of `basic` and `standard`, and builds one `DeviceRecord` per id. See [day loading](day-loading.md).
2. `load_day` ends by calling `apply_backup_continuity`, so every record already carries `backup_status` when `analyze_day` starts. See [trends and backup](trends-and-backup.md).
3. `analyze_day(snapshot, generated_at=..., thresholds=...)` runs `collect_risks` on each device. Risks are sorted by severity, hostname and code. It then derives the health score, the risk level, the roster (`inspected`), counts, chart data, the backup summary sentence, recommendations and the top-10 CPU and memory lists. See [risk engine](risk-engine.md).
4. `apply_day_trends` reads `reports/<yesterday>/analysis.json` and writes `trend`. If that file is missing or unreadable it writes `trend.available = false` and carries on.
5. `apply_risk_age` runs last. It adds `clock_unreliable`, age labels and `device_recorded_time`, and sets the top-level `clock_unreliable_note`.

The top-level keys of the result are: `date`, `generated_at`, `inventory_total`, `inspected_count`, `profiles`, `health_score`, `risk_level`, `counts`, `risks`, `alarm_lines`, `inspected`, `charts`, `backup_summary`, `recommendations`, `top_cpu`, `top_memory`, then `trend` and `clock_unreliable_note` from the last two steps. Parse warnings are not part of `analyze_day`. The report CLI flattens them with `collect_parse_warnings(snapshot)`.

`risk_level` is the worst severity present: any P0 gives `CRITICAL`, then P1 `HIGH`, then P2 `MEDIUM`, otherwise `LOW`. The rule set is authoritative in `docs/reporting.md`. The code-level mapping is on the [risk engine page](risk-engine.md). For the user-facing meaning of each level see [risk detection](../../features/risk-detection.md).

## Integration points

- Input files follow the layout in [the data contract](../../primitives/data-contract.md). The section JSON files are written by [the parsers](../parsers/index.md).
- Output goes to [the report renderer](../report.md), which writes `reports/YYYY-MM-DD/analysis.json` and `daily_inspection.html`.
- Backup status feeds the roster and the backup sentence. The capture side is described in [config backup](../../features/config-backup.md).
- `src/aion/analysis/__init__.py` exports `load_day`, `analyze_day`, `DayLoadError`, `DaySnapshot`, `DeviceRecord`, `collect_parse_warnings` and the alarm helpers.

## Entry points for modification

- A new input file or field: add it to `DeviceRecord` and `_build_device` in `src/aion/analysis/load_day.py`.
- A new risk rule: add it in `collect_risks` in `src/aion/analysis/risk_engine.py`, with a `DEDUCTION_*` constant. Update `docs/reporting.md` in the same change.
- A new alarm type: add a kind to `classify_kind`, `_KIND_COPY` and `_KIND_SCORE` in `src/aion/analysis/alarm_text.py`.
- Tests: `tests/test_daily_report.py` covers the pipeline end to end.

## Key source files

| File | Lines | Purpose |
| --- | --- | --- |
| `src/aion/analysis/load_day.py` | 821 | Day directory to `DaySnapshot` |
| `src/aion/analysis/risk_engine.py` | 672 | Rules, score, roster, `analyze_day` |
| `src/aion/analysis/alarm_text.py` | 491 | Alarm line parsing, filters, operator text |
| `src/aion/analysis/day_trends.py` | 349 | Cross-day classification and resource deltas |
| `src/aion/analysis/risk_age.py` | 237 | Age labels and device clock handling |
| `src/aion/analysis/backup_continuity.py` | 257 | Backup status and change summary |
