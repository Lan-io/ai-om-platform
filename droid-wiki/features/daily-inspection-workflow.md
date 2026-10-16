# Daily inspection workflow

Active contributors: LanPZ, Lan-io

## Purpose

Every night the collection machine inspects all 22 devices read-only, writes the results to disk, and builds a report, a registration sheet and a cockpit index from those files. In the morning the operator reads finished artifacts. No model runs at any step, and nothing is pushed to a server. The disk is the source of truth.

## Key abstractions

| Term | Meaning |
| --- | --- |
| Day batch | One scheduled run of a profile (`basic` or `standard`) over every device in `docs/device-inventory.json`. |
| Date directory | `YYYY-MM-DD/` under `raw/`, `data/`, `backups/` and `reports/`. Layout rules live in `docs/conventions.md`. |
| `summary_basic.json` / `summary_standard.json` | Per-profile batch truth in `data/YYYY-MM-DD/`. `summary.json` is only a compatibility copy of the last batch. |
| `analysis.json` | Structured report output in `reports/YYYY-MM-DD/`. |
| Batch incomplete | A profile has `meta_<profile>.json` for the day but no summary. The batch was interrupted. |
| Not collected | Neither summary nor meta exists for the profile. Counts stay empty. |

## How it works

```mermaid
flowchart LR
    A["02:30 basic-daily"] --> B["03:30 standard-daily"]
    B --> C["04:00 report-daily"]
    C --> D["04:15 registration-daily"]
    D --> E["rebuild_cockpit_index.py"]
    E --> F["Morning read"]
    A -. writes .-> R["raw/ and data/"]
    B -. writes .-> R
    C -. writes .-> P["reports/ html + analysis.json"]
    D -. writes .-> X["registration.xlsx"]
    E -. writes .-> S["data/cockpit.sqlite"]
    G["Sunday 05:00 cleanup"] -.-> R
```

The steps run in order, and each one needs the one before it.

1. **Basic collection (02:30).** `scripts/run_basic_all.ps1` runs `scripts/collect.py --profile basic --all`. It writes raw output under `raw/`, structured JSON and `summary_basic.json` under `data/`, and configuration files under `backups/`.
2. **Standard collection (03:30).** `scripts/run_standard_all.ps1` runs the same entry point with the standard profile and writes `summary_standard.json`.
3. **Daily report (04:00).** `scripts/run_report_daily.ps1` reads only the files already on disk and writes `reports/YYYY-MM-DD/analysis.json` and `daily_inspection.html`. It passes `--no-markdown`, so the debug `.md` copy is skipped. If `data/YYYY-MM-DD/` does not exist, it exits with code 2.
4. **Registration and index (04:15).** `scripts/run_registration_daily.ps1` runs `scripts/generate_registration.py` for `registration.xlsx`, then `scripts/rebuild_cockpit_index.py`. A registration failure (exit 1) still rebuilds the index. Exit 2 means a bad argument or config, and the rebuild is skipped.
5. **Cleanup (Sunday 05:00, optional).** See [Data retention and cleanup](data-retention.md).

### Today-only collection (LAN-127)

`collect.py` has no way to write a past or future date. Without `--date`, the collection day is the machine's date today. A `--date` that is not today is rejected with exit code 2 before any device connection. This stops the platform from labeling today's device state with an old date.

To rebuild the report for a day whose data is already on disk, use `scripts/generate_daily_report.py --date YYYY-MM-DD`. That reads files. It does not collect again. Never recollect past dates to fill a gap.

### What the operator reads

- `reports/YYYY-MM-DD/daily_inspection.html` is the formal report.
- `reports/YYYY-MM-DD/registration.xlsx` is the registration sheet.
- The cockpit overview, started by hand, shows the same day from `data/cockpit.sqlite`. See [Cockpit workbench](cockpit-workbench.md).

### Failure visibility

- A device that failed collection appears as a P0 `collect_fail` row, and the cockpit marks it `collect_failed`. The summary records `failed`, `skipped` and the per-device message.
- A profile with meta but no summary is shown as "batch incomplete" (source `meta`) in the HTML device list. It is not shown as "not collected".
- A profile with neither file is "not collected", with dashes for counts.
- Exit codes: collect returns 0 (all good), 1 (at least one device failed) or 2 (bad argument, inventory, or non-today `--date`). The scheduler's `LastTaskResult` equals the wrapper exit code. Risk levels are defined in [Risk detection](risk-detection.md).

Each run also leaves a log in the data root `logs/`: `basic-all-`, `standard-all-`, `report-daily-` and `registration-` plus the date. A log with a `start` line but no body or `exit=` points at the stderr problem described in [Scheduling and day batches](scheduling.md).

## Integration points

- Collection engine: [Collection](../systems/collection.md).
- Scheduling and wrappers: [Scheduling and day batches](scheduling.md); installation in [Deployment](../deployment.md).
- Known scheduler traps: [Pitfalls](../background/pitfalls.md).

## Entry points for modification

- Change what is collected: profile command tables in `src/aion/profiles/` (basic is frozen, per `docs/profiles.md`).
- Change report content or risk rules: `src/aion/analysis/` and `src/aion/report/`, with `docs/reporting.md`.
- Change chain order or times: the runbooks `docs/ops-windows-*-schedule.md` and the task registration, not the Python code.

## Key source files

| Path | Role |
| --- | --- |
| `scripts/collect.py` | Collection CLI, today-only rule. |
| `scripts/run_basic_all.ps1` | Basic nightly wrapper. |
| `scripts/run_standard_all.ps1` | Standard nightly wrapper. |
| `scripts/run_report_daily.ps1` | Report wrapper. |
| `scripts/run_registration_daily.ps1` | Registration wrapper, ends with index rebuild. |
| `scripts/generate_daily_report.py` | Report generation, supports `--date`. |
| `scripts/generate_registration.py` | Registration sheet generation. |
| `scripts/rebuild_cockpit_index.py` | Cockpit SQLite index rebuild. |
| `docs/conventions.md` | CLI and directory layout. |
| `docs/reporting.md` | Report and risk rules. |
