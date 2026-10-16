# Data contract

Active contributors: LanPZ, Lan-io

## Purpose

The contract fixes where every artifact lives and what its truth files say. Collection writes it, analysis and the cockpit read it. The filesystem is the truth. `data/cockpit.sqlite` is a derived cache and can be rebuilt from the dated directories at any time.

## Key abstractions

| Artifact | Meaning |
| --- | --- |
| `meta_<profile>.json` | Per-device, per-profile truth for one collection |
| `meta.json` | Legacy alias of the latest collection. A later run overwrites it. |
| `summary_<profile>.json` | Batch truth for the day and profile |
| `summary.json` | Legacy alias of the latest batch |
| Section JSON | Parser output such as `identity.json` |
| `analysis.json` | The day's analysis truth |
| `cockpit.sqlite` | Read-only index, derived, not committed |

## How it works

### Layout

Date first, then device id. Management IPs and hostnames are never directory names.

```text
raw/YYYY-MM-DD/<device-id>/<command>.txt
data/YYYY-MM-DD/<device-id>/<item>.json
data/YYYY-MM-DD/<device-id>/meta_basic.json, meta_standard.json, meta.json
data/YYYY-MM-DD/summary_basic.json, summary_standard.json, summary.json
data/cockpit.sqlite
reports/YYYY-MM-DD/analysis.json
reports/YYYY-MM-DD/daily_inspection.html      (official report)
reports/YYYY-MM-DD/daily_inspection.md        (debug copy)
reports/YYYY-MM-DD/registration.xlsx
backups/YYYY-MM-DD/<device-id>.cfg
```

The data root can be moved with `AION_DATA_ROOT` or `paths.data_root` in `config/settings.yaml`. It resolves through `aion.config.resolve_data_root()`. `raw/`, `data/`, `reports/`, `backups/` and `logs/` are runtime data and are not committed.

### Writes

`src/aion/storage.py` writes text and JSON to a temp file in the same directory, then calls `os.replace`. A killed process cannot leave a truncated file for the daily report.

### Meta command records

Each entry in `meta_<profile>.json` `commands[]` has `name`, `command`, `ok`, `required`, `raw_path`, `bytes`, `nonblank` and `error`. The file itself carries `device_id`, `hostname`, `management_ip`, `vendor`, `model`, `profile`, `collection_date`, `started_at`, `finished_at`, `success`, `error`, `ssh_key`, `raw_dir` and `data_dir`. Timing is at file level (`started_at`, `finished_at`), not per command.

`bytes` is the raw UTF-8 length, including whitespace-only output. `nonblank` tells apart a command that returned nothing from one that returned text. Success is derived from required commands only.

Section JSON files may declare `inputs`: a map from a section (`power`, `fans`, `temperature`, `alarms`, `traps`, `logs`, `ntp`) to the command names that fed it. Analysis uses this (LAN-125) to tell "device had no data" from "we did not parse it".

### Section files

| Profile | Files |
| --- | --- |
| basic | `identity.json`, `resources.json`, `interfaces.json`, `config_backup.json` |
| standard | `stack.json`, `environment.json`, `alarms.json`, `clock.json` |

`stack.json` carries `stack_type` (`irf`, `vsm`, `hotbackup`, and the Huawei stack types). `environment.json` has `power`, `fans` and `temperature` sections with a `source` field.

### Parse warnings

`src/aion/analysis/load_day.py` emits `environment_unparsed` when a section has command output but no parse, and `command_failed` when a declared input failed. Both are visibility-only: they show in the report and set `outcome` to `parse_warning`, but do not create risks or change health score.

### analysis.json

Top-level keys written by `src/aion/analysis/risk_engine.py`:

| Key | Content |
| --- | --- |
| `date`, `generated_at`, `inventory_total`, `inspected_count` | Identity and size |
| `profiles` | Per-profile block for `basic` and `standard` |
| `health_score`, `risk_level` | Rolled up from risks per `docs/reporting.md` |
| `counts` | `fail_devices`, `alarm_devices`, `resource_high`, `ntp_unsync`, `backup_missing`, `backup_changed`, `inspected`, `ok_devices`, `parse_warning_devices`, `risk_devices` |
| `risks` | Rows with severity (P0 to P3), code, device and port; later gain `trend` and age |
| `alarm_lines` | Sampled alarm text rows |
| `inspected` | One row per inspected device |
| `charts` | `outcome` and `severity` series |
| `trend` | Comparison with the previous day: `available`, `previous_date`, `new`, `continuing`, `resolved`, `counts`, `resources` |
| `backup_summary`, `recommendations`, `top_cpu`, `top_memory` | Text and rankings |

`parse_warnings` come from each device record and surface as `parse_warning_count` in the `inspected` row.

Each `inspected[]` row holds identity fields plus `basic_status`, `standard_status`, `backup_present`, `backup_status`, `backup_previous_date`, `backup_change_summary`, `cpu_percent`, `memory_percent`, `risk_count`, `worst_severity`, `parse_warning_count` and `outcome` (`ok`, `risk` or `parse_warning`).

Status sources: `basic_status_source` and `standard_status_source` are `summary` when the day's `summary_<profile>.json` has a row for the device, and `meta` when it falls back to `meta_<profile>.json`. This keeps a device with a single-device run visible even without a batch summary.

## Integration points

- [Device inventory](device-inventory.md) supplies the device ids that name directories.
- [Profiles](profiles.md) decide which section files and meta files exist.
- [Collection engine](../systems/collection.md) writes raw, section JSON and meta.
- [Parsers](../systems/parsers/index.md) produce section JSON.
- [Analysis](../systems/analysis/index.md) turns the day into `analysis.json`.
- [Data models](../reference/data-models.md) has per-file schemas.

## Entry points for modification

- Adding a field to a meta or section file: keep it additive. Readers treat missing fields as legacy data (for example a missing `bytes`).
- Changing a directory name or layout is not allowed without a convention change in `docs/conventions.md`.
- If `cockpit.sqlite` disagrees with the files, rebuild it with `scripts/rebuild_cockpit_index.py`. Never edit the index to fix data.

## Key source files

| File | Role |
| --- | --- |
| `docs/conventions.md` | Layout rules (directory structure section) |
| `src/aion/storage.py` | Atomic raw and JSON writes |
| `src/aion/collect.py` | Builds the meta record |
| `src/aion/analysis/load_day.py` | Reads the day, derives status sources and parse warnings |
| `src/aion/analysis/risk_engine.py` | Builds `analysis.json` |
| `src/aion/analysis/day_trends.py` | Adds `trend` from the previous day |
