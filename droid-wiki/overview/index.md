# AI-OM-Platform

AI-OM-Platform (package `aion`) is an operations and maintenance platform for a multi-vendor network of 22 devices from Huawei, H3C, and DPtech. Every night it collects read-only diagnostics over SSH, parses the raw command output into structured JSON, scores the day with a deterministic risk engine, renders a management-ready inspection report, updates an asset registration spreadsheet, and rebuilds a local read-only "cockpit" web workbench for browsing the results.

The platform runs entirely on one Windows machine: the collector, the filesystem data store (`raw/`, `data/`, `reports/`, `backups/`, `logs/`), and the cockpit web host all live together, with no external network or SaaS dependency. A hard project rule keeps the daily runtime free of model calls: scheduled collection, reporting, registration, and the cockpit are plain Python scripts. LLMs are only used for developing and iterating on the code, and for occasional offline analysis of difficult logs.

## What it does

- **Daily read-only inspection**: collects two profiles per device, `basic` (identity, CPU/memory, interface overview, config backup) and `standard` (stacking/HA, power/fans/temperature, active alarms, log samples, clock/NTP).
- **Risk detection and health scoring**: deterministic P0–P3 risk rules with deductions, producing a 0–100 health score per day.
- **Automated reporting**: `reports/YYYY-MM-DD/analysis.json` (the day's analysis truth) plus `daily_inspection.html` as the formal report, and `registration.xlsx` as the asset register.
- **Config backup**: every `basic` run stores each device's running config under `backups/YYYY-MM-DD/`, with normalized day-over-day diff summaries.
- **Cockpit workbench**: an offline, read-only web UI (React + ECharts) served by a Python stdlib HTTP process on `127.0.0.1:8766`, backed by a derived SQLite index.

## Who uses it

The network operations team for two sites (JYFWZX and LT) that manage the 22 devices listed in `docs/device-inventory.json`: 17 switches, 2 firewalls, 2 load balancers, and 1 wireless controller. The cockpit is desktop-first and used for daily situation overview, 14-day trend matrices, per-device drill-down, and archived report export.

## Quick links

- [Architecture](architecture.md) — how the pieces fit together, with diagrams
- [Getting started](getting-started.md) — install, build, test, and run
- [Glossary](glossary.md) — project vocabulary (profiles, meta files, P-levels, TOFU)
- [Systems](../systems/index.md) — the internal building blocks (SSH layer, vendor registry, parsers, analysis, report, registration, recovery, cockpit)
- [Features](../features/index.md) — user-visible capabilities (daily workflow, backups, risk detection, cockpit, scheduling)
- [Background](../background/index.md) — why the design looks the way it does
- [How to contribute](../how-to-contribute/index.md) — working in this codebase

## Source of truth map

The project keeps a deliberate set of documents, and code is the implementation truth:

| Question | Read |
| --- | --- |
| Current phase and history | `PROGRESS.md` |
| Project goals | `PROJECT.md` |
| Working rules for agents | `AGENTS.md` |
| Directory and coding conventions | `docs/conventions.md` |
| Collection profile command tables | `docs/profiles.md` |
| Risk rules and report semantics | `docs/reporting.md` |
| Device list (never hardcode) | `docs/device-inventory.json` |
| Change log | `CHANGELOG.md` |

## Hard rules that shape everything

A few constraints recur throughout the code and docs. Understanding them early avoids most mistakes:

1. **Read-only SSH only.** Collection uses `display`/`show` commands under a read-only account (`nmclaw`). Any write or `save` to a device is forbidden, including for testing.
2. **The device inventory is the only device source.** Devices come from `docs/device-inventory.json`; guessing or hardcoding device parameters is not allowed.
3. **Host key checks are never bypassed.** The paramiko client verifies `~/.ssh/known_hosts` with TOFU (trust on first use) and rejects mismatches.
4. **The basic profile is frozen.** No new commands may be added to it (see `docs/profiles.md`).
5. **No heavyweight dependencies.** Netmiko, ntc-templates, pandas, matplotlib, playwright, and weasyprint are all excluded; the SSH client and parsers are self-built on paramiko (`>=3.5,<4`).
6. **Zero-model runtime.** Scheduled jobs never call an LLM.
