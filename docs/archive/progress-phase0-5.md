# Historical Progress & Decisions (Phase 0 — Phase 5)

This document archives historical development progress, architectural decisions, and completed tasks for Phases 0 through 5 of `AI-OM-Platform`.
Active work continues in [`PROGRESS.md`](../../PROGRESS.md).

---

## 1. Phase 5 Decisions (Cockpit V2 & Local Workbench)

### LAN-67: Cockpit Acceptance Verification (2026-09-18)
- Ran full test using `verify-cockpit` on `http://127.0.0.1:8766/` against LAN-67 6 acceptance criteria:
  1. Home overview 4 counts
  2. 14-day history matrix date/color alignment
  3. Attention list matching daily report / registration
  4. Device detail unreliable clock handling & collection date x-axis
  5. Daily inspection 6-level filter & HTML/XLSX export only
  6. 4 scheduled batch jobs & non-daemon 8766 service
- All 6 criteria marked `PASS`. Total inventory verified against enabled inventory (`counts.inventory_total = 22`).
- Phase 5 officially closed. Test artifacts preserved in `temp/verify-cockpit/` (gitignored).

### LAN-79: Bundle Frontend Dist in Repo (2026-09-18)
- Committed `frontend/dist/` (including `index.html`) directly into git repository.
- Collection machine only pulls code, creates `.venv`, and runs `run_cockpit_api.ps1` without installing Node.js or running `npm build`.
- `.gitignore` adjusted to `/dist/` (repo root Python build output only), leaving `frontend/dist` tracked.

### LAN-69: Cockpit Behavior & Contract Tests (2026-09-18)
- Locked down cockpit behaviors via `tests/test_cockpit_behavior.py`:
  - Date defaults to today; invalid dates return 400 `invalid_date` instead of 500.
  - Missing days return `day_status=no_data` with counts null (not 0).
  - Unknown device returns 404 `unknown_device`.
  - Exports restricted to existing HTML and XLSX; missing exports return 404 `export_missing`.
- Frontend runs without browser dependencies in CI/test suites.

### LAN-71: Data Quality Fields in Contract (2026-09-18)
- Added device-level `clock_unreliable` and `device_recorded_time` to `DeviceDay`.
- Transferred NTP key names directly from `analysis.json` without modifying scoring logic.
- Preserved `parse_warning` / `parse_warnings` semantics.

### LAN-70: Index Generation into Daily Registration (2026-09-18)
- `scripts/run_registration_daily.ps1` triggers `rebuild_cockpit_index.py` after generating registration sheet.
- Rebuild still runs on registration failure (only skipped if CLI arguments are invalid, exit code 2).
- Does not register a 5th scheduled task; SQLite remains a derived cache layer.

### LAN-68: Offline Runtime Delivery (2026-09-17)
- Added `docs/ops-windows-cockpit.md` and optional wrapper `scripts/run_cockpit_api.ps1`.
- Production runs Python stdlib HTTP server binding only to `127.0.0.1:8766`. Node.js is never installed on target machines.

### LAN-54: Cockpit Density Optimization (2026-09-17)
- Enhanced matrix headers with day numbers and month transition indicators.
- Added sidebar status/inventory filters and 6 fixed home widgets.

### LAN-53: Frontend Polish (2026-09-17)
- Date selection synchronized across all three views (`?date=`).
- Matrix occupies the primary viewport fold. Removed redundant first-level navigation.

### LAN-52: Daily Inspection View (`/day`) (2026-09-17)
- Filter by status (All / P0 / P1 / P2 / P3 / Collect Failed), device list drill-down, and archive export.
- CPU/Memory null rendered as "—" rather than 0.

### LAN-51: Device Detail View (`/device/:id`) (2026-09-17)
- Shows device identity, resource metrics, 14-day trend charts, risk events, NTP status, and active alarms.
- Uses collection date as x-axis when clock is unreliable.

### LAN-50: Dashboard Overview (`/`) (2026-09-17)
- Today summary cards, status counts breakdown, attention list, 14-day status matrix, and backup summary.

### LAN-49: Frontend Foundation (2026-09-17)
- Scaffolded `frontend/` with React, TypeScript, Vite, and ECharts. Built assets served by Python HTTP server.

### LAN-48: Cockpit Read Model & API Contract (2026-09-17)
- Implemented read models: `DaySummary`, `DeviceDay`, `RiskEvent`.
- Bound stdlib HTTP server to `127.0.0.1`.
- Defined status enums: `healthy | info | warning | critical | collect_failed | not_run | no_data | parse_warning`.

### LAN-47: Rollback of Experimental Web Cockpit (2026-09-17)
- Revoked previous merged cockpit prototypes from LAN-45 and LAN-46 (`run_cockpit.py` on port 8765).
- Retained LAN-44 SQLite index layer (`index.py`, `queries.py`, `cli.py`, `rebuild_cockpit_index.py`).
- Locked V2 architecture: offline read-only workbench, stdlib HTTP + `frontend/dist`, no Node/external network/SSH/LLM in runtime.

### LAN-40 & P5T0: Architecture Lock to Single Windows Machine (2026-09-15)
- Standard deployment model: Single Windows machine hosting collection, raw data source, daily reporting, and cockpit index.
- Superseded legacy dual-machine model (collector pushing to Linux/Kylin VM via API).
- Scope: Operations status, daily inspection, network overview, historical query & export. No real-time Zabbix monitoring, no topology.

### LAN-44 & P5T1: Read-only SQLite Derived Index (2026-09-15)
- SQLite index (`data/cockpit.sqlite`) is strictly a derived read cache; the ground truth remains the filesystem directories (`data/`, `reports/`, `backups/`, `logs/`).
- Standard library `sqlite3` only.

---

## 2. Phase 0 — Phase 4 Historical Decisions

### Specification Layering & Source of Truth (2026-09-02)
- Agent behavior guidelines are governed by repo root `AGENTS.md`.
- Command tables, directory layouts, and reporting rules are governed by `docs/profiles.md`, `docs/conventions.md`, and `docs/reporting.md`.
- Task tracking source of truth is Linear (`Lan-io/ai-om-platform`), not Notion.

### Profile & Dependencies Lockdown (2026-08-14 — 2026-08-19)
- **Basic Profile Frozen**: No new commands or extensions may be added to the basic profile command table.
- **Paramiko Pinning**: Pinned to `>=3.5,<4`.
- **No Netmiko / No ntc-templates**: Handcrafted parsers for Huawei, H3C, and DPtech.
- **Reporting Invariants**: Official deliverables are `reports/YYYY-MM-DD/analysis.json` and `daily_inspection.html`. `daily_inspection.md` is debug-only. Zero model calls at runtime.
- **Strict Host Key Policy**: TOFU (Trust On First Use) or reject mismatch. Strict host key verification enforced.

---

## 3. Completed Milestone Checklist (Phase 0 — Phase 5)

- [x] **Phase 0**: Environment, conventions, device inventory, core architecture docs.
- [x] **Phase 1**: Unified collection & parsing engine (basic profile frozen; Huawei, H3C, DPtech LSW/ADX standard supported).
- [x] **Phase 2**: Analysis, fault detection, config backup, cross-day trend tracking (LAN-14 closed).
- [x] **Phase 3**: Daily inspection report HTML/JSON and registration Excel automation.
- [x] **Phase 4**: Windows Task Scheduler batch workflow & error handling.
- [x] **P5T0 / LAN-40**: Single Windows machine deployment architecture documented.
- [x] **P5T1 / LAN-44**: Read-only SQLite index (`data/cockpit.sqlite`).
- [x] **P5T2 / LAN-45 & P5T3 / LAN-46**: Prototype web cockpit (revoked by LAN-47).
- [x] **LAN-47**: Web prototype revocation; V2 architecture locked.
- [x] **P5T4 / LAN-48**: Cockpit Read Model & API contract (`127.0.0.1:8766`).
- [x] **P5T5 / LAN-49**: Frontend foundation (React + TypeScript + Vite + ECharts).
- [x] **P5T6 / LAN-50**: Dashboard V2 overview & 14-day matrix.
- [x] **P5T7 / LAN-51**: Device detail drilldown view.
- [x] **P5T8 / LAN-52**: Daily inspection view & artifact export.
- [x] **P5T9 / LAN-53**: Frontend routing, date sync, and density polish.
- [x] **P5T10 / LAN-54**: Matrix headers, module layout, and sidebar filtering.
- [x] **LAN-55**: Read model `_device_ids` consistency fix (`d460eaa`).
- [x] **LAN-68**: Offline runtime delivery (`docs/ops-windows-cockpit.md` + `run_cockpit_api.ps1`).
- [x] **LAN-70**: SQLite index rebuild integrated into daily 04:15 registration job.
- [x] **LAN-71**: Data quality fields (`clock_unreliable`, NTP) exposed in read contract.
- [x] **LAN-69**: Cockpit behavior & regression tests (`tests/test_cockpit_behavior.py`).
- [x] **LAN-79**: Pre-built `frontend/dist` bundled into git repository.
- [x] **LAN-67**: Full acceptance verification on collection machine (6/6 criteria PASS).
