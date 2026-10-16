# Collection engine

Active contributors: LanPZ, Lan-io

## Purpose

The collection engine turns one inventory row into files on disk: raw command output under `raw/`, section JSON and `meta_<profile>.json` under `data/`, and (for basic) a config backup under `backups/`. It also runs the whole inventory in order and writes a per-day batch summary. It does not analyse anything and never changes device state.

## Key abstractions

| Name | Where | Role |
| --- | --- | --- |
| `collect_one` | `src/aion/collect.py` | Public single-device entry. Forwards to `_collect_profile`. |
| `collect_batch` | `src/aion/collect.py` | Sequential run over the inventory array. Writes the summary. |
| `_ProfileSpec` | `src/aion/collect.py` | Per-profile orchestration data: command getter, section JSON names, backup flag, long-timeout command names. Not a vendor plugin. |
| `CommandResult` | `src/aion/collect.py` | One command: `ok`, `required`, `raw_path`, `error`, `bytes`, `nonblank`. |
| `CollectResult` | `src/aion/collect.py` | Single-device result with `exit_hint` (0 or 1) and the meta dict. |
| `DeviceOutcome` / `BatchResult` | `src/aion/collect.py` | Batch rows. Status is `ok`, `fail`, `skipped` or `not_attempted`. |
| `profile_skip_reason` | `src/aion/collect.py` | Decides whether a device is a batch target. |
| `write_raw` / `write_json` | `src/aion/storage.py` | Atomic writers. |
| `main` | `src/aion/cli.py` | Argument parsing, date guard, settings, license, dispatch. |

## How it works

### Profile specs

`_PROFILE_SPECS` holds the two supported profiles (`SUPPORTED_PROFILES = ("basic", "standard")`).

| Profile | Section JSON files | Config backup | Long-timeout commands |
| --- | --- | --- | --- |
| basic | `identity`, `resources`, `interfaces` | yes (`config_backup.json`) | none |
| standard | `stack`, `environment`, `alarms`, `clock` | no | `trapbuffer`, `logbuffer`, `log` |

Command tables come from `get_basic_commands` and `get_standard_commands`, which in turn ask the plugin. See [Vendor plugin registry](vendor-registry.md) and [Profiles](../primitives/profiles.md).

### Single-device lifecycle

```mermaid
flowchart TD
    A[CLI main: date guard, profile check] --> B[load settings, enforce license]
    B --> C[get_device from inventory]
    C --> D[plugin lookup: command table]
    D --> E[resolve ssh_key, make raw and data dirs]
    E --> F[SSHClient connect]
    F --> G[run each command]
    G --> H[write raw file, record ok or error]
    H --> I[parse via plugin]
    I --> J[write section JSON]
    J --> K[write meta_profile.json and meta.json]
    K --> L[batch only: write summary_profile.json]
```

In order, `_collect_profile` in `src/aion/collect.py` does this:

1. `require_profile` rejects an unknown profile.
2. Settings load (CLI side), then `enforce_license(settings)`, then the inventory path.
3. `get_device` finds the row. `spec.get_commands(vendor, device_type=...)` asks the plugin for the table. A `ValueError` becomes `InventoryError`, which the CLI maps to exit 2.
4. `resolve_device_ssh_key` locates the key. Raw and data directories are created for the date and device id (paths from `src/aion/paths.py`).
5. `_ssh_client_kwargs` builds session arguments from the `ssh` settings block (timeouts, retries, paging cap, legacy algorithms, known-hosts path). An invalid `ssh_port` raises `InventoryError`. Bad setting types raise `ConfigError`.
6. Inside `with SSHClient(...)`, each command runs through `_run_one_command`. Config commands use `config_command_timeout` (default 300 s). Standard long-timeout names use the same value.
7. Successful raw files are read back into `raw_outputs`, keyed by command name.
8. The plugin parses `raw_outputs`. `_write_parsed_outputs` writes one JSON file per section name. For `identity`, a missing hostname or model is filled from the inventory row.
9. For basic, `config_backup.json` records whether `current_configuration` succeeded and the backup path.
10. `_build_meta` and `_write_device_meta` write `meta_<profile>.json` (the per-device truth) and `meta.json` (last run only).

### Per-command handling

`_run_one_command` writes the raw file first, then judges the output.

- If `cli_rejected_message(output)` matches a vendor error phrase (from `src/aion/cli_reject.py`), the command is recorded as failed with that message. The raw file stays.
- If the command is a config command and the output is not blank, the text is also written to `backups/`.
- On `SSHError` the raw file gets any idle-timeout partial output (capped at 65536 UTF-8 bytes, with a `[collect truncated]` line when cut) plus a `[collect error]` line. `bytes` and `nonblank` describe the kept fragment, not the error line.

### Failure rules

- A failed command never writes a backup. Backups come only from the success branch of a config command with non-blank output.
- Success means no required command failed. Optional command failures stay in the meta but do not fail the device.
- An `SSHError` or any other non-inventory exception produces a fail meta via `_collect_failure_result` and `exit_hint=1`. Existing artifacts are not deleted.
- `InventoryError` and `ConfigError` propagate and mean exit 2.

### Batch runs

`collect_batch` iterates the inventory in array order, in one process, one device at a time. `profile_skip_reason` checks in this order:

1. `enabled` is false: `disabled`.
2. `ssh_key` empty or missing: `missing ssh_key`.
3. `ssh_key` contains a path separator or is `.` / `..`: `ssh_key must be a filename only`.
4. Vendor has no plugin, or the plugin's `skip_reason` is set (for example DPtech standard on an unsupported `device_type`).

Skipped devices are recorded, not attempted. A per-device `InventoryError` or unexpected exception becomes a `fail` outcome and the loop continues. With `--fail-fast`, the first failure marks the remaining eligible devices `not_attempted`. The batch is successful only when no outcome is `fail`.

`_write_batch_summary` writes `summary_<profile>.json` (the per-day batch truth) and `summary.json` (last run only). It records counts for eligible, attempted, succeeded, failed, skipped and not attempted, plus one row per device.

### CLI and exit codes

`main` in `src/aion/cli.py` validates in this order. Every failure here is exit 2.

1. `--date` must equal the collector's local `date.today()` (LAN-127). A past or future date exits 2 before profile check, settings, license, inventory, SSH or any write. Omitting the flag uses local today. There is no override. Historical reports come from `scripts/generate_daily_report.py --date` on data already on disk.
2. `--profile` must be supported.
3. Exactly one of `--device-id` or `--all`.
4. Settings, license, inventory errors (`InventoryError`, `ConfigError`, `FileNotFoundError`).

After that, exit 0 means all targeted devices succeeded, and exit 1 means at least one collection failure. An unexpected top-level exception returns 1.

### Storage helpers

`src/aion/storage.py` writes UTF-8 text to a temp file in the same directory, flushes and fsyncs it, then calls `os.replace`. A killed process cannot leave a truncated raw file or JSON for the daily report to read. `write_json` adds indent 2 and a trailing newline.

### Entry scripts

`scripts/collect.py` is the unified entry. It puts `src/` on `sys.path` and calls `aion.cli.main`. `scripts/collect_basic.py` is a compatibility wrapper: it injects `--profile basic` when missing, prints a warning to stderr and forwards.

## Integration points

- Upstream: [Device inventory](../primitives/device-inventory.md) supplies rows. [SSH session](ssh-session.md) supplies `SSHClient`.
- Dispatch: [Vendor plugin registry](vendor-registry.md) for commands, support checks and parsing. Parsers are described in [Parsers](parsers/index.md).
- Downstream: reports and the cockpit read `meta_<profile>.json` and `summary_<profile>.json`. See [Daily inspection workflow](../features/daily-inspection-workflow.md).

## Entry points for modification

- New vendor: add a plugin, not a branch in collect. See [Vendor plugin registry](vendor-registry.md).
- New profile: add a `_ProfileSpec` entry in `src/aion/collect.py` and extend `SUPPORTED_PROFILES`. The basic profile is frozen, so do not add commands to it.
- New vendor error phrase: `src/aion/cli_reject.py`.
- New CLI flag: `build_parser` in `src/aion/cli.py`. Keep the date guard first in `main`.
- Never branch on hostname or IP.

## Key source files

| File | Purpose |
| --- | --- |
| `src/aion/collect.py` | Lifecycle, batch, meta and summary. |
| `src/aion/cli.py` | Argument parsing, date guard, exit codes, console output. |
| `src/aion/storage.py` | Atomic raw and JSON writers. |
| `src/aion/cli_reject.py` | Device CLI error phrase detection. |
| `scripts/collect.py` | Unified command-line entry. |
| `scripts/collect_basic.py` | Basic-only compatibility wrapper. |
