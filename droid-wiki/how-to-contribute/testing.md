# Testing

Plain pytest, no custom framework: 44 test files, about 20k lines, 701 tests. Tests build data under temporary roots and use fake SSH channels and clocks; none touches a device or the real data tree.

## Commands

```powershell
.venv\Scripts\python.exe -m pytest tests                       # full suite
.venv\Scripts\python.exe -m pytest tests/test_ssh_client.py    # one module
.venv\Scripts\python.exe -m pytest tests/test_lan125_regression.py -k trapbuffer
.venv\Scripts\python.exe -m pyright src tests                  # type check, 0 errors
powershell -File scripts/lint_markdown.ps1                     # project docs, 120 columns
```

CI (`.github/workflows/ci.yml`) runs the first and fourth commands on every push to `main` and every PR, on `windows-latest` with Python 3.11, from a `.venv` with pinned pytest and pyright. Windows is required: the pipeline lock uses `kernel32`, and `pyrightconfig.json` targets Windows.

## Regression map

| Changed area | Run at least |
| --- | --- |
| `aion/ssh/` | `test_ssh_client.py`, `test_lan132_pager.py` |
| `aion/collect.py`, `aion/cli.py` | `test_collect_cli.py`, `test_lan127_regression.py`, `test_p3t9_correctness.py` |
| `aion/profiles/`, `aion/vendors/` | `test_vendor_registry.py`, `test_lan149_regression.py`, `test_lan154_regression.py`, `test_import_boundaries.py` |
| `aion/parsers/` | `test_huawei_standard.py`, `test_huawei_basic_firewall.py`, `test_huawei_wlc.py`, `test_h3c_standard.py`, `test_dptech_standard.py`, `test_dptech_basic_switch.py`, `test_lan125_regression.py`, `test_lan147_regression.py`, `test_lan148_regression.py` |
| `aion/analysis/`, `aion/report/` | `test_daily_report.py`, `test_thresholds.py`, `test_lan123_regression.py`, `test_lan124_regression.py`, `test_lan144_regression.py`, `test_lan146_regression.py` |
| `aion/registration/` | `test_registration.py` |
| `aion/cockpit/`, `frontend/` | `test_cockpit_*.py` |
| `aion/recovery/`, wrappers | `test_lan130_recovery.py` |
| config, inventory, license, data root, cleanup | `test_inventory_config.py`, `test_license.py`, `test_data_root.py`, `test_cleanup.py` |

Hardening tickets get their own `test_lanNNN_regression.py`, pinning the cases found in review. Add a new case to the matching file, or start a new one.

## Architecture tests

Some tests guard structure rather than behaviour; the full list is on [Architecture § 9](../overview/architecture.md#9-architectural-invariants-and-their-guards).

- `test_import_boundaries.py` scans every `import` with `ast` (including function-level and `TYPE_CHECKING` imports): parsers may not import `profiles`, `vendors`, `collect` or `ssh`; only the allowlisted cycles may exist; allowlist entries must not go stale.
- `test_lan125_regression.py` checks that parser-declared inputs exist in the command tables and that every name a parser reads is declared.
- `test_lan154_regression.py` compares each standard fixture with its stored `standard_parse_baseline.json`.

## Fixtures

`tests/fixtures/` holds real device output, 17 directories by model and profile. Rules:

- Real captures only. Never invent or hand-edit device text, and never put a synthetic sample in a real model's directory.
- A parser change re-checks that vendor's fixtures and regression tests.
- Line endings may be normalised by checkout; comparisons use normalised text.

## Dates, roots and wrappers

- `datetime.date.today` cannot be patched on 3.11; tests patch `aion.cli._local_today`.
- Data-root behaviour runs under temp roots (`test_data_root.py`); CI pins long-form `TEMP` because short 8.3 paths break path comparisons.
- Wrapper lock tests copy `run_basic_all.ps1` and `_pipeline_lock.ps1` into a temp repo. Never execute source-tree `scripts/run_*.ps1` from a test: holding the real lock makes a production stage exit 3.

## Frontend

No browser tests and no Playwright (banned). `test_cockpit_frontend.py`, `test_cockpit_deck.py`, `test_cockpit_api.py` and `test_cockpit_quality.py` assert on the API, the read-model contracts, the static host and the committed `dist`. Real-browser acceptance is manual (the old `verify-cockpit` skill was removed with the first workbench in LAN-155).

## Integrity rules

From `AGENTS.md`: fix a bug with a test that reproduces it; check existing coverage before changing behaviour; never change a test to fit a wrong implementation; never delete a test to clear a failure; never fabricate device output.

## Type checking

`pyrightconfig.json` is the only type configuration (Pylance and the CLI both read it). Paramiko internals missing from stubs are wrapped in `cast(Any, ...)` or `# type: ignore[attr-defined]` with a reason. Never leave a `reportAttributeAccessIssue`, and never lower `typeCheckingMode` globally.
