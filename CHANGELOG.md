# Changelog

All notable changes to `AI-OM-Platform` are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

---

## [Unreleased]

### Documentation Refactoring & Agent Protocol Hardening (2026-10-07)
- **Hot/Cold Decoupling**: Archived Phase 0-5 historical decisions and completed checklist into `docs/archive/progress-phase0-5.md`. Slashed `PROGRESS.md` overhead by ~80% while migrating it to concise technical English.
- **Deduplication**: Eliminated repetitive ticket lists across `AGENTS.md`, `PROJECT.md`, and `PROGRESS.md`.
- **Agent Lifecycle Protocol**: Enforced mandatory concise English documentation sync (`PROGRESS.md` & `CHANGELOG.md`) and testing verification in `AGENTS.md` before PR submission or task completion.
- **LAN-123 Guardrails**: Documented pitfalls and non-negotiable contract constraints for SQLite WAL mode and memory optimization in `PROGRESS.md`.

### LAN-121: Parser Fields, Dead Code & Doc Calibration (2026-09-28)
- **Huawei Alarm Severity**: Extract `max_severity` from structured alarm rows; keep null for DPtech (no standalone alarm command). Scoring continues based on raw alarm text without changing P0-P3 classifications.
- **Huawei Interface Brief**: Sum `inErrors` and `outErrors` only when columns exist in header; null otherwise.
- **DPtech Power Status**: Preserved `Abnormal` power status as faulty in registration sheet rather than empty slot.
- **Risk Engine Cleanup**: Score deductions strictly decrement `deduction`; removed unreachable score fallbacks and unused CPU/memory percentage aliases.
- **DPtech Temperature Unification**: Shared default threshold with `thresholds.temp_abnormal_c` (70°C). Parsers do not read `settings.yaml`.
- **Environment & Ignores**: Added `config/license.json` to `.cursorignore`. Retained `资料库/**/*.md` indexing. Documented sequential catch-up procedure for office network reconnections.

---

## [Phase 6: Hardening & Packaging] - 2026-09-18 to 2026-09-22

### LAN-109: Idle Timeout Partial Buffer Capture (2026-09-22)
- Saved partial buffer received before idle timeout to raw file alongside `[collect error]`.
- Enforced a hard truncation cap of 65536 UTF-8 bytes to prevent unbounded disk writes.
- Recorded truncated buffer length in `bytes` metadata. Failed commands never write to `backups/`.

### LAN-108: Daily Report Incomplete Batch Handling (2026-09-22)
- Marked profile batch as "incomplete" if `summary_<profile>.json` is missing but `meta_<profile>.json` files exist.
- Kept uncollected devices in the `data` column without fabricating successful collection stats.

### LAN-107: SSH Read Loop Pagination Echo Handling (2026-09-22)
- Prevented pagination echoes (CSI/ESC, C0 controls, padding spaces, backspaced bytes) from resetting the idle timer in `_read_until_prompt`.
- Guaranteed continuous configuration streams reset timeout on actual payload bytes without an arbitrary wall-clock ceiling.

### LAN-112: PowerShell Batch Wrapper Robustness (2026-09-22)
- Replaced `$ErrorActionPreference = Stop` combined with stderr redirection in `scripts/run_*.ps1` with Continue and `python -u`.
- Prevented benign Python stderr messages from aborting batch execution early. Preserved Python exit codes.
- Ensured index rebuild continues on registration exit code 1.

### LAN-74: Offline Licensing Hook (2026-09-18)
- Added offline licensing verification via `config/license.json` (gitignored) and `config/license.example.json`.
- Defaulted to `license.required=false`. Checked local expiration date without network calls or hardware lock-in.

### LAN-72: Program Root & Data Root Separation (2026-09-18)
- Introduced `aion.config.resolve_data_root()` to decouple runtime data (`raw/`, `data/`, `reports/`, `backups/`, `logs/`, `cockpit.sqlite`) from repository code.
- Supported `AION_DATA_ROOT` environment variable and `paths.data_root` in settings, falling back to repository root.

### LAN-73: Windows Machine Migration Documentation (2026-09-18)
- Added step-by-step procedures in `docs/ops-windows-migrate.md` for migrating to a new Windows machine.
- Emphasized git clone, Python venv setup, copying runtime data, and `--all-days` SQLite index rebuild without installing Node.js.

---

## [Phase 5: Cockpit V2 Local Workbench] - 2026-09-15 to 2026-09-18

### LAN-67: Full Cockpit Verification & Acceptance (2026-09-18)
- Verified all 6 acceptance criteria via `verify-cockpit` on `http://127.0.0.1:8766/`: overview counts, 14-day matrix, attention list, device detail trends with clock fallback, 6-level daily inspection filtering, and scheduled non-daemon services. All PASS.

### LAN-79: Track Pre-built Frontend in Git (2026-09-18)
- Bundled `frontend/dist/` into repository tracking, enabling target collection machines to run the cockpit without Node.js or npm dependencies.

### LAN-69 & LAN-71: Cockpit Behavior & Data Quality Contracts (2026-09-18)
- Added `tests/test_cockpit_behavior.py` to freeze API error handling, missing-day fallbacks, and export restrictions.
- Added data quality attributes (`clock_unreliable`, NTP details) to `DeviceDay` read models.

### LAN-70: Scheduled Index Rebuild (2026-09-18)
- Integrated `rebuild_cockpit_index.py` into the end of `scripts/run_registration_daily.ps1` at 04:15.

### LAN-48 to LAN-54: Cockpit V2 Read Model & UI Implementation (2026-09-17)
- Implemented read models (`DaySummary`, `DeviceDay`, `RiskEvent`) and stdlib HTTP server on `127.0.0.1:8766`.
- Built modern offline UI in `frontend/` (React + TypeScript + Vite + ECharts) covering Dashboard overview, Device detail drill-down, and Daily inspection views.
- Revoked obsolete LAN-45/LAN-46 prototype via LAN-47.

### LAN-40 & LAN-44: Architecture Lock & SQLite Derived Index (2026-09-15)
- Locked deployment to single Windows machine architecture.
- Added read-only SQLite derived index in `data/cockpit.sqlite` via `sqlite3`.

---

## [Phase 0 — Phase 4] - 2026-08-14 to 2026-09-15

- Initialized project scaffolding, device inventory (`docs/device-inventory.json`), and SSH engine.
- Implemented and froze `basic` profile; added `standard` profile for Huawei, H3C, and DPtech devices.
- Built analysis engine, risk evaluation, and automated daily reporting (HTML/JSON) and asset registration (Excel).
- Automated daily batch execution via Windows Task Scheduler.
- Complete historical details archived in [`docs/archive/progress-phase0-5.md`](docs/archive/progress-phase0-5.md).
