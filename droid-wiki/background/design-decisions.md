# Design decisions

Active contributors: LanPZ, Lan-io

## Purpose

This page lists the major design choices and the reason behind each. Every row points to the ticket or date where `PROGRESS.md` or a docs file records it. For the mechanics, follow the links into [architecture](../overview/architecture.md) and the system pages. For what went wrong around these choices, see [pitfalls](pitfalls.md).

## Deployment and data

| Decision | Rationale | Record |
| --- | --- | --- |
| One Windows machine hosts collection, file truth and the cockpit index. | It replaced an earlier dual-machine design where a collector pushed to a Linux/Kylin VM over an API. There is now no "push to platform" API. | LAN-40 / P5T0, 2026-09-15 (`docs/archive/progress-phase0-5.md`); `AGENTS.md` Architecture |
| The filesystem is the single source of truth. SQLite (`data/cockpit.sqlite`) is a derived, rebuildable read cache. | The index can be dropped and rebuilt from `data/`, `reports/`, `backups/`. Any bad index row must fall back to `analysis.json`. | LAN-44, 2026-09-15; LAN-123 (`assemble_day` fallback), 2026-10-08; invariant 7 in `PROGRESS.md` |
| Date-first directory layout with the device id, for example `data/YYYY-MM-DD/<device-id>/`. Never the management IP or hostname. | One layout for every vendor. Names do not change when an address or hostname changes. | `docs/conventions.md` (layout section); `AGENTS.md` Hard Rules |
| `meta_<profile>.json` and `summary_<profile>.json` are the truth files. `meta.json` is a convenience copy of the last run. | Several profiles can run on the same day without overwriting each other's status. | `docs/profiles.md` rule 5; `docs/conventions.md` |
| Program root is separate from data root. Resolution order: `AION_DATA_ROOT`, then `paths.data_root`, then the repo root. There is no automatic migration. | Code updates and runtime data move independently. A machine move needs only git clone, a venv, and a copy of the data directories. | LAN-72 and LAN-73, 2026-09-18; `docs/ops-windows-migrate.md` |
| An offline license is an expiry date check only (`config/license.json`, default `license.required=false`). | It is not a product feature: no online activation and no hardware binding. | LAN-74, 2026-09-18 |

See also [licensing and data root](../features/licensing-and-data-root.md) and [data contract](../primitives/data-contract.md).

## Runtime and dependencies

| Decision | Rationale | Record |
| --- | --- | --- |
| No model calls at runtime. Daily inspection, reports, registration and the cockpit are deterministic Python. Models are for development and complex fault analysis only. | Repeatable output, offline operation, no external dependency. | Invariant 1 in `PROGRESS.md`; `AGENTS.md` |
| Vendor dispatch uses a plugin registry (decision "R1") in `src/aion/vendors/` with `supports` / `commands` / `parse`. Collect only looks things up. Command tables stay in `src/aion/profiles/`. | Vendor differences go through the `vendor` field, not `hostname` or IP branches or `if/elif` inside collect. | `docs/profiles.md` decision table (2026-08-14); `docs/conventions.md` |
| No Netmiko. The SSH layer is a self-written Paramiko client. | Written as closed on 2026-08-17 (P3T1). The reason recorded is that the session layer stays in-house. | `docs/profiles.md` decision table |
| No ntc-templates. Basic, standard and deep parsers are hand-written. | Output differs a lot across Huawei, H3C and DPtech, and the library does not cover the models on this site. | `docs/profiles.md` (closed 2026-08-17) |
| Paramiko is pinned to `>=3.5,<4`. | Newer major versions dropped SHA-1 KEX, and some access switches (S5720 is the named example) cannot connect without it. Stay on 3.x until device SSH algorithms are upgraded. The legacy offer is per connection. | `docs/conventions.md` (dependency notes); `docs/ops-ssh-hostkeys.md` |
| Host key checks are never bypassed. Strict TOFU, or reject on mismatch. | Safety of read-only credentials. | Invariant 4; `docs/ops-ssh-hostkeys.md` |

See [ssh session](../systems/ssh-session.md) and [vendor registry](../systems/vendor-registry.md), and [security](../security.md).

## Profiles and parsing

| Decision | Rationale | Record |
| --- | --- | --- |
| The basic profile is frozen. No new commands. Capability differences go into standard as optional commands. | A stable inspection floor. | `docs/profiles.md`; invariant 5 |
| The first standard profile has every command optional. | Differences between switches, firewalls and WLCs, or stack and temperature support, must not fail a whole device. Optional failures are recorded in `meta.commands[].error` and do not lower the success flag. | `docs/profiles.md` rules and the "required/optional sync" note |
| Parse warnings are visible but never deducted. Examples are `environment_unparsed` and `command_failed`. | The warning is a guardrail, so the cause is never hidden. It does not change P0 to P3 outcomes or health. | LAN-124, 2026-10-10; LAN-125, 2026-10-11 |
| Standard parsers declare `inputs`: the commands each section really reads. | Collect passes only ok outputs to parsers, so a failed command would otherwise look like empty output. | LAN-125, 2026-10-11 |
| Clock reliability is tracked through the report chain. The device NTP time is never trusted for age. | Device clocks can be wrong. The cockpit uses the collection date as the x-axis when the device clock is unreliable. | LAN-71, LAN-51 (archive). The LAN-38/39 numbers come from the ticket brief and are not in the files I read. |
| `--date` for collection is accepted only when it equals the local calendar day. | A past date would label today's device state with that date. | LAN-127, 2026-10-12 |

See [profiles](../primitives/profiles.md), [parsers](../systems/parsers/index.md) and [risk engine](../systems/analysis/risk-engine.md).

## Cockpit and delivery

| Decision | Rationale | Record |
| --- | --- | --- |
| The cockpit is a stdlib HTTP server bound only to `127.0.0.1:8766`. No Node, no outside network, no SSH, no model. | An offline, read-only workbench. A web prototype (LAN-45/46) was rolled back in favor of this one. | LAN-47, LAN-48 (2026-09-17); LAN-68 |
| `frontend/dist/` is committed. | The collector machine pulls code and runs Python. It never installs Node. `.gitignore` uses `/dist/` so `frontend/dist` stays tracked. | LAN-79, 2026-09-18 |
| Every scheduled entry runs through a PowerShell wrapper in `scripts/run_*.ps1`. | Windows Task Scheduler needs a stable exit code and log handling. | LAN-112, 2026-09-22; Phase 4 (archive) |
| Wrappers decouple stderr from `$ErrorActionPreference = Stop`. They use `python -u`, and the exit code equals the Python exit code. | In Windows PowerShell 5.1, stderr merged with `2>&1` becomes a terminating error and kills a batch on non-fatal output. | LAN-112 |
| The registration wrapper still rebuilds the index when generation logged stderr and exited 1. | The index is a cache and should stay as fresh as the files allow. No fifth scheduled task is added. | LAN-70, LAN-112 |
| Missing data is shown as null or `no_data`, never as 0 or healthy. | A false zero reads as a healthy device. | LAN-69 (archive); LAN-123 analysis validation |

See [cockpit workbench](../features/cockpit-workbench.md), [scheduling](../features/scheduling.md), and [lore](../lore.md) for the timeline.

## Related reading

- [Pitfalls](pitfalls.md) for the traps these decisions leave behind.
- [Architecture](../overview/architecture.md) for how the pieces fit.
- Cleanup notes live under `cleanup-opportunities/`.
