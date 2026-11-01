# Risk detection and health scoring

## Purpose

Each day the platform turns collected data into a short list of risk rows and one health score. Rules are authoritative in `docs/reporting.md`; the implementation and the exact rule table with codes are on [Risk engine](../systems/analysis/risk-engine.md). Everything is deterministic and offline.

## Levels at a glance

"Core or critical" means `role = core` or `critical` in the inventory `tags`.

| Level | Typical causes | Deduction |
| --- | --- | ---: |
| **P0** | Collection failed on a core or critical device | 20 |
| **P1** | Collection failed elsewhere; chassis or power fault; environment power/fan state Fault/Fail/Abnormal/Error; optical module failure; missing backup on a core/critical device | 6–8 |
| **P2** | Unplanned port down; low optical RX; CPU or memory ≥ P2 threshold (default 90 %); abnormal temperature | 3–5 |
| **P3** | CPU or memory ≥ P3 threshold (default 80 %); NTP not synchronised; missing backup elsewhere; half-duplex on non-access devices; other Warning/INFO alarms | 1–2 |

- Fleet metric (LAN-159): `healthy_rate` = inspected devices with no P0–P2 row / inspected, floored percent (`healthy_devices` is the count). `inspected[].device_score` = 100 − that device's deductions, floor 0. Deductions are never summed across devices.
- `risk_level`: any P0 → `CRITICAL`, any P1 → `HIGH`, any P2 → `MEDIUM`, else `LOW`.
- Alarms are scored by their own kind and level. The old rule "any active alarm → P1" is gone and must not return.
- Thresholds live under `thresholds:` in `config/settings.yaml`; changing them does not recompute files already written.

## Never a risk

- Ports with `PortDownReason=SHUTDOWN` or administratively down, and module events on those ports.
- Empty optical slots and absent power supplies (planned spares).
- Half-duplex on `role = access` devices.
- Config changes (`backup_status = changed`). Only a *missing* backup deducts.
- Parse warnings (`command_failed`, `environment_unparsed`, …). They are shown as 解析提示 and set `outcome = parse_warning`, but never deduct.

## Merging

- Same device + same kind → one row, one deduction; the heaviest alarm in the group sets level and deduction.
- Repeated up/down on one port → one row, text "当日 N 次 up/down".
- Several ports down → still one row; the text gives the port count, the summed events and up to four `name×count` labels.
- Different problems on one device stay separate rows, sorted P0 → P3, then hostname.

## Cross-day labels

Today's rows are matched to yesterday's `analysis.json` by device + code (+ normalised port for port risks).

| Label | Meaning |
| --- | --- |
| 新增 | New today |
| 历史未恢复 / 连续 N 天 | Present yesterday too; `consecutive_days` = yesterday + 1 |
| 今日消失 | Present yesterday, gone today |

Age comes from the chain of reports on the collector, never from the device clock. An NTP-unsynced device keeps its age but hides "设备记录时间". A missing or broken previous report sets `trend.available = false` and the report is still written.

## Where it shows

| Surface | Content |
| --- | --- |
| `daily_inspection.html` | Score, level, outcome charts, risk table with trend column, alarm text, recommendations naming host and management IP |
| `registration.xlsx` | Per-device worst level and exception summary; separate 解析提示 column |
| Cockpit | Same `analysis.json`, per day and over 14 days |
| `analysis.json` | Machine-readable result ([Data models](../reference/data-models.md)) |

## Entry points for modification

- Levels, deductions, filters: `src/aion/analysis/risk_engine.py` and `alarm_text.py`, together with `docs/reporting.md` and its tests. Do not change P0–P3 semantics without an owner decision.
- Trend and age: `day_trends.py`, `risk_age.py`.
