# Testing

Active contributors: LanPZ, Lan-io

## Purpose

How the test suite is laid out, how to run the part you need, and the integrity rules. The suite is plain pytest: 40 files,
about 17,400 lines, about 620 tests. There is no separate test framework (`AGENTS.md`: "不另造测试框架"). Process
context is on [How to contribute](index.md) and [Development workflow](development-workflow.md).

## Running tests

```powershell
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m pytest tests/test_ssh_client.py
.venv\Scripts\python.exe -m pytest tests/test_lan125_regression.py -k trapbuffer
```

Run the module's set while you work, then the full suite before commit. The definition of done needs 100% pass.

## Per-module regression map

From `AGENTS.md` "Testing & QA":

| Changed area | Run |
| --- | --- |
| `src/aion/ssh/` | `tests/test_ssh_client.py` |
| `src/aion/profiles/` | profile and collection tests (`tests/test_collect_cli.py`, vendor tests) |
| `src/aion/parsers/` | vendor fixture tests: `tests/test_huawei_standard.py`, `tests/test_huawei_basic_firewall.py`, `tests/test_huawei_wlc.py`, `tests/test_h3c_standard.py`, `tests/test_dptech_standard.py`, `tests/test_dptech_basic_switch.py` |
| `src/aion/analysis/` and `src/aion/report/` | `tests/test_daily_report.py` (the largest file, about 76 KB), `tests/test_thresholds.py` |
| `src/aion/registration/` | `tests/test_registration.py` |
| `src/aion/cockpit/` | `tests/test_cockpit_*.py` (api, index, day, device, dashboard, density, polish, quality, migrate, offline runtime) |

Others: `tests/test_vendor_registry.py`, `tests/test_inventory_config.py`, `tests/test_data_root.py`,
`tests/test_license.py`, `tests/test_cleanup.py`.

## Per-ticket regression files

Hardening tickets get their own file named after the ticket: `tests/test_lan123_regression.py`,
`tests/test_lan124_regression.py`, `tests/test_lan125_regression.py`, `tests/test_lan127_regression.py`,
`tests/test_lan130_recovery.py`, `tests/test_lan132_pager.py`, `tests/test_lan144_regression.py`,
`tests/test_lan146_regression.py`, `tests/test_lan147_regression.py`. Each pins the cases found in review: for
example `test_lan123_regression.py` covers transient SQLite lock versus confirmed corruption, readonly mode and schema
migration; `test_lan125_regression.py` covers false-healthy paths in the report; `test_lan130_recovery.py` pins the
recovery coordinator and the wrapper pipeline lock. When you fix a bug in one of those areas, add the case to the
matching file or start a new `test_lanNNN_regression.py`. See [Risk engine](../systems/analysis/risk-engine.md),
[SQLite index](../systems/cockpit/sqlite-index.md) and [Missed-window recovery](../systems/recovery.md).

## Fixture-driven parser tests

`tests/fixtures/` holds real device output, one directory per model and profile (15 directories: Huawei S5720, S12700E,
AC6005, USG9560; H3C S5120EI, S5120SI, S5130S, S9810, S10506; DPtech LSW6600 and ADX3000; basic and standard variants). Parser tests
load these files and assert on the structured result. Rules:

- Real output only. Do not fabricate or hand-edit device text.
- A new parser follows the existing fixture pattern.
- A parser change means re-checking the vendor's fixtures and regression tests.

See [Parsers](../systems/parsers/index.md).

## Frontend: source-assertion tests

The built frontend is not tested with a browser. `tests/test_cockpit_frontend.py` and `tests/test_cockpit_behavior.py`
assert on the frontend source and built output. Playwright is banned as a dependency. Real-browser acceptance is
the manual `verify-cockpit` skill, see [Debugging](debugging.md) and
[Cockpit workbench](../features/cockpit-workbench.md).

## Deterministic dates and temp roots

Tests build their data under a temporary root and never touch the real data tree. Collection entry points
(`collect_one`, `collect_batch`) take an explicit day. An explicit day must equal the local today, so
tests that need a fixed day patch `aion.cli._local_today`. Patching `datetime.date.today` does not work (the built-in
type cannot be patched), which is why the helper exists. See `tests/test_lan127_regression.py`.

Data-root behavior is covered by `tests/test_data_root.py`; see
[Licensing and data root](../features/licensing-and-data-root.md).

## Integrity rules

From `AGENTS.md`:

- Do not change a test to fit a wrong implementation.
- Do not delete a test to make a failure go away.
- Do not fabricate device output.
- Fix a bug with a test that reproduces it.
- Check what an existing test already covers before changing existing behavior.

Also run pyright, which is expected to report 0 errors ([Tooling](tooling.md)). More conventions:
[Patterns and conventions](patterns-and-conventions.md). First run: [Getting started](../overview/getting-started.md).
