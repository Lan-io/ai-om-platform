# Collection engine

## Purpose

Turns inventory rows into files on disk: raw command text under `raw/`, section JSON and `meta_<profile>.json` under `data/`, and (basic only) a config backup under `backups/`. In batch mode it walks the whole inventory and writes `summary_<profile>.json`. It analyses nothing and never changes device state.

## Key abstractions

| Name | Where | Role |
| --- | --- | --- |
| `main` | `src/aion/cli.py` | Argument parsing, date guard, settings, license, dispatch |
| `collect_one` / `collect_batch` | `src/aion/collect.py` | Single device / sequential run over the inventory |
| `_ProfileSpec` | `src/aion/collect.py` | Per-profile orchestration: command getter, section files, backup flag, long-timeout names |
| `CommandResult` | `src/aion/collect.py` | `ok`, `required`, `raw_path`, `error`, `bytes`, `nonblank` |
| `profile_skip_reason` | `src/aion/collect.py` | Whether a device is a batch target |
| `write_raw` / `write_json` | `src/aion/storage.py` | Atomic writers (temp file, fsync, `os.replace`) |

| Profile | Section files | Backup | Long-timeout commands |
| --- | --- | --- | --- |
| basic | `identity`, `resources`, `interfaces`, `config_backup` | yes | config commands |
| standard | `stack`, `environment`, `alarms`, `clock` | no | `trapbuffer`, `logbuffer`, `log` |

Long timeouts use `config_command_timeout` (default 300 s); others use `command_timeout` (60 s).

## Single-device lifecycle

```mermaid
flowchart TD
    A["cli.main: date == local today, profile, target"] --> B["load settings, enforce license"]
    B --> C["get_device from inventory"]
    C --> D{"standard?"}
    D -- yes --> E["read same-day identity.json software"]
    D -- no --> F
    E --> F["plan commands: plugin table + series edits"]
    F --> G["resolve ~/.ssh/ssh_key, create day dirs"]
    G --> H["SSHClient connect"]
    H --> I["run each command: write raw, judge ok, config to backups/"]
    I --> J["plugin.parse ok outputs, commands=planned"]
    J --> K["write section JSON"]
    K --> L["write meta_profile.json + meta.json"]
```

Per command (`_run_one_command`):

- The raw file is written first.
- Output matching a CLI reject phrase (`src/aion/cli_reject.py`, only for bodies ≤ 800 characters) marks the command `ok=false`; the raw file stays.
- A successful config command with non-blank output is also written to `backups/YYYY-MM-DD/<id>.cfg`. A failed command never writes a backup.
- On `SSHError` the raw file keeps any idle-timeout partial buffer (capped at 64 KiB, with a `[collect truncated]` line) plus a `[collect error]` line. `bytes` and `nonblank` describe the kept fragment.

After the session, only `ok` outputs are passed to the parser. `identity.json` falls back to the inventory hostname and model when the device omits them.

## Failure rules

| Situation | Result |
| --- | --- |
| A required command failed | Device fails; meta `success=false`, exit hint 1 |
| An optional command failed | Recorded in meta only; device still succeeds |
| `SSHError` or any other exception (disk, parser) | Fail meta via `_collect_failure_result`, exit hint 1; earlier files are kept |
| `InventoryError`, `ConfigError` | Propagate; CLI exit 2 |

## Batch runs

`collect_batch` follows inventory array order in one process, one device at a time. A device is skipped (recorded, not attempted) when it is disabled, has no `ssh_key`, has an `ssh_key` that is not a bare filename, or its plugin does not support the profile for its `device_type`. A per-device exception becomes a `fail` row and the loop continues; `--fail-fast` marks the rest `not_attempted`. The summary records eligible, attempted, succeeded, failed, skipped and not-attempted counts plus one row per device.

## CLI and exit codes

`main` validates in this order, each failure exiting 2 before any side effect:

1. `--date` equals the collector's local `date.today()` (no override flag or environment variable).
2. `--profile` is `basic` or `standard`.
3. Exactly one of `--device-id` or `--all`.
4. Settings, license, inventory.

Then `0` = every targeted device succeeded, `1` = at least one failed. `scripts/collect.py` is the entry; `scripts/collect_basic.py` is a compatibility wrapper that injects `--profile basic`.

## Entry points for modification

- New vendor or table change: [Vendor plugin registry](vendor-registry.md). Never add vendor logic here.
- New profile: a `_PROFILE_SPECS` entry and `SUPPORTED_PROFILES`.
- New reject phrase: `src/aion/cli_reject.py` (keep it narrow; long configs mention these words).
- New CLI flag: `build_parser` in `src/aion/cli.py`; keep the date guard first.
- Regression scope: `tests/test_collect_cli.py`, `tests/test_lan127_regression.py`, `tests/test_p3t9_correctness.py`, vendor tests.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/collect.py` | Lifecycle, batch, meta, summary, backups |
| `src/aion/cli.py` | CLI, date guard, exit codes |
| `src/aion/storage.py` | Atomic writes |
| `src/aion/cli_reject.py` | Reject phrases |
| `scripts/collect.py`, `scripts/collect_basic.py` | Entry points |
