# DPtech parsers

Active contributors: LanPZ, Lan-io

## Purpose

Parse Conplat output from the 3 DPtech devices: LSW switches and ADX load balancers. The two families have different command tables and different table shapes, so the parsers handle each shape separately and no code selects by hostname or IP. Shared contract: [parsers index](index.md). Sibling pages: [Huawei](huawei.md), [H3C](h3c.md).

## Key abstractions

| Name | File | Role |
| --- | --- | --- |
| `parse_dptech_basic()` | `src/aion/parsers/dptech_basic.py` | Identity, CPU, memory, interfaces. |
| `parse_dptech_standard()` | `src/aion/parsers/dptech_standard.py` | Stack, environment, alarms, clock. |
| `_parse_interface_status()` / `_parse_interface_brief()` | `dptech_basic.py` | LSW port table vs ADX brief. |
| `_parse_hotbackup()` / `_parse_vsm_members()` | `dptech_standard.py` | ADX HA vs LSW VSM. |
| `TEMP_ABNORMAL_C` | `dptech_standard.py` | Fixed temperature cutoff. |

## How it works

### Basic profile

- **LSW vs ADX tables.** `show interface status` (a port table headed `port-name ... state`) is preferred when it returned that table. Otherwise the IP brief is used, which is the ADX case. The two go through different row parsers.
- **Identity.** `Software Release` and `Conplat Version is` give versions. The `<model> Uptime is` line gives model and uptime, with `device_name` from manuinfo as a model fallback. Serials come from the version text and `device_serial_number` / `manu_serial_number`. An empty value does not capture the next line.
- **CPU.** `N% in last 30 seconds` per slot, highest wins, then 1-minute, then LSW6600 `The CPU usage is 1(%).`.
- **Memory.** `Usage : N%` plus `Total Memory`, `Total Used Memory`, `Available Memory`. Percent is computed from totals if no usage line exists.

### Stack

- `ha` or `ha_config` (ADX `show hotbackup state` and `configuration`) gives `stack_type: "hotbackup"` with one member: role from `State`, priority, mode, enabled flag, neighbor priority, heartbeat interface and sync port. The `raw_source` is `ha`, `ha_config` or `ha+ha_config`.
- Otherwise `stack` (LSW `show vsm`) gives `stack_type: "vsm"` with `VSM ID is:` and `VSM mode is:`. A device with VSM text but no matched members still reports `vsm` with empty members.
- HA text takes priority over VSM text. A device with neither gets `null`.
- A hotbackup that is configured but off still maps to `hotbackup`; the parser has no separate "silent" state. The only signal is the member's `enabled` flag (true, false or `null`). Not confirmed against a fixture.

### Environment

- **Power and fans.** Read from `show environment power` and `show environment fan`. If either is blank, the parser reads `show environment` instead and records `source: "environment"`. Both framed rows (`Frame[1] power[1] status: Normal`) and box rows (`Power[1] status: Normal`, ADX) are accepted. `Normal` maps to `Present`. Any other word, such as `Abnormal`, stays visible in `online` and `state` so a fault is not shown as an empty slot. Fans also keep `Fan gear` as `mode` and `Fan speed(R/min)` as `speed`.
- **Temperature.** `show environment` rows are `slot board_temp cpu_temp switch_chip_temp`, expanded into three items per slot. The table has no health column. An item is `Abnormal` when it is at or above `TEMP_ABNORMAL_C`, which is `DEFAULT_THRESHOLDS.temp_abnormal_c` (70 C by default, from `src/aion/thresholds.py`). The parser does not read `settings.yaml`. If an operator changes the threshold, JSON already written is not regraded.

### Alarms and logs

There is no alarm command, because `show alarm` is not available on these devices. `alarms.active_count` is always 0, `trap_count` is 0 and `max_severity` is `null`. The parser does not invent active rows from syslog. `inputs.alarms` is an empty list and `inputs.logs` is `["log"]`.

The collected command is `show logging syslog recent 50`. `docs/profiles.md` says recent trouble is sampled from its Critical and Warnings lines. The parser itself does not filter by level; it parses `| 2026-08-15 00:04:01 |` timestamps, applies the 24h filter, and keeps the rest. Level-based classification happens later in the risk code.

### Clock

`show clock` like `Sun Aug 16 20:52:44 2026 GMT +8:00` gives `device_time` with the offset. If no `GMT` part, UTC+8 is used. NTP reads `ntp` only, finds `unsynchron` or `synchron`, and takes `stratum` and `reference clock is`.

## Integration points

- Dispatched by `src/aion/vendors/dptech.py` ([vendor registry](../vendor-registry.md)).
- LSW and ADX tables are separate lists in `src/aion/profiles/standard.py` ([profiles](../../primitives/profiles.md)).
- Temperature `abnormal` and power/fan states feed [risk detection](../../features/risk-detection.md).

## Entry points for modification

- Change the cutoff: `thresholds.temp_abnormal_c` in `src/aion/thresholds.py`. Parsed JSON picks it up only when re-parsed.
- New model variant: add a row pattern and a fixture under `tests/fixtures/dptech_*`.
- Tests: `tests/test_dptech_standard.py` (LSW and ADX classes) and `tests/test_dptech_basic_switch.py`.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/parsers/dptech_basic.py` | Basic parser. |
| `src/aion/parsers/dptech_standard.py` | Standard parser. |
| `src/aion/thresholds.py` | `DEFAULT_THRESHOLDS`. |
| `tests/fixtures/dptech_lsw6600_standard`, `dptech_adx3000_standard` | Real output. |
