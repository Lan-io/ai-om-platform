# Complexity hotspots

Active contributors: LanPZ, Lan-io

## Purpose

This page lists the largest files and says whether splitting them would help. Line counts were measured with `[System.IO.File]::ReadAllLines(...).Count`, which includes blank lines. `Measure-Object -Line` skips blanks and gives lower numbers. Compare with [by the numbers](../by-the-numbers.md).

## Source files

| File | Lines | Why it grew | Split advisable? |
| --- | --- | --- | --- |
| `src/aion/ssh/client.py` | 969 | Legacy algorithm fallback, host key checks, prompt and paging handling and truncation live in one client. See [SSH session](../systems/ssh-session.md). | Maybe. Tests in `tests/test_ssh_client.py` are the safety net. Split along host key policy, shell I/O and key loading. |
| `src/aion/cockpit/read_model.py` | 847 | One read model builds overview, day, history and device views. | Probably, by view. Keep the shared mapping in one place. |
| `src/aion/collect.py` | 835 | Eligibility, batching, meta writing, backup and CLI in one module. | Maybe. Separate CLI from the collection loop. |
| `src/aion/analysis/load_day.py` | 820 | Merges summary, meta, parsed data and warnings into one day object. | Cautious. Many analysis rules depend on its order. |
| `src/aion/cockpit/index.py` | 693 | SQLite schema, rebuild and queries together. | Low priority. |
| `src/aion/analysis/risk_engine.py` | 671 | P0-P3 rules with the filters from `docs/reporting.md`. | Keep together while rules still change. |
| `src/aion/registration/assemble.py` | 578 | Row assembly for the registration workbook. | Low priority. |
| `src/aion/parsers/dptech_standard.py` | 494 | DPtech output varies a lot by model. Largest parser. | Split by section only if a second DPtech family needs more branches. |

## Test files

| File | Lines | Note |
| --- | --- | --- |
| `tests/test_lan123_regression.py` | 1678 (about 76 KB) | Contract lock for the analysis rules. Deliberate. |
| `tests/test_daily_report.py` | 1652 (about 76 KB) | Report contract. |
| `tests/test_lan125_regression.py` | 1353 (about 59 KB) | Contract lock for batch-eligibility handling. |

These are the largest files in the repo. They are on purpose: `AGENTS.md` forbids deleting tests to clear failures. The size makes review slow. One option is to group by feature (environment, alarms, trends) into several files, without changing any assertion. See [testing](../how-to-contribute/testing.md).

## Where risk concentrates

Parsing logic is the deepest risk. It depends on vendor text that the team cannot change, and gaps are tracked in [open follow-ups](todos-and-fixmes.md). See [parsers](../systems/parsers/index.md).

## Suggested order

1. Split test files first. No runtime risk.
2. Split `read_model.py` by view.
3. Leave `risk_engine.py` and `load_day.py` until the open F-5, F-6 and B-items settle.

Back to [index](index.md).
