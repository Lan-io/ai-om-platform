# Huawei parsers

Active contributors: LanPZ, Lan-io

## Purpose

Parse VRP output from the 11 Huawei devices: S12700E core switches (CSS), S5720 access
switches, the AC6005 WLAN controller and the USG9560 firewall. One basic parser and
one standard parser cover all models. The generic command table is shared by the
firewall and the WLC. A registered series can replace one standard command: USG9560
uses `display temperature` instead of `display temperature all` only when the
same-day identity software contains `V500R001C60SPC500`. The selector is that
token plus the model token. Other releases keep `display temperature all`. Other
output differences stay in tolerant patterns. Shared helpers and the section contract
are on the [parsers index](index.md). Sibling pages: [H3C](h3c.md), [DPtech](dptech.md).

## Key abstractions

| Name | File | Role |
| --- | --- | --- |
| `parse_huawei_basic()` | `src/aion/parsers/huawei_basic.py` | Identity, CPU, memory, interface brief. |
| `parse_huawei_standard()` | `src/aion/parsers/huawei_standard.py` | Stack, environment, alarms, clock. |
| `_parse_interface_brief()` | `huawei_basic.py` | State counts and in/out error sums. |
| `_ENV_INPUTS`, `_ALARM_INPUTS`, `_CLOCK_INPUTS` | `huawei_standard.py` | Declared inputs. |
| `_active_alarm_lines()` / `_max_alarm_severity()` | `huawei_standard.py` | Structured alarm rows and highest level. |

## How it works

### Basic profile

- **Identity.** `VRP (R) software, Version ...` sets `vrp_version` and `software_version`. The `<model> uptime is ...` line gives `model` and `uptime`. A `SoftWare Version:` line replaces the version only when it mentions VRP or `V###R`, or when no version was found. USG board lines like `Software Version : Version 5.160 RELEASE` are skipped for that reason. ESNs come from `display esn` (`ESN of ...`, `ESN:`, `Bar code`, `Serial Number`); the first is `serial_number`. `hostname` is always `null` here.
- **CPU and memory.** Several patterns are tried across both outputs and the highest value wins. These take the maximum across slots instead of the first match. Memory also records `total`, `used`, `free` as strings (for example S12700 `System Total Memory Is: ... bytes`).
- **Interface brief.** Rows are counted as `up`, `down`, `admin_down` or `other`; up to 50 rows are kept in `interfaces_sample`. The header decides the error columns: only when the header names both `inErrors` and `outErrors` are `error_in_sum` and `error_out_sum` computed. Otherwise both stay `null`, which means "not measured", not zero. Rows whose name starts with `Eth-Trunk` are excluded from the sums, because a trunk row repeats its member counters.

### Stack

`css_status` wins: a matching CSS member row, or `CSS Enable switch On`, gives `stack_type: "css"` with chassis id, role, priority, mode and force flag. Otherwise `display stack` (iStack) rows give `stack_type: "stack"`. If either text exists but nothing matches, it is `"none"`. No text at all gives `null`.

### Environment

- **Power.** Rows like `PWR1 Present ... Supply`. `supplying` counts state `Supply`. Chassis number comes from the nearest `Chassis N` header. A `No Present mode State Num` row keeps the number, `Yes`/`No`, mode, the State column, and the last column verbatim in `composite`. That composite string is not copied into `state`, so `Abnormal(0)/Normal(2)` is not a fault and is not rewritten as Normal. A `PWRI YES AC Normal` row keeps the module id, presence, mode, and state.
- **Fans.** Four layouts. S12700E rows (`FAN1 ... Present ... 45%`) have no status column, so `state` is `null`. S5720 rows (`Slot FanID Present Normal 30%`) carry a status, which becomes `state`; the slot becomes the chassis. A `Slotid` / `Present` / `FanSpeed` block keeps the slot, presence, and `[n] nn%` speed; `Status : AUTO` is the mode, not a fault state. `Slot 0: Fan 0 is normal.` is one fan and does not need a `FAN` table row.
- **Temperature.** Rows need a health word (`Normal`, `Abnormal`, `Minor`, `Major`, `Fatal`) so voltage rows from `health` are not read as degrees. The sensor column may be `NA` on S5720, so the upper limit is counted from the end of the current-temperature match. A row `slot card sensor-no name status upper lower current` keeps the sensor category, status, upper, lower, and current separately. `temperature` is preferred whenever it is non-blank. When it is blank and `health` contains temperature rows, the parser reads `health` and reports `source: "health"`. A CPU/memory table in `health` is not a temperature source and is left out of `inputs.temperature`, so a failed `temperature` command still warns.
- `source` for each part comes from `env_source()`.

### Alarms and logs

- `alarm_active` rows that match `<n>/Independent|RootCause|nonRootCause/...` are the structured rows. If any exist, only those count; otherwise non-header lines count. `NO alarm` or empty text gives `active_count=0`, which is success.
- `max_severity` reads the level in the seventh `/` field and returns the highest of `CRITICAL`, `MAJOR`, `MINOR`, `WARNING`, `INFO`.
- `trapbuffer` only feeds `trap_count`. `logbuffer` feeds the 24h filter, using timestamps like `Aug 14 2026 14:31:23+08:00` (a leading `#` is allowed). Traps are their own declared input (`inputs.traps = ["trapbuffer"]`) and not a `logbuffer` fallback, so a failed `trapbuffer` cannot hide behind a good `alarm_active` or `logbuffer`.

### Clock and NTP

`clock` gives `device_time` (first ISO-style line) and the time zone name. `ntp` is used when non-blank, else `ntp_service`. `unsynchron` means false, `synchron` means true, else `null`. The detail joins clock status, stratum and reference clock id.

## Integration points

- Dispatched by `src/aion/vendors/huawei.py`; see [vendor registry](../vendor-registry.md).
- Commands come from the Huawei table in `src/aion/profiles/standard.py` ([profiles](../../primitives/profiles.md)); the `basic` table is frozen.
- `error_in_sum`/`error_out_sum`, `alarms.recent_log_events` and `environment` fields feed [risk detection](../../features/risk-detection.md).

## Entry points for modification

- New output variant: add a pattern to the matching helper and a case in `tests/test_huawei_standard.py` with a real capture under `tests/fixtures/huawei_*`.
- New command read: update both the profile table and the `*_INPUTS` dict.
- Interface error logic: `tests/test_huawei_basic_firewall.py` covers the firewall case.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/parsers/huawei_basic.py` | Basic parser. |
| `src/aion/parsers/huawei_standard.py` | Standard parser. |
| `src/aion/parsers/_common.py` | Shared helpers ([index](index.md)). |
| `tests/test_huawei_standard.py` | S12700E and S5720 standard tests. |
| `tests/fixtures/huawei_s12700e_standard`, `huawei_s5720_standard` | Real output. |
