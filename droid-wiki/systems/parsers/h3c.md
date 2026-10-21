# H3C parsers

Active contributors: LanPZ, Lan-io

## Purpose

Parse Comware output from the 8 H3C devices (S10506 core, S5120-EI and S5130S access). Both Comware 5 and 7 syntax appear, so the parsers accept several layouts. Shared contract and helpers are on the [parsers index](index.md). Sibling pages: [Huawei](huawei.md), [DPtech](dptech.md).

## Key abstractions

| Name | File | Role |
| --- | --- | --- |
| `parse_h3c_basic()` | `src/aion/parsers/h3c_basic.py` | Identity, CPU, memory, interfaces. |
| `parse_h3c_standard()` | `src/aion/parsers/h3c_standard.py` | Stack, environment, alarms, clock. |
| `_ENV_INPUTS`, `_ALARM_INPUTS`, `_CLOCK_INPUTS` | `h3c_standard.py` | Declared inputs. |
| `parse_h3c_log_timestamp()`, `parse_h3c_clock_line()` | `h3c_standard.py` | Public for tests. |
| `_iter_multiline_units()` | `h3c_standard.py` | Reads the `Slot n` / `FAN n` / `State :` layout. |

## How it works

### Basic profile

- **Interface table choice.** `interface_brief` and `brief_interface` cover the Comware 7 and 5 syntaxes. `_pick_interface_text()` skips blank or error text and prefers the one with interface-like rows.
- **Identity.** `Comware Software, Version ...` sets `comware_version` and `software_version`. Uptime and model come from the `<model> uptime is` line. Serials come from `display device manuinfo`; `N/A`, `NONE` and `NULL` are dropped.
- **CPU.** The highest `N% in last 5 seconds` across slots wins, then older patterns.
- **Memory.** Comware 7 `Mem:` rows give per-slot data in KB. Headline `memory_using_percent` is the busiest slot (100 minus free ratio). Comware 5 uses `Used Rate`, or totals computed from bytes.
- **Interfaces.** Counted like Huawei, but `error_in_sum` and `error_out_sum` are always `null`: this parser does not read error columns.

### Stack

IRF is mapped into the shared stack shape with `stack_type: "irf"`. `irf_configuration` is read first, then `irf`. Rows of `id priority port1 port2` become members with `role: null`, since the table has no role column. If text exists but no row matches, `stack_type` is still `irf` with empty members. No text gives `null`.

### Environment

- **Power.** `power` first, then `power_supply` when `power` is blank. Three layouts:
  single-line `Power 1 State: Normal`, the multi-line `Slot` / `Power n` /
  `State :` form, and a `PowerID State` table. The table reads `Mode` only when
  the header has that column, so `1 Normal AC -- -- --` stays state `Normal`
  and mode `AC`. `Chassis N` or `Slot N` is stored on `chassis`. `supplying`
  counts state `Normal`.
- **Fans.** Only the `fan` input. `display environment` is the temperature
  table, so it is not a fan fallback. Same single-line and multi-line layouts
  as power, plus `Fan-tray N` / `Status :` and the `Fan Status Speed` rows
  under it. A tray without a Status line is not invented as Normal. Tray ids
  are `TRAY<n>` so they do not collide with `FAN<n>`.
- **Temperature.** `environment` only. `0 hotspot 1 35 0 80 97 NA` and the
  chassis form `1 1 hotspot 1 28 0 80 95 98` set `current_c`. Status is
  `Alarm` at or above the alarm limit, `Warning` at or above the warning
  limit, else `Normal`. `upper_c` holds the warning limit. `lower_c` holds the
  lower column. A `hotspot` row with no leading slot uses the preceding
  `Slot N` header. The four-column `SlotNo Temperature Lower limit Upper limit`
  table stores both limits. A current value strictly above that upper limit is
  `AboveUpper`, not `Normal`. `abnormal` counts only `Alarm` and `Warning`, so
  `AboveUpper` does not add the existing temperature P2.

### Alarms and logs

- `display alarm` is a short table: `Slot CPU Level Info`. Level words are ordered `EMERGENCY` to `INFO` for `max_severity`.
- **Known pitfall (F-5, `PROGRESS.md`).** On multi-chassis devices the header is `Chassis Slot CPU Level Info`. The header filter only matches `Slot CPU Level Info`, so the header is counted as an active alarm and the shifted columns leave `max_severity` null. Risk scoring is unaffected because the alarm text is still classified. The filter anchors on `Slot` in the source; it has not been re-run against a multi-chassis capture.
- `logbuffer` is oldest first in Comware. `filter_recent_lines()` sorts recent lines newest first, so the sample and events do not depend on buffer order. Timestamps look like `%Aug 14 08:43:20:084 2026`. They carry no offset, so the device clock's zone is used.
- `trapbuffer` is read in code for `trap_count` but is not in the H3C command table and not declared as an input, so the count is always 0.

### Clock

`display clock` first line like `16:38:34 bj Fri 08/14/2026` plus `Time Zone : bj add 08:00:00`. Both `add` and `minus` produce the right sign, and the zone name is written as `bj+08:00` or `name-HH:MM`. Without a zone line, UTC+08:00 is assumed. NTP uses `ntp` then `ntp_service`.

## Integration points

- Dispatched by `src/aion/vendors/h3c.py` ([vendor registry](../vendor-registry.md)).
- Command table: `src/aion/profiles/standard.py` ([profiles](../../primitives/profiles.md)).
- A failed `alarm` command raised five `command_failed` warnings in the 2026-10-11 replay recorded in `PROGRESS.md`. See [risk detection](../../features/risk-detection.md) for how parsed alarms score.

## Entry points for modification

- Fixing F-5: change `_alarm_lines()` in `src/aion/parsers/h3c_standard.py` to skip the chassis header and add a multi-chassis fixture to `tests/test_h3c_standard.py`.
- New layout for fans or power: extend `_iter_multiline_units()`,
  `_parse_fan_trays()`, or `_parse_powerid_table()`. Do not count `AboveUpper`
  in `abnormal` unless `docs/reporting.md` adds that deduction.
- Clock zones: `_TZ_OFFSET_RE` and `parse_h3c_clock_line()`.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/parsers/h3c_basic.py` | Basic parser. |
| `src/aion/parsers/h3c_standard.py` | Standard parser. |
| `tests/test_h3c_standard.py` | Includes S5120-EI, S5120-SI, S5130S and S9810 multi-line cases. |
| `tests/fixtures/h3c_s10506_standard`, `h3c_s5120ei_standard`, `h3c_s5120si_standard`, `h3c_s5130s_standard`, `h3c_s9810_standard` | Real output. |
