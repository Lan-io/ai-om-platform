# Architecture

AI-OM-Platform is a **batch pipeline on one Windows host**. A nightly chain collects read-only SSH output from 22 devices, parses it into JSON, scores the day with fixed rules, writes a report and an asset register, and rebuilds a SQLite index. A loopback-only web workbench reads that index. The filesystem is the single source of truth. Nothing on the runtime path calls a model, a cloud service, or a second machine.

This page describes the system in views from the outside in: context, containers, packages, runtime flows, data lineage, and deployment. It ends with the invariants and the tests that enforce them.

## 1. System context

```mermaid
flowchart LR
    classDef person fill:#0b3d66,stroke:#062640,color:#fff
    classDef system fill:#1168bd,stroke:#0b4884,color:#fff
    classDef ext fill:#6b7785,stroke:#4a5360,color:#fff

    OP(["Network operator<br/>reads reports, browses cockpit"]):::person
    DEV(["Developer / coding agent<br/>changes code, never runs jobs"]):::person
    AION["AI-OM-Platform<br/>single Windows host<br/>collect, analyse, report, index, serve"]:::system
    NET["22 network devices<br/>Huawei, H3C, DPtech<br/>SSH, read-only account"]:::ext
    TS["Windows Task Scheduler<br/>4 daily tasks + 1 weekly"]:::ext
    GH["GitHub<br/>main branch + CI"]:::ext

    TS -->|"starts wrappers 02:30 to 04:15"| AION
    AION -->|"display / show only, host keys verified"| NET
    OP -->|"HTML, XLSX, http://127.0.0.1:8766"| AION
    DEV -->|"PR, pytest + pyright"| GH
    GH -->|"git pull: code + built frontend"| AION
```

| Actor | Interaction | Boundary rule |
| --- | --- | --- |
| Network devices | SSH, `display`/`show` commands under account `nmclaw` | No write or `save`, ever. Host key is verified before auth. |
| Task Scheduler | Starts one PowerShell wrapper per stage | Wrappers own exit codes and logs. No fifth daily task. |
| Operator | Opens `reports/YYYY-MM-DD/*` or the cockpit on the same machine | Cockpit binds `127.0.0.1` only. No remote access. |
| Developer / agent | Works through PRs; CI runs `pytest` and `pyright` on `windows-latest` | Models are used here, never at runtime. |

## 2. Containers

Each box is a separately started process or a data store. Solid arrows are the nightly path; dashed arrows are manual or dormant.

```mermaid
flowchart TB
    classDef proc fill:#1168bd,stroke:#0b4884,color:#fff
    classDef store fill:#f5f7fa,stroke:#4a5360,color:#111
    classDef ui fill:#2e7d32,stroke:#1b5e20,color:#fff
    classDef dormant fill:#fff,stroke:#8a8f98,stroke-dasharray:5 4,color:#555
    classDef ext fill:#6b7785,stroke:#4a5360,color:#fff

    subgraph ORCH["Orchestration: PowerShell 5.1 wrappers, one stage at a time"]
        LOCK[("temp/recovery/pipeline.lock<br/>kernel exclusive handle")]:::store
        WB["run_basic_all.ps1"]:::proc
        WS["run_standard_all.ps1"]:::proc
        WR["run_report_daily.ps1"]:::proc
        WG["run_registration_daily.ps1"]:::proc
        REC["recovery_check.py<br/>serial catch-up, not registered"]:::dormant
    end

    COL["Collector<br/>scripts/collect.py"]:::proc
    REP["Report generator<br/>generate_daily_report.py"]:::proc
    REG["Register generator<br/>generate_registration.py"]:::proc
    IDXB["Index builder<br/>rebuild_cockpit_index.py"]:::proc
    SRV["Cockpit server<br/>serve_cockpit_api.py<br/>stdlib HTTP, 127.0.0.1:8766"]:::proc
    SPA["Cockpit SPA<br/>frontend/dist: React + SVG charts"]:::ui

    CFG[("Program config<br/>device-inventory.json, settings.yaml,<br/>license.json, ~/.ssh")]:::store
    FS[("File truth, per day<br/>raw/ data/ backups/ reports/ logs/")]:::store
    SQL[("data/cockpit.sqlite<br/>derived read cache")]:::store
    NET["22 devices"]:::ext

    WB & WS --> COL
    WR --> REP
    WG --> REG --> IDXB
    WB & WS & WR & WG -.- LOCK
    REC -.->|"runs the same scripts in-process"| COL
    CFG --> COL
    COL <-->|"SSH"| NET
    COL -->|"raw, section JSON, meta, summary, .cfg"| FS
    FS -->|"data/ + backups/ + yesterday's analysis"| REP
    REP -->|"analysis.json, daily_inspection.html"| FS
    FS -->|"data/ + analysis.json"| REG
    REG -->|"registration.xlsx"| FS
    FS -->|"summaries + analysis.json"| IDXB
    IDXB --> SQL
    SQL -->|"read-only"| SRV
    FS -.->|"fallback + 2 exports"| SRV
    SRV -->|"JSON API + static bundle"| SPA
```

| Container | Code | Reads | Writes | Never does |
| --- | --- | --- | --- | --- |
| Collector | `aion.cli`, `aion.collect` | inventory, settings, keys, same-day `identity.json` | `raw/`, `data/`, `backups/` | analyse, call a model |
| Report generator | `aion.report` + `aion.analysis` | `data/<day>/`, `backups/`, previous `analysis.json` | `reports/<day>/analysis.json`, `.html` | touch a device |
| Register generator | `aion.registration` | inventory, `data/<day>/`, `analysis.json` | `reports/<day>/registration.xlsx` | keep its own risk rules |
| Index builder | `aion.cockpit.index` | summaries, `analysis.json`, export presence | `data/cockpit.sqlite` | read `raw/` or `.cfg` |
| Cockpit server | `aion.cockpit.api` / `serve` | SQLite (read-only), `analysis.json`, `frontend/dist` | nothing | bind non-loopback, accept non-GET |
| Recovery coordinator | `aion.recovery` | wrapper logs, day artifacts, `config/recovery.yaml` | stage output logs | run without an approved probe; it is not registered |

## 3. Package structure

`src/aion/` is layered. Each layer imports only from layers below it, with two pinned exceptions. `tests/test_import_boundaries.py` scans every import with `ast` and fails on any new edge that would break this.

```mermaid
flowchart TB
    classDef entry fill:#37474f,stroke:#263238,color:#fff
    classDef app fill:#1168bd,stroke:#0b4884,color:#fff
    classDef domain fill:#6a1b9a,stroke:#4a148c,color:#fff
    classDef infra fill:#eceff1,stroke:#546e7a,color:#111
    E["<b>Entry</b><br/>scripts/*.py launchers, aion.cli"]:::entry
    A["<b>Application services</b><br/>collect, report, registration, cockpit, recovery, cleanup"]:::app
    D["<b>Domain</b><br/>vendors, profiles, parsers, analysis"]:::domain
    I["<b>Infrastructure</b><br/>ssh, storage, paths, config, inventory, license, thresholds, cli_reject"]:::infra
    E ==> A ==> D ==> I
    A ==>|"direct use"| I
```

The domain core, where the multi-vendor logic lives:

```mermaid
flowchart LR
    classDef app fill:#1168bd,stroke:#0b4884,color:#fff
    classDef domain fill:#6a1b9a,stroke:#4a148c,color:#fff
    classDef file fill:#fff8e1,stroke:#f57f17,color:#111
    COLLECT["collect"]:::app
    FAC["profiles.basic / .standard<br/>tables + get_*_commands"]:::domain
    CAP["profiles.capabilities<br/>series edits"]:::domain
    VEND["vendors<br/>plugin registry"]:::domain
    PARS["parsers"]:::domain
    ANAL["analysis"]:::domain
    REPORT["report"]:::app
    REGIS["registration"]:::app
    COCK["cockpit"]:::app
    AJ[("analysis.json<br/>file contract")]:::file
    COLLECT --> FAC
    COLLECT --> VEND
    FAC --> CAP
    VEND -->|"imports tables"| FAC
    FAC -.->|"facade lookup, allowlisted"| VEND
    VEND --> PARS
    ANAL -->|"time helpers"| PARS
    REPORT --> ANAL
    REGIS -->|"only if no analysis.json"| ANAL
    REPORT -->|"writes"| AJ
    AJ -->|"reads"| REGIS
    AJ -->|"reads, validated"| COCK
```

Exact package graph (imports of other `aion.*` packages, from the source):

| Package | Layer | Imports | Imported by |
| --- | --- | --- | --- |
| `cli` | Entry | collect, config, inventory, license | `scripts/collect.py` |
| `collect` | App | vendors, profiles, ssh, storage, paths, config, inventory, cli_reject | cli |
| `report` | App | analysis, storage, paths, config, license, thresholds | `scripts/` |
| `registration` | App | analysis, paths, config, inventory, license, thresholds | `scripts/` |
| `cockpit` | App | paths, config, inventory, license | `scripts/` |
| `recovery` | App | — (runs `scripts/*.py` in-process with `runpy`) | `scripts/recovery_check.py` |
| `cleanup` | App | config | `scripts/` |
| `vendors` | Domain | profiles, parsers | collect, profiles ‡ |
| `profiles` | Domain | vendors ‡ | collect, vendors |
| `parsers` | Domain | cli_reject, thresholds | vendors, analysis |
| `analysis` | Domain | parsers (`_common` time helpers), paths, thresholds | report, registration |
| `ssh` | Infra | cli_reject | collect |
| `paths` | Infra | config | collect, analysis, report, registration, cockpit |
| `license` | Infra | config | cli, report, registration, cockpit |
| `thresholds` | Infra | config ‡ | parsers, analysis, report, registration, config ‡ |
| `config` | Infra | thresholds ‡ | almost everything |
| `storage`, `inventory`, `cli_reject` | Infra | — | collect, report / cli, collect, cockpit, registration / collect, ssh, parsers |

‡ The two allowed cycles, each pinned to named functions: `profiles.basic` / `profiles.standard` → `vendors` only inside `get_*_commands` and `supports_*_profile` (lazy imports), and `config` → `thresholds` only inside `_validate_settings`. The root package `aion` imports nothing from `aion.*`.

What this structure buys:

- **Parsers are leaves.** They may not import `profiles`, `vendors`, `collect` or `ssh`, so they are tested from fixtures alone. Command names they need arrive as arguments ([Vendor plugin registry](../systems/vendor-registry.md)).
- **The cockpit is decoupled from analysis.** It reads `analysis.json` as a validated file contract (`is_valid_analysis`), never the analysis code, so the report and the workbench change independently.
- **Recovery composes at process level.** It imports nothing else in `aion` and runs the same entry scripts the wrappers run, so catch-up cannot diverge from the normal path.

## 4. Runtime: collecting one device

```mermaid
sequenceDiagram
    autonumber
    participant CLI as cli.main
    participant COL as collect
    participant PRO as profiles + capabilities
    participant PLG as VendorPlugin
    participant SSH as SSHClient
    participant FS as raw/ data/ backups/

    CLI->>CLI: --date must equal local today, else exit 2
    CLI->>COL: collect_one / collect_batch (settings, license, inventory checked)
    opt standard profile
        COL->>FS: read same-day basic identity.json (software version)
    end
    COL->>PRO: get_commands(vendor, device_type, model, software)
    PRO->>PLG: commands(profile, device_type) and plumbed_sections()
    PRO-->>COL: planned table (generic, or a verified series edit)
    COL->>SSH: connect: retry network errors only, verify host key, publickey auth
    loop every planned command
        COL->>SSH: run(command)
        SSH-->>COL: cleaned text, or SSHError with partial buffer
        COL->>FS: raw text file (atomic), config text also to backups/
    end
    COL->>PLG: parse(profile, ok outputs only, model, software, commands=planned)
    PLG-->>COL: sections, each with declared inputs
    COL->>FS: section JSON + meta_profile.json
```

Two seams carry most of the multi-vendor complexity:

1. **Command selection** (`profiles/capabilities.py`). A registered series profile may replace or append a command for a specific model *and* a verified software token from the same day's identity. One profile exists today: Huawei USG9560 on `V500R001C60SPC500` swaps `display temperature all` for `display temperature`. Anything unknown keeps the generic table.
2. **Parse dispatch** (`VendorPlugin.parse`). Parsers receive only successful outputs, so every section declares the commands it reads (`inputs`). Analysis compares `inputs` with `meta_<profile>.json` to tell "device reported nothing" from "we could not read it".

## 5. Runtime: the nightly chain

```mermaid
gantt
    title Nightly chain, local time. Bars show typical run length, not limits.
    dateFormat HH:mm
    axisFormat %H:%M
    section Collect
    basic --all, 22 devices        :b, 02:30, 10m
    standard --all                 :s, 03:30, 5m
    section Derive
    daily report                   :r, 04:00, 2m
    registration + index rebuild   :g, 04:15, 2m
    section Weekly, Sunday
    retention cleanup              :c, 05:00, 2m
```

Each stage depends on the one before; the gaps are buffers that the scheduler knows nothing about. The four daily wrappers take `temp/recovery/pipeline.lock` before writing their `start` line. If the lock is held, the stage exits 3 and is **skipped, not queued**. `StartWhenAvailable` is set on the tasks but is not ordered catch-up. The serial recovery coordinator that would walk missed stages is on `main` and deliberately not registered. Details: [Daily inspection workflow](../features/daily-inspection-workflow.md), [Missed-window recovery](../systems/recovery.md).

## 6. Data lineage and truth model

```mermaid
flowchart LR
    classDef truth fill:#fff8e1,stroke:#f57f17,color:#111
    classDef derived fill:#e3f2fd,stroke:#1565c0,color:#111
    classDef cache fill:#eceff1,stroke:#546e7a,stroke-dasharray:5 4,color:#111

    RAW["raw/day/id/*.txt<br/>device text"]:::truth
    SEC["data/day/id/*.json<br/>sections + inputs"]:::truth
    META["meta_profile.json<br/>per device, per command"]:::truth
    SUM["summary_profile.json<br/>per batch"]:::truth
    CFG["backups/day/id.cfg"]:::truth
    AN["reports/day/analysis.json<br/>analysis truth"]:::derived
    HTML["daily_inspection.html"]:::derived
    XLSX["registration.xlsx"]:::derived
    IDX["data/cockpit.sqlite"]:::cache

    RAW --> SEC
    SEC & META & SUM & CFG --> AN
    AN --> HTML
    AN & SEC --> XLSX
    AN & SUM --> IDX
```

| Tier | Files | Rebuild from |
| --- | --- | --- |
| Collection truth | `raw/`, section JSON, `meta_<profile>.json`, `summary_<profile>.json`, `backups/` | Nothing. Never re-collect a past date. |
| Analysis truth | `reports/<day>/analysis.json` | `generate_daily_report.py --date` over the day's `data/` |
| Deliverables | `daily_inspection.html`, `registration.xlsx` | The report and registration CLIs |
| Cache | `data/cockpit.sqlite` | `rebuild_cockpit_index.py [--all-days]`. Safe to delete. |

`meta.json` and `summary.json` are last-run convenience copies; readers use the `_<profile>` files. Layout is date first, then device id, never IP or hostname (`docs/conventions.md`). Field-level detail: [Data contract](../primitives/data-contract.md), [Data models](../reference/data-models.md).

## 7. Deployment

```mermaid
flowchart LR
    subgraph HOST["Windows host, logged-on user account"]
        subgraph PROG["Program root = git checkout"]
            P1["src/aion, scripts/, frontend/dist"]
            P2["docs/device-inventory.json"]
            P3["config/settings.yaml, license.json<br/>gitignored, per machine"]
            P4[".venv: paramiko 3.x, PyYAML, jinja2, openpyxl"]
            P5["temp/recovery/*.lock"]
        end
        subgraph DATA["Data root: program root unless AION_DATA_ROOT or paths.data_root"]
            D1["raw/ data/ backups/ reports/ logs/"]
            D2["data/cockpit.sqlite"]
        end
        KEYS["~/.ssh: private keys, known_hosts"]
        BROWSER["Browser at 127.0.0.1:8766"]
    end
    LAN["Office network<br/>22 devices, SSH"]
    HOST -->|"outbound SSH only"| LAN
```

- No container, no server fleet, no push API. Deploying is `git pull` plus four registered tasks ([Deployment](../deployment.md)).
- `frontend/dist` is committed, so the host never runs Node or npm.
- The program root and the data root separate only by configuration; nothing migrates data automatically. `resolve_data_root()` is the only resolver.

## 8. Cross-cutting concerns

| Concern | Approach |
| --- | --- |
| Failure model | Fail closed. Missing or damaged input becomes a visible parse warning, `not_run`, `no_data` or a `null` count, never a healthy zero. |
| Exit codes | `0` ok, `1` partial (some device failed), `2` usage, config, inventory or license error before side effects. Wrappers add `3` (lock busy, stage skipped) and `4` (lock open error). |
| Atomicity | Every raw and JSON write goes to a temp file, fsync, `os.replace` (`aion.storage`). |
| Time | The business day is the collector's local calendar day. Device clocks are never used for age or trend. |
| Configuration | `config/settings.yaml` over code defaults, strict types, `ConfigError` maps to exit 2. Thresholds apply at analysis time, not in parsers (except DPtech's default temperature cut). |
| Observability | One log per wrapper run in `logs/` with `start` and `exit=` markers, plus Task Scheduler `LastTaskResult`. No metrics or alerting. See [Monitoring](../how-to-monitor.md). |
| Security | Read-only account, strict known_hosts with TOFU, loopback-only GET-only server, secrets outside Git. See [Security](../security.md). |

## 9. Architectural invariants and their guards

Most rules that shape the code are enforced by a test, so a change that breaks one fails CI.

| Invariant | Mechanism | Guarded by |
| --- | --- | --- |
| Vendor logic lives only in plugins and parsers | Registry lookup; collect never branches on vendor, hostname or IP | `tests/test_vendor_registry.py` |
| Parsers do not depend on profiles, vendors, collect or ssh | Command names passed in as arguments | `tests/test_import_boundaries.py` |
| No new package cycles | Allowlisted edges pinned to named functions | `tests/test_import_boundaries.py` |
| Every parsed section declares its inputs, and they exist in the command table | `inputs` in section JSON | `tests/test_lan125_regression.py` |
| The planned command table, not the execution result, drives parsing | `plugin.parse(commands=...)` | `tests/test_lan154_regression.py` (per-fixture parse baselines) |
| Collection only for local today | Date guard first in `cli.main` | `tests/test_lan127_regression.py` |
| Host keys are verified, never skipped | `verify_host_key` before auth; no setting to disable it | `tests/test_ssh_client.py` |
| Writes are atomic; failures leave a fail meta | `aion.storage`, `_collect_failure_result` | `tests/test_p3t9_correctness.py` |
| Missing data never reads as healthy | Null counts, `not_run`, `no_data` | `tests/test_cockpit_api.py`, `tests/test_cockpit_quality.py`, `tests/test_lan125_regression.py` |
| The index is a cache | `is_valid_analysis` gate, filesystem fallback, delete only on confirmed corruption | `tests/test_cockpit_index.py`, `tests/test_lan123_regression.py` |
| Cockpit is offline, loopback-only, GET-only | `BIND_HOST` constant, no `--host`, committed dist | `tests/test_cockpit_frontend.py`, `tests/test_cockpit_offline_runtime.py` |
| One daily stage at a time | Kernel exclusive file lock | `tests/test_lan130_recovery.py` |

Enforced by review only: no configuration commands in profile tables, the frozen basic profile, and the banned-dependency list (Netmiko, ntc-templates, pandas, matplotlib, Playwright, WeasyPrint). Rationale for each choice: [Design decisions](../background/design-decisions.md).

## Where to go next

- Subsystem internals: [Systems](../systems/index.md)
- What the operator sees: [Features](../features/index.md)
- Traps around these rules: [Pitfalls](../background/pitfalls.md)
