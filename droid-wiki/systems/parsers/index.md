# Parsers

Active contributors: LanPZ, Lan-io

## Purpose

The parsers turn raw CLI text into the section JSON that the risk engine, the daily report and the cockpit read. They are self-written. `ntc-templates` and Netmiko are banned because output differs too much across the three vendors on the installed models.

Each vendor has two parser modules in `src/aion/parsers/`: one for the `basic` profile (identity, resources, interfaces) and one for the `standard` profile (stack, environment, alarms, clock). The [vendor registry](../vendor-registry.md) picks the module by vendor and profile. The [collection engine](../collection.md) calls it after the SSH commands finish. See the vendor pages: [Huawei](huawei.md), [H3C](h3c.md), [DPtech](dptech.md).

## Key abstractions

| Name | Where | Role |
| --- | --- | --- |
| `parse_<vendor>_basic(raw_outputs)` | `src/aion/parsers/<vendor>_basic.py` | Returns `identity`, `resources`, `interfaces`. |
| `parse_<vendor>_standard(raw_outputs, *, now=None)` | `src/aion/parsers/<vendor>_standard.py` | Returns `stack`, `environment`, `alarms`, `clock`. |
| Raw outputs dict | argument | Logical command name (for example `power`, `fan`, `logbuffer`) mapped to captured text. Not the CLI string. |
| `env_source()` | `src/aion/parsers/_common.py` | Names the command that supplied environment text, or `None`. |
| `filter_recent_lines()` / `RecentLogs` | `src/aion/parsers/_common.py` | Last-24h filtering on parsed timestamps. |
| `alarms_payload()` | `src/aion/parsers/_common.py` | Builds the shared `alarms` section shape for all vendors. |
| `section_inputs()` | `src/aion/parsers/_common.py` | Copies a section's declared `inputs` into the JSON. |
| `resolve_reference()` | `src/aion/parsers/_common.py` | Picks the "now" for the 24h window. |

## How it works

### Contract

A parser takes a dict of logical name to text and returns plain dicts. It must not raise on format mismatch. Missing or unparseable fields become `null`, `[]` or `0`. The vendor plugin dispatch lives in `src/aion/vendors/huawei.py`, `h3c.py` and `dptech.py`. The wider JSON shape is in the [data contract](../../primitives/data-contract.md). Command tables are in the [profiles](../../primitives/profiles.md) page and `src/aion/profiles/standard.py`.

`_common.py` carries no vendor CLI semantics. It has the shared limits (`SAMPLE_LIMIT = 8`, `EVENT_LIMIT = 200`) and a default timezone of UTC+8, used when a timestamp carries no offset.

### Shared helpers

- `output_text()` returns `""` for a missing key or non-string.
- `env_source()` returns the command name when the text holds real device output for the section kind (`power`, `fan`, `temperature`). It returns `None` for blank text, for a `There is no <kind> information` notice about that same kind, and for text made only of notices. A notice about another section does not suppress this one. The result becomes `source` in the JSON. Downstream, a section with no `source` can raise `environment_unparsed`.
- `filter_recent_lines()` keeps lines whose parsed time falls within 24 hours of the reference. Recent lines are sorted newest first, whatever order the vendor used. `sample` is the first 8; `events` is up to 200 and is what the risk engine reads. If lines exist but none parse, `time_filter` is `none` and the count is 0. `load_day` then warns with `log_timestamps_unparsed`.
- `resolve_reference()` uses an explicit `now` (tests), else the parsed device clock, else local time.
- `alarms_payload()` always writes the same keys: `active_count`, `max_severity`, `active_sample`, `trap_count`, `log_count`, `recent_log_last_24h_count`, `recent_log_sample`, `recent_log_events`, `time_filter`, `inputs`.

### Inputs declaration

Each standard parser has module-level tables such as `_ENV_INPUTS`, `_ALARM_INPUTS` and `_CLOCK_INPUTS`. They list, per JSON section, the logical command names the parser actually reads, in fallback order. They are written into each section as `inputs`.

`load_day` (`src/aion/analysis/load_day.py`) compares these names with `meta_standard.json`. If every command a section reads failed, it emits a `command_failed` parse warning. The warning is visibility only and never deducts score. `_uncovered_section_message()` and `_alarm_section_warning()` both classify failed commands and successful empty commands through `_split_failed_empty()`, and both clip an error with `_error_detail()`. An alarm chain that mixes an execution failure with successful non-table text still emits one hint. A name in `tried` is already present in the command meta.

The collection side records `nonblank` on each command in meta. `nonblank` is `bool(text.strip())` and is set in `src/aion/collect.py`, not by the parsers. `bytes` stays the raw byte length. A whitespace-only success has `bytes > 0` and `nonblank` false, so the parser falls through to its fallback. If that fallback failed, the section is flagged. Old meta without `nonblank` keeps the older `bytes` rule.

Declared inputs must match what the parser reads. `tests/test_lan125_regression.py` checks that each declared name exists in the vendor command table and that each name the parser reads from that table is declared. Reads are found from literal `_text(outputs, "...")` calls and from the names the parser asks for at runtime, so a candidate chain that reads a variable name is covered. The H3C plugin calls `section_command_names` with the parser's generic alarm names (`H3C_ALARM_CANDIDATES`) and passes the edited tuple into `parse_h3c_standard`. The parser does not import `aion.profiles`. There is no separate registry of generic names. Series selection and `replaces` rules are owned by `docs/profiles.md`.

### Fallback chains

```mermaid
flowchart LR
    HW[Huawei temperature] --> HWt[temperature] -->|"only when health has temperature rows"| HWh[health]
    H3P[H3C power] --> H3a[power] --> H3b[power_supply]
    DP[DPtech power / fan] --> DPa[power or fan] --> DPe[environment]
```

| Vendor | Section | Declared inputs |
| --- | --- | --- |
| Huawei | power | `power` |
| Huawei | fans | `fan` |
| Huawei | temperature | `temperature`, then `health` (the fallback only when `health` holds temperature rows) |
| Huawei | alarms / traps / logs | `alarm_active` / `trapbuffer` / `logbuffer` (three separate sections) |
| H3C | power | `power`, then `power_supply` |
| H3C | fans | `fan` only |
| H3C | temperature | `environment` |
| H3C | alarms / logs | `alarm` / `logbuffer` |
| DPtech | power | `power`, then `environment` |
| DPtech | fans | `fan`, then `environment` |
| DPtech | temperature | `environment` |
| DPtech | alarms / logs | none / `log` |
| all | ntp | Huawei and H3C: `ntp`, then `ntp_service`; DPtech: `ntp` |

The fallback is chosen by blank text, not by parse success. Each parser keeps the primary when its `.strip()` is non-empty and reads the fallback only otherwise. Huawei temperature adds one content check on top of that: `temperature` is preferred whenever it is non-blank, and `health` is used only when `health` itself parses to at least one temperature row. A `health` table with only CPU or memory rows is not a temperature source and is left out of `inputs.temperature`, so a failed `temperature` command still warns with `command_failed`.

### Empty accepted output is success

An accepted command with empty output is success with count 0. An empty `alarm_active` is `active_count=0`, not a failure. Empty logs, `NO alarm`, and `There is no ... information` are all silent. Only a command that failed (or a whitespace-only primary followed by a failed fallback) warns. H3C active alarms are the exception: `alarm_outcome=unevaluated` means a blank candidate is not a valid zero, while `empty` (explicit no-alarm text, or a header with no data rows) and `rows` are. Huawei blank `alarm_active` has no `alarm_outcome` and stays silent.

### Fixtures drive tests

Tests parse real device output stored under `tests/fixtures/`. There are 15 directories: `huawei_s12700e`, `huawei_s12700e_standard`, `huawei_s5720`, `huawei_s5720_standard`, `huawei_ac6005`, `huawei_usg9560`, `h3c_s10506_standard`, `h3c_s5120ei_standard`, `h3c_s5120si_standard`, `h3c_s5130s_standard`, `h3c_s9810_standard`, `dptech_lsw6600`, `dptech_lsw6600_standard`, `dptech_adx3000`, `dptech_adx3000_standard`. Standard directories carry a `PROBE_RESULTS.md` that records the probe. Test files include `tests/test_huawei_standard.py`, `tests/test_h3c_standard.py`, `tests/test_dptech_standard.py`, `tests/test_huawei_basic_firewall.py`, `tests/test_dptech_basic_switch.py`, `tests/test_lan125_regression.py` and `tests/test_lan147_regression.py`. Fixtures must be real captures, not invented output.

## Integration points

- Called from the [vendor registry](../vendor-registry.md) `parse` method.
- Fed by the [collection engine](../collection.md), which writes `data/` JSON and `meta_standard.json`.
- Consumed by [risk detection](../../features/risk-detection.md) through fields like `environment.temperature.abnormal`, `alarms.recent_log_events` and `stack.members`.

## Entry points for modification

- New vendor: add `<vendor>_basic.py` and `<vendor>_standard.py`, then register them in `src/aion/vendors/`. Do not branch on hostname or IP.
- New command read by a parser: add it to the vendor table in `src/aion/profiles/standard.py` and to the parser's `*_INPUTS` table. The declaration-completeness regression test will fail otherwise.
- Changing a command table or the frozen `basic` profile: see `docs/profiles.md`.
- Adding a shared time or log helper: `src/aion/parsers/_common.py`. Keep vendor syntax out of it.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/parsers/_common.py` | Shared helpers. |
| `src/aion/parsers/huawei_basic.py`, `huawei_standard.py` | [Huawei](huawei.md). |
| `src/aion/parsers/h3c_basic.py`, `h3c_standard.py` | [H3C](h3c.md). |
| `src/aion/parsers/dptech_basic.py`, `dptech_standard.py` | [DPtech](dptech.md). |
| `src/aion/profiles/standard.py` | Command tables whose names parsers read. |
| `src/aion/analysis/load_day.py` | Reads `inputs` and `nonblank` to raise `command_failed`. |
| `tests/test_lan125_regression.py` | Inputs and fallback regression tests. |
