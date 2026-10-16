# Data retention and cleanup

Active contributors: LanPZ, Lan-io

## Purpose

The collection machine keeps day directories for a limited number of days, then deletes them. The policy counts days. It is not a grandfather-father-son scheme, and monthly backup snapshots are not implemented. Cleanup is pure Python, collects nothing and calls no model.

## Key abstractions

| Term | Meaning |
| --- | --- |
| Retention config | `retention:` in `config/settings.yaml` (keys `raw_days`, `data_days`, `backups_days`, `logs_days`, `reports_days`). Defaults are in `config/settings.example.yaml` and in code. |
| Date ref | The reference day, from `--date-ref` or today. Age is `date_ref - item date`. |
| Expired | Age is at least the retain days for that tree. |
| Protected day | The date-ref day and any later date. Never deleted, even with a retain value of 0. |

Default windows: `raw/` 30 days, `data/` 90, `backups/` 180, `logs/` 90, `reports/` 365.

## How it works

`src/aion/cleanup.py` walks each tree under the data root.

- For `raw/`, `data/`, `backups/` and `reports/`, it considers only child directories named `YYYY-MM-DD`.
- For `logs/`, it considers files whose names contain a `YYYY-MM-DD` stamp (and date-named directories, if any).
- It never touches `.gitkeep` or anything without a date in its name.
- Retention values must be non-negative integers. Anything else is a config error and the command exits with 2, as does a bad `--date-ref`.
- `--dry-run` prints `[dry-run]` lines for what would go and deletes nothing. A real run prints `[delete]` lines and a `[summary]` line. Exit 0 means success, including dry-run.

Without `--root`, the target is the data root resolved from settings, so a separated data root is respected (the repo root when none is set). With `--root`, that tree is used, with `config/settings.yaml` under it if present, otherwise the code defaults.

`scripts/run_cleanup.ps1` is the weekly wrapper for the Sunday 05:00 task `AI-OM-cleanup-weekly`. It runs a real delete, not a dry-run, and logs to `logs/cleanup-YYYY-MM-DD.log`. It should not be slotted into a manual catch-up of the nightly chain. See [Scheduling and day batches](scheduling.md).

Preview first:

```text
python scripts/cleanup_old_data.py --dry-run
python scripts/cleanup_old_data.py --date-ref YYYY-MM-DD --dry-run
```

## Integration points

- Data root and layout: [Daily inspection workflow](daily-inspection-workflow.md) and `docs/conventions.md`.
- Task registration: [Deployment](../deployment.md).
- Because `data/` is kept 90 days and `raw/` 30, rebuilding an old report from disk only works while its `data/` day still exists.

## Entry points for modification

- Change windows: edit `retention:` in `config/settings.yaml`, not the code defaults.
- Change what counts as a candidate: `iter_candidates` in `src/aion/cleanup.py`. Keep the protected-day rule.
- Tests belong with the existing cleanup tests, run with the project's pytest setup.

## Key source files

| Path | Role |
| --- | --- |
| `src/aion/cleanup.py` | Retention logic, CLI parser, `main`. |
| `scripts/cleanup_old_data.py` | Command-line entry. |
| `scripts/run_cleanup.ps1` | Weekly task wrapper. |
| `docs/ops-windows-cleanup-schedule.md` | Registration and troubleshooting. |
| `config/settings.example.yaml` | Default `retention:` values. |
