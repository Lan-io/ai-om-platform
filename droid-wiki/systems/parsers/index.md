# Parsers

## Purpose

Parsers turn raw CLI text into the section JSON that analysis, the report and the cockpit read. They are hand-written; ntc-templates is banned because Huawei, H3C and DPtech output on the installed models differs too much. Each vendor has a `basic` parser (identity, resources, interfaces) and a `standard` parser (stack, environment, alarms, clock). Vendor pages: [Huawei](huawei.md), [H3C](h3c.md), [DPtech](dptech.md).

## Contract

- **Input:** a dict of logical command name (`power`, `fan`, `logbuffer`, …) to text, containing only commands that succeeded. Not the CLI string.
- **Output:** plain dicts. A parser never raises on a format mismatch; unknown or missing values become `null`, `[]` or `0`.
- **Isolation:** parsers import only `aion.cli_reject`, `aion.thresholds` and `aion.parsers._common`. Command names they need beyond their defaults arrive as arguments (H3C `alarm_names`). Enforced by `tests/test_import_boundaries.py`.
- **Declared inputs:** every standard section writes an `inputs` map listing the commands it actually read, in fallback order. `load_day` compares that with `meta_standard.json` and raises `command_failed` when the command the parser would read did not deliver. Without `inputs`, a failed optional command would look like "no data".

`tests/test_lan125_regression.py` checks that every declared input exists in the vendor table and every name the parser reads is declared. `tests/test_lan154_regression.py` compares each standard fixture against a stored parse baseline (`tests/fixtures/*/standard_parse_baseline.json`).

## Shared helpers (`_common.py`)

`_common.py` holds no vendor syntax.

| Helper | Role |
| --- | --- |
| `output_text()` | `""` for a missing key or non-string |
| `env_source()` | Command name that supplied real power/fan/temperature text, or `None` for blank text or a "There is no … information" notice about the same kind. Becomes `source`; a section with text but no `source` raises `environment_unparsed` |
| `filter_recent_lines()` | Keeps lines within 24 h of the reference time, newest first whatever the buffer order. `sample` = first 8 (display), `events` = up to 200 (risk input). No parseable timestamps → `time_filter: none` and a `log_timestamps_unparsed` warning |
| `resolve_reference()` | "Now" for the 24 h window: explicit `now` (tests), else device clock, else local time |
| `alarms_payload()` | The shared `alarms` shape for all vendors |
| `section_inputs()` | Copies declared inputs into the JSON |

Timestamps without an offset use UTC+8.

## Fallback chains

A fallback is read only when the primary is **blank**, not when it fails to parse.

| Vendor | Section | Declared inputs |
| --- | --- | --- |
| Huawei | power / fans | `power` / `fan` |
| Huawei | temperature | `temperature`, then `health` only if `health` contains temperature rows |
| Huawei | alarms / traps / logs | `alarm_active` / `trapbuffer` / `logbuffer` (three separate sections) |
| H3C | power | `power`, then `power_supply` |
| H3C | fans / temperature | `fan` / `environment` |
| H3C | alarms / logs | the planned alarm chain (default `alarm`) / `logbuffer` |
| DPtech | power / fans | `power` or `fan`, then `environment` |
| DPtech | temperature | `environment` |
| DPtech | alarms / logs | none / `log` |
| all | ntp | Huawei, H3C: `ntp`, then `ntp_service`. DPtech: `ntp` |

A CPU/memory `display health` table is never a temperature source and is left out of `inputs.temperature`, so a failed `temperature` command still warns.

## Empty output is success

An accepted command with empty output is a valid zero: empty `alarm_active`, `NO alarm`, "There is no … information" are all silent. Only a failed command, or a blank primary followed by a failed fallback, warns. H3C alarms are stricter: a blank candidate gives `alarm_outcome=unevaluated`; only explicit no-alarm text or a recognised header without rows is a valid zero (`empty`). See [H3C](h3c.md).

## Fixtures

`tests/fixtures/` holds real captures in 17 directories, one per model and profile (Huawei S12700E, S5720, AC6005, USG9560; H3C S10506, S5120-EI, S5120-SI, S5130S, S9810; DPtech LSW6600, ADX3000). Standard directories carry a `PROBE_RESULTS.md` recording the probe. Fixtures must be real output, never invented or hand-edited.

## Entry points for modification

- New command read by a parser: add it to the vendor table in `src/aion/profiles/standard.py` **and** the parser's `*_INPUTS` map, with a `section` tag when the command belongs to exactly one section.
- New vendor: `<vendor>_basic.py` and `<vendor>_standard.py`, then a plugin ([Vendor plugin registry](../vendor-registry.md)).
- New parsed field: wire it into `load_day` or the risk engine in the same change, or it is a dead signal.
- Shared time or log helpers: `_common.py`, without vendor syntax.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/parsers/_common.py` | Shared helpers |
| `src/aion/parsers/{huawei,h3c,dptech}_{basic,standard}.py` | Vendor parsers |
| `src/aion/analysis/load_day.py` | Reads `inputs` and `nonblank` to raise `command_failed` |
| `tests/test_{huawei,h3c,dptech}_standard.py`, `test_huawei_basic_firewall.py`, `test_huawei_wlc.py`, `test_dptech_basic_switch.py` | Vendor tests |
