# Architecture

The platform is a single-machine pipeline: a Windows Task Scheduler chain runs collection, then analysis, then reporting and registration, then an index rebuild, all writing to a filesystem store that is the single source of truth. A stdlib HTTP process serves a derived SQLite index and a committed React bundle to a browser on the same machine. Nothing in the runtime path calls a model, a cloud service, or a second machine.

## Top-level data flow

```mermaid
graph LR
    subgraph Nightly batch (Windows Task Scheduler)
        L["temp/recovery/pipeline.lock<br/>one stage at a time"]
        A["run_basic_all.ps1<br/>02:30"] --> L
        B["run_standard_all.ps1<br/>03:30"] --> L
        E["run_report_daily.ps1<br/>04:00"] --> L
        G["run_registration_daily.ps1<br/>04:15"] --> L
        A --> C
        B --> C
        C["scripts/collect.py"] --> D["Network devices<br/>read-only SSH"]
        D --> C
        E --> F["generate_daily_report.py"]
        G --> H["generate_registration.py"]
        H --> I["rebuild_cockpit_index.py"]
    end
    C --> R["raw/YYYY-MM-DD/&lt;device-id&gt;/"]
    C --> DA["data/YYYY-MM-DD/&lt;device-id&gt;/"]
    F --> DA
    F --> RP["reports/YYYY-MM-DD/<br/>analysis.json + daily_inspection.html"]
    H --> RP2["reports/YYYY-MM-DD/<br/>registration.xlsx"]
    F --> BK["backups/YYYY-MM-DD/"]
    I --> SX["data/cockpit.sqlite<br/>(derived read cache)"]
    S["serve_cockpit_api.py"] --> SX
    S --> FE["frontend/dist<br/>(React bundle, committed)"]
    S --> BR["Browser<br/>127.0.0.1:8766"]
    BR --> S
```

Collection happens twice (basic, then standard), each run writing raw text plus structured JSON. The report step reads only `data/` and writes the formal deliverables; registration reads `analysis.json` plus inventory; the index rebuild projects the day into SQLite. The cockpit process never collects anything and reads only the index and archived report files.

The four wrappers take the program-root pipeline lock `temp/recovery/pipeline.lock` before their `start` line; a busy lock skips that stage with exit 3. The serial recovery coordinator behind that lock is code on main and is not registered ([Recovery](../systems/recovery.md)).

## Component boundaries

The `src/aion/` package has one directory per responsibility. Collect code looks things up in tables; it does not branch on hostname or IP.

| Component | Directory | Responsibility |
| --- | --- | --- |
| SSH session layer | `src/aion/ssh/` | Self-built paramiko client: connection, prompt/pagination handling, idle timeout, TOFU host keys, legacy KEX for old switches |
| Vendor plugin registry | `src/aion/vendors/` | `VendorPlugin` protocol (`supports` / `commands` / `parse`) and one plugin per vendor (Huawei, H3C, DPtech) |
| Collection profiles | `src/aion/profiles/` | Command tables per profile: `basic.py` (frozen) and `standard.py` |
| Parsers | `src/aion/parsers/` | Per-vendor raw output → structured JSON, one module per vendor and profile |
| Collection engine | `src/aion/collect.py`, `src/aion/cli.py`, `src/aion/storage.py` | Orchestrates a device run: inventory → settings → license → SSH → commands → parse → raw + JSON + backup |
| Analysis | `src/aion/analysis/` | `load_day` (assemble a day), `risk_engine` (P0–P3 rules + health score), `alarm_text`, `day_trends` (cross-day), `backup_continuity` (config diff) |
| Report rendering | `src/aion/report/` | Jinja2 templates producing `daily_inspection.html` (and an optional debug `.md`) |
| Registration | `src/aion/registration/` | Asset register assembly and `registration.xlsx` via openpyxl |
| Cockpit | `src/aion/cockpit/` | SQLite index builder, read models, queries, stdlib HTTP API + static hosting |
| Missed-window recovery | `src/aion/recovery/` | Serial catch-up coordinator: kernel pipeline lock, day-artifact classification, fail-closed stages (code on main, not registered) |
| Platform services | `src/aion/config.py`, `src/aion/inventory.py`, `src/aion/license.py`, `src/aion/paths.py`, `src/aion/thresholds.py`, `src/aion/cleanup.py` | Settings, inventory loading, offline license, data root resolution, thresholds, retention cleanup |
| CLI entrypoints | `scripts/` | Thin wrappers plus PowerShell batch scripts for Task Scheduler |
| Frontend | `frontend/src/` | React 18 + TypeScript + Vite + ECharts cockpit UI, built to `frontend/dist` (committed) |

## Data store and truth model

Everything collected or derived is stored under a date-first layout, `raw|data|reports|backups/YYYY-MM-DD/<device-id>/`, defined in `docs/conventions.md`. The truth model has three tiers:

1. **Per-device truth**: `data/YYYY-MM-DD/<device-id>/meta_<profile>.json` records command success/failure, timing, and byte counts; sibling JSON files (`identity.json`, `resources.json`, `environment.json`, `alarms.json`, ...) hold parsed sections.
2. **Per-day truth**: `data/YYYY-MM-DD/summary_<profile>.json` (batch status), `reports/YYYY-MM-DD/analysis.json` (analysis results), `registration.xlsx`, and `daily_inspection.html`.
3. **Derived cache**: `data/cockpit.sqlite` is strictly a rebuildable read cache over the filesystem; if it is corrupted it can be deleted and rebuilt with `scripts/rebuild_cockpit_index.py` (see [Cockpit](../systems/cockpit/index.md)).

The program root (repository) and the data root can be separated via `AION_DATA_ROOT` or `paths.data_root` in `config/settings.yaml`, resolved by `resolve_data_root` in `src/aion/config.py` (re-exported through `src/aion/paths.py`). By default they are the same directory.

## Vendor dispatch

A single registry powers all vendor differences. `src/aion/vendors/plugin.py` defines the `VendorPlugin` protocol; `collect` only queries it:

```mermaid
graph TD
    CLI["collect.py CLI"] --> REG["PluginRegistry<br/>src/aion/vendors/"]
    REG --> HW["huawei.py"]
    REG --> H3C["h3c.py"]
    REG --> DPT["dptech.py"]
    HW --> PB["profiles/basic.py + standard.py<br/>command tables"]
    H3C --> PB
    DPT --> PB
    HW --> PH["parsers/huawei_basic.py + huawei_standard.py"]
    H3C --> PHH["parsers/h3c_basic.py + h3c_standard.py"]
    DPT --> PHD["parsers/dptech_basic.py + dptech_standard.py"]
```

Adding a vendor means adding one plugin module and registering it; `collect` and the profile facades do not change. Adding commands to `standard` means editing the table in `src/aion/profiles/standard.py` and the matching parser, with the boundary documented in `docs/profiles.md`.

## Cockpit serving path

```mermaid
graph LR
    BR["Browser"] -->|"GET /, /api/*, /export/*"| SRV["serve_cockpit_api.py<br/>stdlib http.server"]
    SRV -->|"read-only"| IDX["data/cockpit.sqlite<br/>(WAL, busy_timeout)"]
    SRV --> DIST["frontend/dist"]
    SRV --> ARC["reports/YYYY-MM-DD/<br/>daily_inspection.html, registration.xlsx"]
```

The server binds only `127.0.0.1:8766`; there is no `--host` option. The API contract (`/api/overview`, `/api/day`, `/api/history`, `/api/device/{id}`, `/api/device/{id}/history`, `/export/...`) is locked by `tests/test_cockpit_behavior.py` and `tests/test_cockpit_api.py` without a browser. See [Cockpit HTTP API](../api/index.md).

## Languages and sizes

Data collected on 2026-10-21:

| Area | Files | Lines |
| --- | --- | --- |
| Python source (`src/aion/`) | 57 | 16,052 |
| Python entrypoints (`scripts/`) | 15 | 2,161 |
| Tests (`tests/`, incl. 15 fixture dirs of real device output) | 40 | 17,430 |
| Frontend (`frontend/src/`, TypeScript/TSX/CSS) | 43 | 3,245 |

Python dominates the runtime; TypeScript exists only for the cockpit UI and is pre-built into `frontend/dist` so the collection machine never needs Node. The test suite is slightly larger than the production code, which is deliberate: behavior is locked by contract tests per ticket (see [Testing](../how-to-contribute/testing.md)).

## Deployment shape

One Windows box runs everything, plus the managed devices themselves over SSH:

```mermaid
graph LR
    TS["Windows Task Scheduler<br/>4 daily tasks + weekly cleanup"] --> PY["Python .venv<br/>aion package"]
    PY -->|"SSH (read-only nmclaw)"| DEV["22 devices<br/>Huawei / H3C / DPtech"]
    PY --> FS["Filesystem truth<br/>raw/ data/ reports/ backups/ logs/"]
    OP["Operator browser"] -->|"127.0.0.1:8766"| PY
```

There is no platform server, no Linux/Kylin VM, and no push API in the current design. The earlier two-machine design was replaced in favor of this single-box layout (see [Design decisions](../background/design-decisions.md)).
