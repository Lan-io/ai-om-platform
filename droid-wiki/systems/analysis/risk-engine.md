# Risk engine

## Purpose

`src/aion/analysis/risk_engine.py` applies the P0 to P3 rules to each `DeviceRecord`. `src/aion/analysis/alarm_text.py` parses alarm and log lines into typed findings and writes the operator text. Both are deterministic and make no model calls. The authoritative rule text is `docs/reporting.md`. This page maps it to code. Neighbours: [day loading](day-loading.md), [Trends, age and backup](trends.md), [analysis index](index.md). For the user-facing view see [risk detection](../../features/risk-detection.md).

## Key abstractions

| Name | Role |
| --- | --- |
| `collect_risks(record, thresholds=)` | Returns `(risk rows, alarm lines)` for one device |
| `_risk(...)` | Builds a risk row with identity, `severity`, `code`, `problem`, `impact`, `recommendation`, `deduction` |
| `is_core_or_critical` | `role == "core"` or a `critical` tag |
| `AlarmFinding` | Parsed line: `kind`, `native_level`, `severity`, `deduction`, `entity`, text fields, `repeat_count` |
| `_KIND_SCORE` / `_LEVEL_SCORE` | Severity and deduction by alarm kind, falling back to native level |
| `Thresholds` | From `aion.thresholds.get_thresholds`: `cpu_p2_percent`, `cpu_p3_percent`, `mem_p2_percent`, `mem_p3_percent` |

## How it works

### Rule set as code

| Code | Level | Deduction | Condition |
| --- | --- | --- | --- |
| `collect_fail` | P0 | 20 | A profile has status `fail` and the device is core or critical |
| `collect_fail` | P1 | 8 | Same, other devices. One row lists every failed profile |
| `alarm_chassis_fail`, `alarm_power_fault` | P1 | 8 | Alarm or log line of that kind |
| `alarm_optical_invalid` | P1 | 6 | Optical module failed line |
| `env_power_fault` | P1 | 8 | Environment power state fault, unless an `alarm_power_fault` risk already exists |
| `env_fan_fault` | P1 | 8 | Environment fan state fault |
| `backup_missing` | P1 | 6 | `backup_applicable`, not `backup_present`, core or critical |
| `alarm_port_down`, `alarm_optical_rx_low`, `alarm_ospf_if_change` | P2 | 3 | Typed alarm or log line |
| `cpu_critical`, `mem_critical` | P2 | 5 each | Value at or above the P2 threshold |
| `temperature_abnormal` | P2 | 5 | `temperature.abnormal > 0` |
| `alarm_half_duplex` | P3 | 1 | Half-duplex line (dropped on access devices) |
| `alarm_other` | by native level | 6, 3 or 1 | Critical/Fatal/Error give P1, Major P2, Warning/Info and unknown P3 |
| `cpu_high`, `mem_high` | P3 | 2 each | At or above the P3 threshold but below P2 |
| `ntp_unsync` | P3 | 2 | `ntp_synchronized is False` |
| `backup_missing` | P3 | 2 | Same as above, non-critical device |

The module docstring in `risk_engine.py` says CPU and memory P2/P3 thresholds default to 90 and 80. Runtime values come from settings through `get_thresholds`. CPU and memory use `elif`, so a device gets at most one CPU row and one memory row.

Two points differ from a plain reading of `docs/reporting.md`. First, the doc's P3 row lists "empty power slot (INFO)", but `filter_planned_findings` drops every `power_absent` finding, so that case produces no risk row. The doc's own note says an empty slot is not recorded as a fault. Second, `alarm_other` can reach P1 when the line carries an ERROR or CRITICAL word, because `score_finding` falls back to `_LEVEL_SCORE` for kinds not in `_KIND_SCORE`. Treat the code as the truth here and report any doc drift.

### Alarm parsing

`parse_alarm_line` skips table headers (`Chassis Slot`, `Slot CPU`, `Level Info`) and any line containing `resumed`, `cleared` or `NODERESUME`. `classify_kind` matches keywords for half duplex, Rx power (not when resumed), power absent, power fault, chassis fail, OSPF interface change, optical invalid, optical remove, port down, otherwise `other`. Port-down matching covers Huawei, H3C and DPtech wording, including `接口…当前状态:down`. The level word comes from a Huawei `/hwXxx/Level/` triplet or a plain level word. `_entity` pulls the port or module name.

Active alarm samples are all parsed. Recent log lines are parsed too, but lines of kind `other` are discarded. Logs therefore add only typed events, not SNMP or SSH noise.

### Filters

`filter_planned_findings(findings, role)` drops:

- Half-duplex on `role == "access"`.
- All `power_absent` findings.
- Port down, optical remove or invalid, optical Rx low and half-duplex on a port that has a shutdown line (`PortDownReason=SHUTDOWN` or "administratively shutdown/down") elsewhere in the same input. Ports match by `normalize_ifname`.
- Port-down lines that are themselves admin shutdown.
- All `optical_remove` findings (empty slots are planned).
- Port-down or optical-invalid lines that mention an empty optic, unless the text also shows a real link fault (`PCS_HIGHBER`, `LOCAL_FAULT`, `CRC`, `LOS` and similar).
- `other` lines about an empty optic.

Interface state is trusted only from alarm and log text, never from a config snapshot.

### Merge rules

`collapse_port_repeats` merges `port_down` findings for the same normalized port into one finding, keeps one deduction and sets `repeat_count = N`. The title gains "（当日 N 次 up/down）". Then `group_findings` groups by kind. Each group becomes one risk row: same device and same kind merge, and the heaviest finding wins (`_heaviest_alarm` sorts by severity, then by higher deduction, so an ERROR line beats an earlier INFO line). The row lists `ports`, `sample`, `sample_full`, `sample_count` and `repeat_count`. `repeat_count` on the row is the largest per-port count. `sample_count` is the sum. Neither number is a deduction. A port-down row also lists `port_repeats` (`port`, `repeat_count`) in first-seen order. `brief_problem` for several Down ports states the port count and the summed event count, then up to four `name×count` labels. It does not put the first port's 「当日 N 次」 in front of the other names. One port still uses 「当日 N 次 up/down」 when that count is greater than 1. Every finding is also kept as a line in `alarm_lines`.

### Health score and level

Fleet health comes from `aion.health` (LAN-159): `healthy_devices` / `healthy_rate` count inspected devices with no P0–P2 row, and each roster row gets `device_score` = 100 − its own deductions (floor 0). Deductions are never summed across devices. `_risk_level` maps the worst severity to `CRITICAL`, `HIGH`, `MEDIUM` or `LOW`.

### Alarm text

`_KIND_COPY` holds a title, impact and recommendation per kind in Chinese. `_copy` appends "涉及 <entity>。" to the recommendation when an entity exists. `_recommendations` in `risk_engine.py` builds one line per risk as `<hostname>（<management_ip>）：<recommendation>`, de-duplicated. With no risks it returns a single "no escalation" line.

### Backup missing and NTP

Backup missing uses `backup_applicable and not backup_present`, set during [day loading](day-loading.md). It is a score input. `backup_status` (changed, unchanged) is not. NTP unsync reads `clock.json` `ntp_synchronized` and quotes `ntp_detail` in the problem text.

### Roster, counts and charts

`_roster_row` builds one row per inspected device (`attempted` or has a data dir). It carries both profile statuses and their sources, backup fields, CPU and memory, risk count, worst severity, parse warning count and `outcome`. `counts` has fail, alarm, resource-high, NTP, backup-missing and outcome totals. `_charts` makes two series, an outcome split (ok, fail, alarm, other, parse warning) and a severity count. `top_cpu` and `top_memory` list the top 10 devices (`TOP_N`).

## Integration points

- Input: `DaySnapshot` from [day loading](day-loading.md).
- After scoring, `analyze_day` calls the steps on [Trends, age and backup](trends.md).
- Output shape is consumed by [the report renderer](../report.md).
- Thresholds: `src/aion/thresholds.py`.

## Entry points for modification

- Change a deduction: edit the `DEDUCTION_*` constant, or the tuple in `_KIND_SCORE`. Then update `docs/reporting.md`. Do not restore `active_count > 0 → P1`.
- Add a filter: extend `filter_planned_findings`. Keep planned shutdown, empty optic and access half-duplex behaviour.
- Tests to run: `tests/test_daily_report.py`, plus analysis tests under `tests/`.

## Key source files

| File | Purpose |
| --- | --- |
| `src/aion/analysis/risk_engine.py` | `collect_risks`, `analyze_day`, score, roster, charts |
| `src/aion/analysis/alarm_text.py` | Parsing, kind scores, filters, merge, text |
| `src/aion/thresholds.py` | CPU and memory thresholds |
| `docs/reporting.md` | Authoritative risk semantics |
