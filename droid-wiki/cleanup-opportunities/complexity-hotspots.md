# Complexity hotspots

Active contributors: LanPZ, Lan-io

## Purpose

This page lists the largest files and says whether splitting them would help. Line counts include blank lines (the same count as [by the numbers](../by-the-numbers.md)).

## Source files

| File | Lines | Why it grew | Split advisable? |
| --- | --- | --- | --- |
| `src/aion/ssh/client.py` | 1,217 | Legacy algorithm fallback, host key checks, the visible-screen prompt and pager reader, and truncation live in one client. See [SSH session](../systems/ssh-session.md). | Maybe. `tests/test_ssh_client.py` and `tests/test_lan132_pager.py` are the safety net. Split along host key policy, shell I/O and key loading. |
| `src/aion/cockpit/read_model.py` | 847 | One read model builds overview, day, history and device views. | Probably, by view. Keep the shared mapping in one place. |
| `src/aion/collect.py` | 835 | Eligibility, batching, meta writing, backup and CLI in one module. | Maybe. Separate CLI from the collection loop. |
| `src/aion/analysis/load_day.py` | 820 | Merges summary, meta, parsed data and warnings into one day object. | Cautious. Many analysis rules depend on its order. |
| `src/aion/parsers/h3c_standard.py` | 741 | Several H3C environment layouts (power, fan-tray and temperature tables across models) in one parser. | Cautious. Sections share `_iter_multiline_units`; split by section only with new fixtures. |
| `src/aion/analysis/risk_engine.py` | 696 | P0-P3 rules with the filters from `docs/reporting.md`. | Keep together while rules still change. |
| `src/aion/cockpit/index.py` | 693 | SQLite schema, rebuild and queries together. | Low priority. |
| `src/aion/registration/assemble.py` | 578 | Row assembly for the registration workbook. | Low priority. |
| `src/aion/analysis/alarm_text.py` | 558 | Alarm and log line parsing, filters and operator text. | Maybe. Split filters from parsing. |
| `src/aion/recovery/coordinator.py` | 508 | Orchestration, watch loop and stage logging in one coordinator. | Low priority while it is not deployed. See [Recovery](../systems/recovery.md). |

## Test files

| File | Lines | Note |
| --- | --- | --- |
| `tests/test_lan123_regression.py` | 1,678 (about 76 KB) | Contract lock for the analysis rules. Deliberate. |
| `tests/test_daily_report.py` | 1,652 (about 76 KB) | Report contract. |
| `tests/test_lan130_recovery.py` | 1,474 (about 63 KB) | Recovery coordinator and wrapper lock contract. |
| `tests/test_lan125_regression.py` | 1,353 (about 59 KB) | Contract lock for batch-eligibility handling. |

These are the largest files in the repo. They are on purpose: `AGENTS.md` forbids deleting tests to clear failures. The size makes review slow. One option is to group by feature (environment, alarms, trends, recovery stages) into several files, without changing any assertion. See [testing](../how-to-contribute/testing.md).

## Where risk concentrates

Parsing logic is the deepest risk. It depends on vendor text that the team cannot change, and gaps are tracked in [open follow-ups](todos-and-fixmes.md). See [parsers](../systems/parsers/index.md).

## Suggested order

1. Split test files first. No runtime risk.
2. Split `read_model.py` by view.
3. Leave `risk_engine.py` and `load_day.py` until the open F-5, F-6 and B-items settle.

Back to [index](index.md).
