# AI-OM-Platform

AI-OM-Platform (Python package `aion`) inspects a 22-device multi-vendor network every night. It collects read-only diagnostics over SSH, parses them into JSON, scores the day with deterministic P0–P3 rules, and produces a management report, an asset register and an offline web workbench. Everything runs on one Windows machine. No scheduled job calls a model.

## What it produces

| Output | Where | Audience |
| --- | --- | --- |
| Raw command text and parsed JSON | `raw/` and `data/YYYY-MM-DD/<device-id>/` | Analysis, debugging |
| Running-config backups with day-over-day change status | `backups/YYYY-MM-DD/<device-id>.cfg` | Operators |
| Daily analysis (health score, risks, trends) | `reports/YYYY-MM-DD/analysis.json` | Report, register, cockpit |
| Formal daily report | `reports/YYYY-MM-DD/daily_inspection.html` | Management |
| Asset register | `reports/YYYY-MM-DD/registration.xlsx` | Operations |
| Cockpit workbench | `http://127.0.0.1:8766/` | Operators on the host |

## At a glance

| Item | Value |
| --- | --- |
| Phase | 6 of 7: hardening, stability, delivery (`PROGRESS.md`) |
| Fleet | 22 devices: Huawei 11, H3C 8, DPtech 3. 17 switches, 2 firewalls, 2 load balancers, 1 WLC. Sites JYFWZX (20) and LT (2) |
| Profiles | `basic` (frozen), `standard` (all three vendors), `deep` (placeholder) |
| Runtime dependencies | paramiko `>=3.5,<4`, PyYAML, jinja2, openpyxl |
| Code size (2026-10-29) | `src/` 58 files / 17.1k lines; `scripts/` 25 / 3.1k; `tests/` 44 / 20.4k; `frontend/src/` 43 / 3.2k |
| Tests | 701 pytest tests, 17 real-device fixture directories; CI runs pytest + pyright on `windows-latest` |

## Hard rules

These constraints appear in almost every design choice. The authoritative list is `AGENTS.md`.

1. **Read-only devices.** Only `display` / `show` commands under the read-only account. No configuration change or `save`, not even in tests.
2. **Inventory is the only device source.** `docs/device-inventory.json`; never guess or hard-code devices, and never branch on hostname or IP.
3. **Host keys are always verified.** Strict `known_hosts` with trust-on-first-use; a mismatch is refused.
4. **`basic` is frozen.** New checks go to `standard` as optional commands.
5. **Minimal dependencies.** No Netmiko, ntc-templates, pandas, matplotlib, Playwright or WeasyPrint. SSH client and parsers are in-house.
6. **No model at runtime.** Collection, report, register and cockpit are plain deterministic Python.
7. **Today only.** Collection runs only for the collector's local calendar day. History is rebuilt from disk, never re-collected.

## Reading paths

| If you want to… | Read |
| --- | --- |
| Understand the system | [Architecture](architecture.md), then [Systems](../systems/index.md) |
| Run it locally | [Getting started](getting-started.md) |
| Operate the host | [Daily inspection workflow](../features/daily-inspection-workflow.md), [Monitoring](../how-to-monitor.md), [Deployment](../deployment.md) |
| Change code | [How to contribute](../how-to-contribute/index.md), [Pitfalls](../background/pitfalls.md) |
| Look up a key or field | [Reference](../reference/index.md), [Glossary](glossary.md) |

## Source of truth

The wiki explains; it does not decide. Code is the implementation truth, and these documents own the rules:

| Question | Owner |
| --- | --- |
| Agent rules, hard rules | `AGENTS.md` |
| Goals, phases | `PROJECT.md` |
| Current tickets, production prohibitions, open follow-ups | `PROGRESS.md` (tickets: Linear) |
| Per-ticket history | `CHANGELOG.md` |
| Layout, CLI, naming, typing | `docs/conventions.md` |
| Command tables and success rules | `docs/profiles.md` |
| Risk levels, scoring, report rules | `docs/reporting.md` |
| Devices | `docs/device-inventory.json` |
| SSH host keys | `docs/ops-ssh-hostkeys.md` |
| Windows operations | `docs/ops-windows-*.md` |

When the wiki and one of these disagree, the owner wins. Report the conflict rather than editing code to match the wiki.
