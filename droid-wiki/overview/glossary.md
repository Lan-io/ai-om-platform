# Glossary

Terms used across the code, docs, and this wiki. Chinese terms appear because the project's docs are written in Chinese while the code and commits are in English.

## Collection

- **Profile** — a named bundle of commands to collect per device. `basic` (frozen: identity, CPU/memory, interface overview, config backup), `standard` (stacking/HA, environment, alarms, logs, clock/NTP), `deep` (placeholder, not implemented). Defined in `src/aion/profiles/` and documented in `docs/profiles.md`.
- **Inventory** — `docs/device-inventory.json`, the only source of device facts (id, hostname, vendor, device_type, role, site, tags, ssh_key). 22 devices across sites JYFWZX and LT.
- **Device id** — stable internal identifier (`dev-xx`), used as the directory name under every date tree. Never the hostname or management IP.
- **basic / standard / deep** — see Profile.
- **Vendor plugin** — implementation of the `VendorPlugin` protocol in `src/aion/vendors/plugin.py` with `supports` / `commands` / `parse`. One per vendor: Huawei, H3C, DPtech.
- **nmclaw** — the read-only SSH account used for every collection.
- **TOFU** — Trust On First Use. Unknown SSH host keys are appended to `~/.ssh/known_hosts` on first connect; later mismatches are rejected. Never bypassed.
- **CLI reject phrases** — device error banners ("too many parameters" etc.) that mark a command as failed even though the session stayed open; shared list in `src/aion/cli_reject.py`.
- **Idle timeout / pagination echo** — prompt-seeking reads where ANSI/CSI padding bytes do not refresh the idle timer, so slow `display current-configuration` streams survive. Partial buffers are kept on timeout.

## Data files

- **meta_<profile>.json** — per-device truth for one profile run: command list, ok/error flags, byte counts, `nonblank` (whether output had non-whitespace), timing. `meta.json` is the legacy alias of the last run.
- **summary_<profile>.json** — per-day batch truth written at the end of a `--all` run. `summary.json` is the legacy alias.
- **analysis.json** — `reports/YYYY-MM-DD/analysis.json`, the day's analysis truth consumed by the cockpit and registration.
- **Parse warnings** — visibility-only signals that a parser could not use something: `environment_unparsed` (environment output parsed to 0 items) and `command_failed` (every input command for a section failed). Never deducted from the health score.
- **inputs** — field inside `environment.json` / `alarms.json` / `clock.json` naming which commands each section actually read, including fallbacks.
- **nonblank** — `bool(text.strip())` on a command's output; whitespace-only output is not payload even if byte count is positive.

## Risk and scoring

- **P0–P3** — risk levels: P0 collect failure on core/critical devices (deduction 20), P1 serious (8/6), P2 (5/3), P3 minor (2/1). Full table in `docs/reporting.md`.
- **Health score** — 100 minus the sum of risk deductions, clamped to 0–100.
- **risk_level** — CRITICAL (any P0), HIGH (any P1), MEDIUM (any P2), LOW otherwise.
- **Planned shutdown filter** — ports down with `PortDownReason=SHUTDOWN`, empty optical slots, and half-duplex on access switches are not risks.
- **consecutive_days** — "历史未恢复" (persisting) count for a risk, computed from the report chain only; device NTP is never trusted for age.
- **outcome** — per-device day result: `risk`, `parse_warning`, or `ok`, mutually exclusive.
- **backup_status** — `present` / `missing_today` / `unchanged` / `changed`, from `src/aion/analysis/backup_continuity.py` with normalization that drops timestamps, banners, and re-encoded secrets.

## Cockpit

- **Cockpit** — the offline read-only web workbench at `http://127.0.0.1:8766/`. React + ECharts UI (`frontend/src/`), served by `scripts/serve_cockpit_api.py`.
- **Index** — `data/cockpit.sqlite`, a derived read cache rebuilt by `scripts/rebuild_cockpit_index.py`. Never a second source of truth.
- **Read model** — `src/aion/cockpit/read_model.py`, the validated projection from index rows to API JSON.
- **V1 → V2 migration** — non-destructive `ALTER TABLE ADD COLUMN` index schema upgrade.

## Recovery

- **Pipeline lock** — `temp/recovery/pipeline.lock` under the program root. A Windows `CreateFileW` exclusive, inheritable handle shared by the four daily wrappers and by the recovery coordinator while it runs one stage. A busy lock exits 3 and skips the stage; the skip is not a queue. Not a PID file: the kernel releases it when the last handle closes.
- **Coordinator lock** — `temp/recovery/coordinator.lock`, a second file that makes recovery orchestration single-instance.
- **Recovery coordinator** — `src/aion/recovery/`, the serial catch-up for missed daily windows. Code on main, not registered with Task Scheduler. See [Missed-window recovery](../systems/recovery.md).
- **Probe rules** — `config/recovery.yaml` (gitignored; template `config/recovery.example.yaml`): `approved`, `targets`, `timeout_seconds`, `allow_fallback`. Missing or unapproved rules stop recovery before any stage.
- **Stage classification** — a `complete`, `not_started`, `blocked` or `ambiguous` verdict on one stage's artifacts, from the wrapper marker log plus summary, report and index files.

## Stacking and HA (per vendor)

- **iStack / CSS** — Huawei stacking (access switches) and Cluster Switch System (S12700E core).
- **IRF** — H3C Intelligent Resilient Framework, its stacking technology.
- **VSM** — DPtech Virtual Switching Matrix on LSW switches.
- **hotbackup** — DPtech ADX silent dual-machine HA mode (not VSM).
- **LSW / ADX** — DPtech switch / application delivery (load balancer) product lines.
- **WLC** — wireless LAN controller (one Huawei AC6005 in the inventory).

## Operations

- **Day batch** — the four scheduled tasks: basic 02:30, standard 03:30, report 04:00, registration 04:15 (which ends with an index rebuild).
- **Program root vs data root** — repository location vs the tree holding `raw/`, `data/`, `reports/`, `backups/`, `logs/`. Resolved by `resolve_data_root` in `src/aion/config.py` from `AION_DATA_ROOT`, then `paths.data_root`, then the repo root.
- **Offline license** — optional `config/license.json` expiry check (`expires >= today`), no online activation.
- **资料库** — the local vendor manual library (PDFs and command references) kept outside indexing; parsers consult it during development, never at runtime.
- **LAN-XXX** — Linear ticket numbers. The repo's history is organized around them: commits, regression tests (`tests/test_lanXXX_regression.py`), and doc sections all cite ticket IDs.
- **Zero-model runtime** — the invariant that no scheduled job calls an LLM at runtime.
- **verify-cockpit** — the read-only acceptance skill (`.agents/skills/verify-cockpit/`) used to validate the live cockpit against its six acceptance items.
