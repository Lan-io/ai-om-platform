# Open follow-ups

Active contributors: LanPZ, Lan-io

## Purpose

`rg "TODO|FIXME|HACK" src` returns nothing. The project does not leave markers in code. Open work lives in `PROGRESS.md` under "Next Steps" and in Linear tickets. That list is the real backlog, and it is below. Items come from `PROGRESS.md` lines 29-34, 83 and 144-152.

See also [pitfalls](../background/pitfalls.md), [risk detection](../features/risk-detection.md) and [scheduling](../features/scheduling.md).

## Parser coverage (F-4)

All of these are guarded on purpose. The parser emits an `environment_unparsed` warning instead of guessing, so a gap is visible and does not read as healthy.

| Device family | Unparsed format |
| --- | --- |
| Huawei S9810 | `Fan-tray` and `PowerID` tables |
| H3C S5120 | `SlotNo` temperature table |
| H3C S5120-SI | `hotspot` output without a slot column |
| Huawei AC6005 | `Slot 0: Fan 0 is normal.` and the `PWRI` row |
| USG9560 | `Slotid` and `No Present mode State` tables |
| H3C S5130S | `PowerID` table |

Fix path: add a fixture from real output, extend the parser, keep the warning for other shapes. See [parsers](../systems/parsers/index.md).

## Analysis and risk

| ID | Item | Impact |
| --- | --- | --- |
| F-5 | H3C multi-chassis `display alarm` header (`Chassis Slot CPU Level Info`) counts as an active alarm. The column shift leaves `max_severity` null. | Scoring is not affected, because `alarm_text` still classifies the ERROR row. |
| F-6 | `alarm_max_severity` is loaded but not used by scoring. | Dead signal until wired in or dropped. |
| F-9 | Cockpit shows P1 as 中风险 while the report says HIGH. | Copy and mapping review pending. |
| B5 | `alarm_text` power and fan "failed" keywords. | Needs a P-level decision. |
| B6 | Trend marks `resolved` when today's source failed. | Open. |
| B7 | A single-device rerun is not reflected when a summary row exists. | Open. Summary rows win over newer meta. |

## Operations

| ID | Item | Note |
| --- | --- | --- |
| F-8 | `StartWhenAvailable=True` is set and is not ordered catch-up. Same-second starts on 2026-09-25, 2026-09-26, and 2026-10-08 overlapped before the pipeline lock. A busy lock now exits 3 and skips the stage. | The recovery coordinator is not registered. `config/recovery.yaml` is not created. Do not add an end boundary. Not an approval to catch up. |
| Batch eligibility | Devices an interrupted batch never reached have no `meta_<profile>.json` and get no row status. | Needs inventory-based eligibility in analysis. |
| Report regeneration | Report-only regeneration for 2026-10-08 awaits authorization. | No historical re-collection. |
| dev-05 | `show running-config` idle-timed out at 300s on 2026-10-13, 2026-10-14, and 2026-10-16. | The stored raw shows an erased pager that hid the redrawn prompt. The reader on main judges the visible screen. Synthetic tests do not prove the live miss is gone. |

## Needs live data or an ops call

- S12700E fan fault semantics.
- What Huawei `NotSupply` means.

Both need real raw output or an ops decision. Do not change parsers from guesses. See [testing](../how-to-contribute/testing.md) for the fixture rules.
