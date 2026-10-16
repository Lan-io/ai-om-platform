# Platform services

Active contributors: LanPZ, Lan-io

## Purpose

A handful of small modules under `src/aion/` are shared by every command-line entry point: settings, inventory, license, path helpers, thresholds, storage and retention cleanup. None of them touch devices or call a model. This page describes what each does and where its failures surface. Key-by-key settings detail is in [Configuration reference](../reference/configuration.md).

## Key abstractions

| Name | Where | Role |
| --- | --- | --- |
| `load_settings`, `ConfigError` | `src/aion/config.py` | Loads `config/settings.yaml` over built-in defaults, validates types. |
| `resolve_data_root` | `src/aion/config.py` | Picks the data root. |
| `load_inventory`, `get_device`, `InventoryError` | `src/aion/inventory.py` | Reads and validates `docs/device-inventory.json`. |
| `enforce_license`, `evaluate_license` | `src/aion/license.py` | Offline expiry check. |
| `Thresholds`, `get_thresholds` | `src/aion/thresholds.py` | CPU, memory and temperature limits. |
| path helpers | `src/aion/paths.py` | Date-first directory and file locations. |
| `write_raw`, `write_json` | `src/aion/storage.py` | Atomic file writes. |
| `run_cleanup`, `resolve_retention` | `src/aion/cleanup.py` | Retention deletion. |

## How it works

### Settings

`load_settings` merges the YAML file onto `_default_settings()`, one level deep. With no explicit path it reads `config/settings.yaml` under the program root, and returns defaults if that file is absent. An explicit path that does not exist raises `ConfigError`. Invalid YAML, bad UTF-8 and a non-mapping root also raise it.

`_validate_settings` checks types strictly: SSH timing keys must be numbers (`max_retries` and `max_more_pages` integers), `allow_legacy_algorithms` a boolean, retention values non-negative integers, `paths.inventory` a non-empty string, `paths.data_root` a string, `license.required` a boolean. Booleans are rejected where numbers are expected. Failure raises `ConfigError`, which every CLI prints as `[error] ...` and exits with code 2. Validation also normalizes `thresholds` through `get_thresholds`.

### Data root

`resolve_data_root` lives in `src/aion/config.py`; `src/aion/paths.py` imports it. Precedence:

1. Non-empty `AION_DATA_ROOT` environment variable.
2. Non-empty `paths.data_root` in settings.
3. The program root (repository root).

Relative values are resolved against the program root. `src/aion/paths.py` uses the resolved root as the default for every helper (`data_day_dir`, `raw_device_dir`, `backups_device_file`, `daily_analysis_file`, `daily_inspection_html_file`, `registration_xlsx_file`, `cockpit_index_file` and others). The license file always stays under the program root, never the data root. Background: [Licensing and data root](../features/licensing-and-data-root.md).

### Inventory

`load_inventory` requires a JSON array of objects. Each needs an `id` matching letters, digits, underscore or hyphen, which blocks path traversal. Duplicate ids are rejected. Errors raise `InventoryError` (exit 2). `get_device` additionally refuses disabled devices, checks `management_ip`, `username`, `vendor`, `ssh_port`, `ssh_key`, and validates the port range. `resolve_device_ssh_key` accepts a bare filename only and maps it to `~/.ssh/<name>`.

### License

`enforce_license` raises `ConfigError` when `evaluate_license` denies. The file is `config/license.json` with `issued_to` and `expires` (`YYYY-MM-DD`), plus an optional string `note`. Rules:

- No file and `license.required=false` (the default): allowed.
- No file and `required=true`: denied.
- File present: always checked for structure and expiry, even when not required. Invalid or expired means exit 2.
- A license expiring today is still valid; the comparison is against the local date.

The report and registration commands call it before doing any work.

### Thresholds

`get_thresholds` returns a frozen `Thresholds`. Defaults: CPU P3 80, CPU P2 90, memory P3 80, memory P2 90, temperature abnormal 70. A `thresholds` mapping in settings overrides single keys. Values must be non-negative numbers. Report and registration both use it, so they agree. See [Report rendering](report.md) and [Registration](registration.md).

### Storage

`write_raw` and `write_json` write to a temp file in the same directory, fsync, then `os.replace`. A killed process cannot leave a truncated file for the report to read.

### Retention cleanup

`src/aion/cleanup.py` deletes expired day directories under `raw/`, `data/`, `backups/` and `reports/`, and dated files under `logs/` (a `YYYY-MM-DD` in the file name). Code defaults: raw 30, data 90, backups 180, logs 90, reports 365 days. Settings `retention.*_days` override them.

- An item is expired when its age in days from `--date-ref` is at least the retention value.
- The reference day and any future-dated item are never deleted, even with retention 0.
- `.gitkeep` and names that are not dates are skipped.
- `--dry-run` prints `[dry-run]` lines and deletes nothing.
- Without `--root`, the root comes from `resolve_data_root`. With `--root`, it uses `<root>/config/settings.yaml` if present, otherwise code defaults.
- Exit `0` on success including dry run, `2` on bad arguments or settings.

```text
python scripts/cleanup_old_data.py [--dry-run] [--date-ref YYYY-MM-DD] [--root PATH] [--config PATH]
```

Policy details: [Data retention](../features/data-retention.md). Only day counts are supported; there are no monthly snapshots.

## Integration points

- The report, registration, collection, cockpit and cleanup CLIs all call `load_settings` and map `ConfigError` or `InventoryError` to exit code 2.
- The Windows wrapper scripts resolve the data root before choosing the log directory.
- [Daily inspection workflow](../features/daily-inspection-workflow.md) uses these services in each stage.

## Entry points for modification

- New setting: add a default in `_default_settings`, a type check in `_validate_settings`, and document it in the configuration reference.
- New threshold: add the field to `Thresholds`, `_KEYS` and the defaults in `src/aion/thresholds.py`.
- New inventory field check: `load_inventory` for all consumers, `get_device` for collection only.
- New path: add a helper in `src/aion/paths.py` and follow the layout in `docs/conventions.md`.
- Do not hard-code the device list or a drive letter.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/config.py` | Settings load, validation, data root, `known_hosts_path`, `inventory_path`. |
| `src/aion/inventory.py` | Inventory load, device lookup, SSH key resolution. |
| `src/aion/license.py` | Offline license check. |
| `src/aion/paths.py` | Directory and file path helpers. |
| `src/aion/thresholds.py` | Threshold defaults and parsing. |
| `src/aion/storage.py` | Atomic raw and JSON writes. |
| `src/aion/cleanup.py` | Retention logic and CLI. |
| `scripts/cleanup_old_data.py` | Command-line wrapper for cleanup. |
