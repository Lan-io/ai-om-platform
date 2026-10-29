# Profiles

## Purpose

A profile is a named set of read-only commands with a stated goal and a success rule. It is the unit that collection runs, that parsers target, and that meta and summary files are named after. Profiles keep the command boundary explicit so a new model never silently widens what runs on production devices.

## Key abstractions

| Profile | Status | Goal | Parsed output |
| --- | --- | --- | --- |
| basic | Implemented and frozen | Daily floor: reachability, identity, CPU and memory, interface overview, config backup | `identity`, `resources`, `interfaces`, `config_backup` |
| standard | Implemented for Huawei, H3C, DPtech LSW (switch) and ADX (loadbalancer) | Stack or HA state, power, fans, temperature, active alarms, limited log sampling, clock and NTP | `stack`, `environment`, `alarms`, `clock` |
| deep | Placeholder | On-demand special checks | None |

Each command is a `CollectCommand`: logical `name` (the key parsers read), CLI `command`, `required`, `is_config` (long timeout, also written to `backups/`) and an optional `section` that ties a standard command to exactly one parser section. Only a command with a `section` can be edited by a series profile.

## How it works

### Success criteria

1. A device succeeds in a profile when every `required=True` command succeeds.
2. An optional failure is recorded in `meta_<profile>.json` under `commands[].error` and does not fail the device.
3. Output that is empty but accepted by the CLI counts as success with a count of 0. For example `display alarm active` with no alarms. Do not treat it as a failure.
4. A day can hold several profiles. Files are told apart by name: `meta_basic.json` and `meta_standard.json`, `summary_basic.json` and `summary_standard.json`.

### Why basic is frozen

basic ran cleanly on all three vendors, and the daily report depends on its outputs. Adding alarms, stacking or environment commands there would risk failing devices that lack them. Anything that differs by model goes into standard as an optional command. Do not add commands to basic.

### Why standard is all optional

Models differ: a core with CSS has no `display stack`, an access switch with iStack has no `display css status`, and some models lack temperature or environment commands. In the first version every standard command is `required=False`, so no model difference can fail a device. Tightening `required` for a subset, such as stacked cores only, needs a separate decision. Primary and fallback commands are both optional, and the parser prefers the primary: it reads the fallback only when the primary returned no usable text.

### Per-vendor standard variations

| Vendor and type | Stack or HA | Notes |
| --- | --- | --- |
| Huawei | `display stack` (iStack), `display css status` (CSS), `display health` | Also `display device`, `power`, `fan`, `environment`, `temperature all`, `alarm active`, `trapbuffer size 50`, `logbuffer size 50`, `clock`, `ntp status` with `ntp-service status` as fallback |
| H3C | `display irf configuration`, mapped to `stack_type=irf` | `display power` with `display power-supply` fallback, `display alarm`, `display logbuffer size 50`, no trapbuffer (unrecognized on the probed model), NTP with `ntp-service` fallback |
| DPtech LSW (switch) | `show vsm`, `stack_type=vsm` | `show environment power`, `fan`, `show logging syslog recent 50`, `show clock`, `show ntp status`; no alarm command |
| DPtech ADX (loadbalancer) | `show hotbackup state` and `configuration`, `stack_type=hotbackup` | Own command table, never merged with LSW; `active_count=0` because there is no alarm command; NTP may be unsynchronized |

Log commands use a longer timeout (`STANDARD_LONG_TIMEOUT_NAMES`). Logs are limited to 50 lines at collection. The last-24h filter is applied at parse time from the timestamp in each line. If lines carry no timestamp the parser records `time_filter: none`. The buffer is not guaranteed to cover 24 hours.

### Model-specific commands

The generic table is the default. A **series profile** (`src/aion/profiles/capabilities.py`) may edit one section for a model series, and only when the same-day basic identity proves a verified software release:

| Vendor / series | Verified software token | Edit |
| --- | --- | --- |
| Huawei USG9560 | `V500R001C60SPC500` | `display temperature all` → `display temperature` (the release rejects `all`) |

Missing identity, blank software or another release keeps the generic command. The selector is model + software, never device id, hostname or address. Edit rules are on [Vendor plugin registry](../systems/vendor-registry.md#series-profiles).

Known gaps without a verified fallback: H3C S5120-EI Release 2202, S5120-SI Release 1513 and S5130S Release 6113 reject `display alarm`, so their active alarms stay unevaluated. `display trapbuffer` is trap history, not an active-alarm source.

Not collected: full logfile, `display alarm information` (alarm dictionary), `display environment version`, neighbors, routes, optics (deep scope).

### Command table ownership

- `src/aion/profiles/basic.py` and `src/aion/profiles/standard.py` hold the tables.
- `docs/profiles.md` is the boundary source: it records which commands were probed, with fixtures under `tests/fixtures/*_standard/PROBE_RESULTS.md`.
- Vendor dispatch goes through `src/aion/vendors/`; the plugin returns a copy of its table and `get_standard_commands` applies series edits. Collect only looks things up.

## Integration points

- [Device inventory](device-inventory.md): `vendor` and `device_type` choose the table.
- [Data contract](data-contract.md): profile names appear in meta and summary file names.
- [Collection engine](../systems/collection.md) runs the table and records results.
- [Parsers](../systems/parsers/index.md): self-written per vendor, no ntc-templates.

## Entry points for modification

- New standard command: probe on one named device first, record it in the fixture `PROBE_RESULTS.md`, then add it to `standard.py` as optional, then the parser and fixture tests.
- New vendor support: add a plugin; do not change basic.
- Success logic changes need updates to `docs/profiles.md`, `PROGRESS.md` and `CHANGELOG.md`.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/profiles/basic.py` | Frozen basic tables per vendor |
| `src/aion/profiles/standard.py` | Standard tables for Huawei, H3C, DPtech LSW and ADX |
| `src/aion/vendors/` | Plugin registry |
| `src/aion/parsers/huawei_standard.py`, `h3c_standard.py`, `dptech_standard.py` | Standard parsers |
| `docs/profiles.md` | Boundary and decision record |
