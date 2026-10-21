# Configuration

Active contributors: LanPZ, Lan-io

## Purpose

This page lists every setting the platform reads. Settings live in `config/settings.yaml`, loaded by `src/aion/config.py`. The template is `config/settings.example.yaml`. If `config/settings.yaml` does not exist, the built-in defaults from `_default_settings()` apply and nothing fails.

Loading rules:

- A section in the YAML file is merged over the defaults key by key. You only need to write what you change.
- An explicit `--config` path that does not exist raises `ConfigError`. The default path may be absent.
- Bad YAML, a non-UTF-8 file, a non-mapping top level, or a wrong type raises `ConfigError`. CLIs map this to exit code 2.
- Numeric values may be written as quoted numeric strings (`"20"`). Booleans and `null` are rejected for numeric keys.

See also [Platform services](../systems/platform-services.md) and [Licensing and data root](../features/licensing-and-data-root.md).

## ssh section

| Key | Type | Default | Controls |
| --- | --- | --- | --- |
| `private_key_path` | string | `""` | Deprecated and ignored. Each device declares `ssh_key` (a file name under `~/.ssh/`) in `docs/device-inventory.json`. |
| `known_hosts` | string | `~/.ssh/known_hosts` | OpenSSH known_hosts file. Known and matching: continue. Known and different: refuse, no retry. Unknown: trust on first use, append a line. Never set it empty to skip checks. See `docs/ops-ssh-hostkeys.md`. |
| `allow_legacy_algorithms` | bool | `true` | Per connection, offer modern KEX first, then SHA-1 KEX and classic `ssh-rsa`. `false` offers no SHA-1 KEX. Needed on Huawei S5720 (dev-08). Only works with paramiko 3.x. |
| `connect_timeout` | number (s) | `20` | TCP connect timeout. |
| `banner_timeout` | number (s) | `20` | SSH banner wait. |
| `auth_timeout` | number (s) | `20` | Authentication wait. |
| `command_timeout` | number (s) | `60` | Read timeout per command. |
| `config_command_timeout` | number (s) | `300` | Longer timeout for large output such as `display current-configuration`. |
| `max_retries` | integer | `3` | Connection retries. Host-key mismatches are not retried. |
| `retry_interval` | number (s) | `2` | Wait between retries. |
| `max_more_pages` | integer | `5000` | Safety limit on spaces sent for `---- More ----` paging. |

`max_retries` and `max_more_pages` must be integers. A float such as `3.5` raises `ConfigError`. `allow_legacy_algorithms` must be a real boolean.

## paths section

| Key | Type | Default | Controls |
| --- | --- | --- | --- |
| `inventory` | non-empty string | `docs/device-inventory.json` | Device list path. Relative paths resolve against the program root. |
| `data_root` | string | `""` | Runtime data root for `raw/`, `data/`, `reports/`, `backups/`, `logs/` and `data/cockpit.sqlite`. Empty or `null` means the program root. Relative values resolve against the program root. |

### Data root precedence

`resolve_data_root()` in `src/aion/config.py` picks the first match:

1. `AION_DATA_ROOT` environment variable, if non-blank.
2. `paths.data_root`, if non-blank.
3. The program root (the repository).

A non-string `paths.data_root` raises `ConfigError`. Do not hard-code drive letters in the file. The cockpit has `--root`, which overrides the root for that process.

## thresholds section

Missing section keeps the defaults. Values are validated by `aion.thresholds.get_thresholds`; illegal types raise `ConfigError`.

| Key | Default | Controls |
| --- | --- | --- |
| `cpu_p3_percent` | `80` | CPU at or above this raises a P3 (yellow) item. |
| `cpu_p2_percent` | `90` | CPU at or above this raises a P2 (red) item. |
| `mem_p3_percent` | `80` | Memory P3 line. |
| `mem_p2_percent` | `90` | Memory P2 line. |
| `temp_abnormal_c` | `70` | Temperature line, aligned with the DPtech 70 C rule. Registration also flags `max_c` at or above it. The parser still writes `environment.abnormal`. |

Severity semantics (P0 to P3) are defined in `docs/reporting.md`. Thresholds only move the cut lines.

## retention section

Used only by `scripts/cleanup_old_data.py`. A day is expired when `date_ref - day >= N`. The reference day is never deleted, even when N is 0. Only `YYYY-MM-DD` directories (or dated files under `logs/`) are removed. `.gitkeep` is left alone. There are no monthly snapshots.

| Key | Type | Default (days) |
| --- | --- | --- |
| `raw_days` | integer >= 0 | `30` |
| `data_days` | integer >= 0 | `90` |
| `backups_days` | integer >= 0 | `180` |
| `logs_days` | integer >= 0 | `90` |
| `reports_days` | integer >= 0 | `365` |

Negative values raise `ConfigError`. See [Data retention](../features/data-retention.md).

## license section

| Key | Type | Default | Controls |
| --- | --- | --- | --- |
| `required` | bool | `false` | When `true`, a valid `config/license.json` must exist. Non-boolean raises `ConfigError`. |

The check runs after settings load in collect, report, registration and `serve_cockpit_api`. `cleanup_old_data.py` does not check it. The license file always lives under the program root, never under the data root.

### config/license.json

```json
{
  "issued_to": "example-site",
  "expires": "2099-12-31",
  "note": "optional free text"
}
```

| Field | Rule |
| --- | --- |
| `issued_to` | Non-empty string. |
| `expires` | String in strict `YYYY-MM-DD`. The license is valid through that day, compared with the local `date.today()`. |
| `note` | Optional. Must be a string if present. Not used in the check. |

There is no online activation, hardware binding or signature. Template: `config/license.example.json`.

### Behavior matrix

| `license.required` | File state | Result |
| --- | --- | --- |
| `false` | missing | Allowed. |
| `false` | present and valid | Allowed. |
| `false` | present but malformed or expired | Denied. The file is still checked when it exists. |
| `true` | missing | Denied: `license file not found`. |
| `true` | valid | Allowed. |
| `true` | malformed or expired | Denied. |

Denial raises `ConfigError` from `enforce_license()` (`src/aion/license.py`), so the CLI exits with code 2.

## Recovery probe rules

`config/recovery.yaml` (gitignored) holds the office-network probe rules read by `scripts/recovery_check.py` through `aion.recovery.probe.load_rules`. The committed template is `config/recovery.example.yaml`, which is unapproved and has no targets. The coordinator refuses to start a stage while the rules are not approved.

| Key | Type | Default in the example | Controls |
| --- | --- | --- | --- |
| `approved` | bool | `false` | Must be true, or recovery refuses before any stage (`probe_unconfigured`) |
| `targets` | list | `[]` | Non-empty list of `{host, port}` items, written by the operator. Host must be a non-blank string, port an integer 1 to 65535. Bad shapes are `probe_config_invalid` |
| `timeout_seconds` | number | `2` | Probe connect timeout, between 0 (exclusive) and 30 |
| `allow_fallback` | bool | `false` | When false, only the first target is probed |

An approved config with every target unreachable fails closed (`probe_failed`). The file is never committed, and the repository contains no guessed host, gateway or device address. See [Missed-window recovery](../systems/recovery.md).

## Invalid values

Any type error above becomes `ConfigError`, a message naming the key and the file path, and exit code 2. Nothing is silently coerced except numeric strings and a `null` `data_root`. The cockpit server (`src/aion/cockpit/serve.py`) also returns 2 for config errors.

## Cockpit options

There is no cockpit section in settings. The server takes only `--port` (default `DEFAULT_PORT`, 8766) and `--root`. It binds to 127.0.0.1. See [Cockpit workbench](../features/cockpit-workbench.md).

## Files that stay per machine

`.gitignore` excludes these:

| Path | Why |
| --- | --- |
| `config/settings.yaml` | Machine-specific paths and timeouts. |
| `config/license.json` | Site-specific license. |
| `config/recovery.yaml` | Operator-approved office-network probe targets for recovery. |
| `raw/`, `data/`, `logs/`, `temp/`, `backups/`, `reports/` | Runtime data. Only `.gitkeep` is tracked. |
| `data/cockpit.sqlite*` | Derived index, rebuilt from the files. |

`config/settings.example.yaml` and `config/license.example.json` are the tracked templates. Copy them and edit the copy.
