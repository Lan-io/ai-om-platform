# Progress — AI-OM-Platform

**Last Updated**: 2026-10-07  
**Current Phase**: Phase 6 — Hardening, Stabilization & Packaging  
**Archive**: See [Historical Decisions (Phase 0 — Phase 5)](docs/archive/progress-phase0-5.md) for completed historical milestones.

---

## 1. Current Status & Active Issues

- **LAN-123 (In Progress)**: Cockpit API SQLite lock contention and JSON parsing memory pressure.
  - Previous PR attempt by Gemini 3.1 Pro failed review due to regression bugs and unauthorized test modifications. Development paused for cleanup.
  - Current task: Refactor doc overhead first, then execute surgical fix for LAN-123.
- **LAN-121 (Pending Ops)**: Parser field corrections and doc alignment completed.
  - Physical catch-up collection for 2026-09-25 ~ 2026-09-28 is pending and must only run sequentially when connected to the office network.
  - Scheduled jobs (basic 02:30 -> standard 03:30 -> report 04:00 -> registration 04:15).

---

## 2. Core Invariants (Non-Negotiable Rules)

1. **Zero-Model Runtime**: Daily inspection, reporting, registration, and cockpit execute via deterministic Python scripts. Zero LLM calls in production runtime.
2. **Offline Single-Windows Deployment**: Collector, filesystem data store (`raw/`, `data/`, `reports/`, `backups/`, `logs/`), and cockpit API run on a single Windows machine. No external network or SaaS dependencies.
3. **Read-Only SSH Credentials**: Only read-only commands (`display`, `show`) allowed. Configuration modifications or `save` commands strictly forbidden.
4. **Strict Host Key Policy**: Strict verification via TOFU (Trust On First Use) or reject on mismatch. Host key checks must never be bypassed.
5. **Basic Profile Frozen**: Basic command table is locked (`docs/profiles.md`). No additions permitted.
6. **Paramiko Client**: Pinned to `>=3.5,<4`. No Netmiko, no ntc-templates.
7. **Derived SQLite Cockpit Index**: `data/cockpit.sqlite` is strictly a derived read cache. Filesystem is the single source of truth.

---

## 3. Active Decisions (Phase 6)

### Decisions (2026-09-28, LAN-121)
- Huawei active alarms `max_severity` extracted from structured rows; DPtech lacks alarm command (kept as null). Scoring adheres to raw alarm text without altering P0-P3 definitions.
- Huawei `interface brief` sums `inErrors`/`outErrors` only when columns exist in header; null otherwise.
- DPtech power status `Abnormal` preserved and recorded as faulty in registration sheet (not treated as empty slot).
- Risk engine deductions strictly decrement `deduction`; unused CPU/memory percentage aliases removed.
- DPtech temperature anomaly default unified with `thresholds.temp_abnormal_c` (70°C). Parsers do not read `settings.yaml`.
- Do not collect when disconnected from office network. Catch-up procedure must run sequentially (basic -> standard -> report -> registration) rather than concurrent startup.
- `.cursorignore` excludes `config/license.json`.

### Decisions (2026-09-22, LAN-109)
- On command idle timeout, `SSHError.partial` retains buffer received by `_read_until_prompt`.
- Buffer truncated to 65536 UTF-8 bytes and written to raw file with `[collect error]`. `bytes` records truncated length. Failed commands never write to `backups/`.

### Decisions (2026-09-22, LAN-108)
- When `summary_<profile>.json` is missing but `meta_<profile>.json` exists for the day, profile batch status is marked as "incomplete".
- When both are absent, marked as "not collected". Uncollected devices remain in `data` column.

### Decisions (2026-09-22, LAN-107)
- `_read_until_prompt` pagination echoes (CSI/ESC, C0 controls, padding spaces, backspaced bytes) do not refresh the idle timer. True payload bytes refresh `config_command_timeout` (default 300s). Accommodates slow continuous config streams without wall-clock limit.

### Decisions (2026-09-22, LAN-112)
- Six `scripts/run_*.ps1` wrappers decouple Windows PowerShell 5.1 `$ErrorActionPreference = Stop` from stderr `2>&1`. Batch execution continues on non-fatal stderr, using `python -u`. Exit code equals Python exit code.
- `run_registration_daily.ps1` still rebuilds index if generation logged stderr but exited with code 1.

### Decisions (2026-09-18, LAN-74)
- Offline license check hook: `config/license.json` (gitignored) + `config/license.example.json`. Default `license.required=false`. Offline date check only (`expires >= today`). No online activation, no hardware binding.

### Decisions (2026-09-18, LAN-72)
- Program root and data root separation via `aion.config.resolve_data_root()`. Default fallback: `AION_DATA_ROOT` -> `paths.data_root` -> repo root.

### Decisions (2026-09-18, LAN-73)
- Machine migration documented in `docs/ops-windows-migrate.md`. Requires only git clone, Python venv, and copying runtime data directories.

---

## 4. Completed: LAN-123 Cockpit Concurrency & Memory Optimization

### Summary & Core Decisions (2026-10-07, LAN-123)
1. **SQLite Concurrency & WAL Boundary**: `PRAGMA journal_mode=WAL;` and `PRAGMA busy_timeout=5000;` enabled on writable connections in `connect_index()`. Strictly prohibited setting `journal_mode=WAL` on read-only connections (`open_index_readonly()`) which triggers `OperationalError: attempt to write a readonly database`. Read-only connections configure `busy_timeout=5000`.
2. **Handle Leak Elimination**: Ensured explicit `conn.close()` on all SQLite error handling paths in `open_index_readonly()` and `connect_index()`, including retry schema creation failures, preventing Windows file locking (`PermissionError: WinError 32`).
3. **Schema V2 Projection**: Upgraded `SCHEMA_VERSION` to 2. Projected compact read-model fields (`inspected`, `risks`, `parse_warnings`) and precomputed summary metrics (`high_risk_count`, `info_risk_count`, `risk_total`, `analysis_health_score`, `analysis_risk_level`) into SQLite index in `rebuild_day()`.
4. **Lazy Loading without Contract Loss**: `/api/day`, `/api/overview`, and `/api/history` (`assemble_day`) default to `load_details=False`, completely avoiding reading `analysis.json` when valid index exists. Full risk events are preserved in device models via index projection, preventing silent risk data loss. Full details loaded on demand for `/api/device/{id}` (`load_details=True`). Multi-day queries reuse a shared connection across dates.
5. **Resilient Fallback**: Automatically falls back to filesystem `analysis.json` if SQLite index is absent, unreadable, or schema v1, preventing erroneous `not_run` statuses. Merged active risk severities into device rollups to prevent critical devices from masquerading as healthy in fallback mode. Preserved strict distinction between unanalyzed/corrupt analysis (null metrics) and zero-risk days.
6. **Backward Compatibility**: `queries.py` inspects schema version to query older v1 databases safely without `no such column` errors.
7. **Regression Suite**: Added 14 focused tests in `tests/test_lan123_regression.py` covering readonly mode, connection cleanup, schema compatibility, lazy loading, shared connections, and risk semantics (all 431 tests pass).

---

## 5. Next Steps

1. Review and merge LAN-123 Pull Request.
2. Perform office network catch-up collection for **LAN-121** (2026-09-25 ~ 2026-09-28) when on-site.
