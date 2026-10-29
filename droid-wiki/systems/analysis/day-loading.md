# Day loading

## Purpose

`src/aion/analysis/load_day.py` reads one `data/YYYY-MM-DD/` directory and the inventory. It returns a `DaySnapshot` of plain records. It decides nothing about risk. Its main job is to be honest about gaps: a missing or damaged file must never look like a healthy empty value. Damage is recorded as a parse warning. The next stage is the [risk engine](risk-engine.md). The overview is on the [analysis index](index.md).

## Key abstractions

| Name | Role |
| --- | --- |
| `ProfileBatch` | Batch counts for one profile. `present` means a summary file was read. `incomplete` means no summary, but a `meta_<profile>.json` exists |
| `DeviceRecord` | One device after merging inventory, summaries and per-device JSON |
| `DaySnapshot` | Day, paths, inventory, both batches, all device records |
| `PROFILES` | `("basic", "standard")` |
| Parse warning | Dict with `code`, `file`, `message`. Codes: `json_invalid`, `json_unexpected_type`, `missing_file`, `environment_unparsed`, `command_failed`, `log_timestamps_unparsed` |

## How it works

### Profile batches

`_load_profile_batch` tries three sources in order:

1. `summary_<profile>.json`, source name `summary_<profile>.json`.
2. A legacy `summary.json` whose `profile` field matches.
3. `_batch_from_device_meta`, which counts each device's `meta_<profile>.json`.

The third path is the missing-summary rule. It counts `success is True` as succeeded and anything else as failed. It sets `present = False` and `incomplete = True`. It does not invent summary device rows. If no meta file exists either, the batch is absent and counts are zero. A meta file with a different `profile` value is skipped. An unreadable meta file counts as seen but is not a success.

The result is a batch that says "this profile ran but the summary was not written", which is different from "not collected". `_profile_block` in the risk engine exposes both flags.

### Device status sources

Device ids come from the inventory first, then ids in summary rows, then directory names under the day (`_ordered_ids`). The roster is therefore stable even when a device has no data.

For each profile, status comes from the summary row if it has one (`status_sources[profile] = "summary"`). If the row has no status and the batch is not `present`, `_status_from_meta` decides: `success is True` gives `ok`, otherwise `fail` with the meta error or a fixed message (`status_sources[profile] = "meta"`). A device is `attempted` if either profile is `ok` or `fail`.

Identity fields are merged by priority. Hostname: `identity.json`, meta, inventory, summary row, device id. Management IP: inventory, summary, meta. Vendor: meta, inventory, summary. Role, tags, site and device type come from the inventory only.

### Per-device files

When the device directory exists, `_build_device` reads these files with `_read_json_object`. A missing file returns `None` with no warning. A damaged file or non-object JSON adds a warning and returns `None`.

| File | Fields taken |
| --- | --- |
| `resources.json` | `cpu.system_cpu_usage_percent`, `memory.memory_using_percent` |
| `alarms.json` | `active_count`, `active_sample`, `max_severity`, log lines |
| `clock.json` | `ntp_synchronized` (bool only), `ntp_detail` |
| `environment.json` | power and fan fault ids, `temperature.abnormal`, `temperature.max_c` |
| `config_backup.json` | `collected` |

If `basic` is `ok` but `resources.json` is missing, a `missing_file` warning says CPU and memory were not counted. If `standard` is `ok` but `alarms.json` is missing, the warning says the day must not be read as "no alarms".

`_env_fault_ids` flags an environment item when its state contains `fault`, `fail`, `abnormal` or `error`. Items whose state contains `absent`, or whose `online` is `absent`, are skipped. The id is prefixed with the chassis when one is present.

### Log lines: events versus sample

The parsers write two lists into `alarms.json` (see `filter_recent_lines` in `src/aion/parsers/_common.py`). Both are limited to the last 24 hours and ordered newest first, whatever order the device buffer used.

- `recent_log_sample` holds the first 8 lines (`SAMPLE_LIMIT`). It is for display.
- `recent_log_events` holds up to 200 lines (`EVENT_LIMIT`). It is the risk-engine input.

`load_day` prefers `recent_log_events` when it is a list. It falls back to `recent_log_sample` for older files. The reason is that a burst of noise lines should not push a real port-down line out of the 8-line display window before the engine sees it. If the buffer has lines but none had a parseable timestamp, `time_filter` is `none`. `_maybe_log_timestamp_warning` then adds `log_timestamps_unparsed`.

### Section warnings from meta

`_command_failure_warnings` covers optional commands that failed while the device still succeeded. Collect hands only successful output to parsers, so a failed `display alarm` would otherwise read as "no alarms". For each section it takes the commands the parser declared in `inputs` and the matching rows of `meta_standard.json` (`ok`, `bytes`, `nonblank`; old meta without `nonblank` uses `bytes != 0`):

- **Generic sections.** One `command_failed` warning when the command the parser would read did not deliver: it failed, or it was blank and the fallback failed. The message distinguishes "all failed" from "succeeded but empty". A section whose environment parser recorded a `source` is skipped; `environment_unparsed` covers that case.
- **H3C alarm chain.** Driven by the parser's `alarm_outcome`. `rows` and `empty` are silent. `unevaluated` always warns, even when a trailing candidate succeeded blank. Candidates that succeeded but were not an alarm table (`foreign_commands`) join the same single warning, which names each candidate as failed, empty, or not an alarm table. Payloads without `alarm_outcome` (Huawei, DPtech, older days) keep the generic rule, so a blank Huawei `alarm_active` stays silent.

### Backup fields

`backup_applicable` is true when the device has a data directory or was attempted. `backup_on_disk` is true when a non-empty `backups/YYYY-MM-DD/<id>.cfg` exists. `backup_present` is `collected is True` or `backup_on_disk`. If `config_backup.json` is absent, an applicable device with no file on disk gets `backup_collected = False`. After all records are built, `apply_backup_continuity` fills `backup_status`. See [Trends, age and backup](trends.md).

### Outcome and deltas

Outcome classification and CPU/memory deltas are not computed here. `_roster_row` in `src/aion/analysis/risk_engine.py` sets `outcome`: `risk` if the device has any risk row, else `parse_warning` if it has any warning, else `ok`. The deltas start as `None` and are filled by `apply_day_trends`. See [Trends, age and backup](trends.md).

## Integration points

- Called by `src/aion/report/cli.py`, and by `src/aion/registration/assemble.py` when the day has no `analysis.json`.
- `collect_parse_warnings(snapshot)` flattens batch-level and device-level warnings for the report. See [the report system](../report.md).
- `as_float` and `as_int` (reject bools) are reused by `src/aion/analysis/day_trends.py` and the registration module.
- File shapes are defined in [the data contract](../../primitives/data-contract.md). Writers are in [the parsers](../parsers/index.md).

## Entry points for modification

- New field from an existing JSON file: add it to `DeviceRecord`, read it in `_build_device`.
- New warning: use `_append_parse_warning` with a new `code`. Keep the wording explicit that the value was not evaluated.
- Status rules: `_status_from_meta` and `_batch_from_device_meta`. Changes here alter what the roster shows when a summary is missing.

## Key source files

| File | Purpose |
| --- | --- |
| `src/aion/analysis/load_day.py` | Everything on this page |
| `src/aion/parsers/_common.py` | `SAMPLE_LIMIT`, `EVENT_LIMIT`, `filter_recent_lines`, `alarms_payload` |
| `tests/test_daily_report.py`, `tests/test_lan125_regression.py`, `tests/test_lan149_regression.py` | Loading, missing-summary and section-warning anchors |
