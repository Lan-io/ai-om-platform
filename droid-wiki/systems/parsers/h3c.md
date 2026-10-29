# H3C parsers

## Purpose

Parse Comware output from the 8 H3C devices: S10506 and S9810 chassis switches, the SecPath M9006 firewall, and S5120-EI, S5120-SI and S5130S access switches. Both Comware 5 and 7 syntax appear, so the parsers accept several layouts. Shared contract and helpers are on the [parsers index](index.md). Sibling pages: [Huawei](huawei.md), [DPtech](dptech.md).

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

- `display alarm` is a short table. Rows are read with the columns of their own header:
  `Slot Level Info`, `Slot CPU Level Info`, or the multi-chassis `Chassis Slot CPU Level Info`.
  The `Info` token must be exact. `Info:` and `Info.` are not headers; that text stays unevaluated
  and does not fail the rest of the standard parse. A row counts only when it fills every column,
  the fields before `Level` are a chassis id (digits) or a slot/CPU index (digits or `-`), and its
  level is a known word (`EMERGENCY` to `INFO`, the order used for `max_severity`). A wrapped Info
  line is not a row just because it contains `ERROR`, `WARNING`, or `CRITICAL`. The header line is
  never counted as an alarm.
- The H3C plugin builds the candidate chain from the planned command table (rows tagged `section="alarms"`, in table order) and passes it as `alarm_names`. The parser walks that tuple and does not import profiles. The single production `alarm` command goes through the same check as a longer chain.
  Text with no alarm header, or a header whose rows do not fit, is `foreign_commands` and stays
  unevaluated. `No alarm information.` and a recognized header with no data rows are a valid zero
  (`alarm_outcome=empty`). Blank text is not: `alarm_outcome=unevaluated`, including a blank
  primary alone and a rejected primary followed by a blank fallback. A later valid table is
  `alarm_outcome=rows` and does not keep that warning. Rename support is `h3c_plumbed_inputs()`
  (alarms only). A section the parser does not read is rejected before the command table changes.
- `logbuffer` is oldest first in Comware. `filter_recent_lines()` sorts recent lines newest first, so the sample and events do not depend on buffer order. Timestamps look like `%Aug 14 08:43:20:084 2026`. They carry no offset, so the device clock's zone is used.
- `trapbuffer` is read in code for `trap_count` but is not in the H3C command table and not declared as an input, so the count is always 0.

### Clock

`display clock` first line like `16:38:34 bj Fri 08/14/2026` plus `Time Zone : bj add 08:00:00`. Both `add` and `minus` produce the right sign, and the zone name is written as `bj+08:00` or `name-HH:MM`. Without a zone line, UTC+08:00 is assumed. NTP uses `ntp` then `ntp_service`.

## Integration points

- Dispatched by `src/aion/vendors/h3c.py` ([vendor registry](../vendor-registry.md)).
- Command table: `src/aion/profiles/standard.py` ([profiles](../../primitives/profiles.md)).
- S5120-EI Release 2202, S5120-SI Release 1513 and S5130S Release 6113 reject `display alarm`. No verified current-alarm fallback exists (`display trapbuffer` is history, not active alarms), so those devices keep one `command_failed` hint each and stay unevaluated. See [risk detection](../../features/risk-detection.md) for how parsed alarms score.

## Entry points for modification

- Alarm table layout: `_alarm_header_columns()`, `_alarm_row_level()`, and
  `_read_alarm_candidate()` in `src/aion/parsers/h3c_standard.py`. The multi-chassis
  fixture is the sanitized 2026-10-22 S9810 `display alarm` capture at
  `tests/fixtures/h3c_s9810_standard/alarm.txt` (one `ERROR` row:
  `Chassis 2 power 4 is faulty.`; the header is not a row). Do not put a
  synthetic sample in another model's fixture directory. The chassis value is
  kept in the raw row, not as a separate field. Do not strip punctuation off
  `Info` to force a header, and do not treat a severity word in a continuation
  as a row.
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
