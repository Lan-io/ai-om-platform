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

## 4. Context & Guidelines for LAN-123 (Cockpit Optimization)

### Objective
1. **SQLite Lock Contention**: Enable WAL mode and configure busy timeout (`PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000;`) in `src/aion/cockpit/index.py` (`connect_index`) and `src/aion/cockpit/queries.py` (`open_index_readonly`).
2. **JSON Memory Pressure**: Optimize `/api/day` in `src/aion/cockpit/read_model.py` (`assemble_day`). Avoid eager-loading full `analysis.json` when summary counts can be served from `day_index`. Full JSON loaded only on demand.

### Pitfalls & Hard Constraints (Learned from Failed PR)
- **DO NOT modify existing test assertions** in `tests/test_cockpit_*.py`. All 417 existing tests must pass untouched.
- **DO NOT alter API response contracts** for `/api/day` or other endpoints. Contract compatibility is mandatory.
- **DO NOT create scratch plan files** in repository root (e.g., `AI_OM_PLATFORM_PLAN.md`).
- Modifications must be strictly confined to SQLite connection pragmas and memory-efficient data loading paths.

---

## 5. Next Steps

1. Complete doc de-duplication across `AGENTS.md`, `PROJECT.md`, and `CHANGELOG.md`.
2. Implement surgical, verified fix for **LAN-123** following the constraints above.
3. Perform office network catch-up collection for **LAN-121** (2026-09-25 ~ 2026-09-28) when on-site.
