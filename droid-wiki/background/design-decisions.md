# Design decisions

Active contributors: LanPZ, Lan-io

## Purpose

This page lists the major design choices and the reason behind each. Every row points to the doc that records it. For the mechanics, follow the links into [architecture](../overview/architecture.md) and the system pages. For what went wrong around these choices, see [pitfalls](pitfalls.md).

## Deployment and data

| Decision | Rationale | Record |
| --- | --- | --- |
| One Windows machine hosts collection, file truth and the cockpit index. | It replaced an earlier dual-machine design where a collector pushed to a Linux/Kylin VM over an API. There is now no "push to platform" API. | `docs/archive/progress-phase0-5.md`; `AGENTS.md` Architecture |
| The filesystem is the single source of truth. SQLite (`data/cockpit.sqlite`) is a derived, rebuildable read cache. | The index can be dropped and rebuilt from `data/`, `reports/`, `backups/`. Any bad index row must fall back to `analysis.json`. | `assemble_day` fallback in `src/aion/cockpit/read_model.py`; invariant 7 in `PROGRESS.md` |
| Date-first directory layout with the device id, for example `data/YYYY-MM-DD/<device-id>/`. Never the management IP or hostname. | One layout for every vendor. Names do not change when an address or hostname changes. | `docs/conventions.md` (layout section); `AGENTS.md` Hard Rules |
| `meta_<profile>.json` and `summary_<profile>.json` are the truth files. `meta.json` is a convenience copy of the last run. | Several profiles can run on the same day without overwriting each other's status. | `docs/profiles.md` rule 5; `docs/conventions.md` |
| Program root is separate from data root. Resolution order: `AION_DATA_ROOT`, then `paths.data_root`, then the repo root. There is no automatic migration. | Code updates and runtime data move independently. A machine move needs only git clone, a venv, and a copy of the data directories. | `docs/ops-windows-migrate.md`; `docs/conventions.md` |
| An offline license is an expiry date check only (`config/license.json`, default `license.required=false`). | It is not a product feature: no online activation and no hardware binding. | `docs/conventions.md`; `docs/archive/progress-phase0-5.md` |

See also [licensing and data root](../features/licensing-and-data-root.md) and [data contract](../primitives/data-contract.md).

## Recovery and locking

| Decision | Rationale | Record |
| --- | --- | --- |
| The four daily wrappers and the recovery coordinator share one kernel exclusive file lock at program-root `temp/recovery/pipeline.lock`. A second file, `temp/recovery/coordinator.lock`, makes orchestration single-instance. | Same-second scheduler starts once left the report or the index out of order. The OS releases the handle when the last handle closes, even after a crash, and an inherited handle survives the PowerShell parent. No PID file to steal. | `docs/ops-windows-recovery.md` |
| A busy lock exits 3 and skips that stage. The skip is not a queue. | Forcing order through queued catch-up is how `StartWhenAvailable` misled operators. An explicit skip is visible in `temp/recovery/pipeline-skips.log`. | `docs/ops-windows-recovery.md` |
| The coordinator never re-runs collection over an ambiguous day; report and registration may be repaired once. | A full collection rewrites that day's `raw/` and `data/`. Report and registration only write derived files. | `docs/ops-windows-recovery.md` |
| Recovery stage commands never take a historical date or an all-days switch. The office-network probe reads only an operator-approved `config/recovery.yaml` (gitignored; the committed example is `approved: false` with no targets). | No guessed office address, gateway or device lives in Git, and no collection runs off the office network. Unapproved rules fail closed before any stage. | `docs/ops-windows-recovery.md`; `config/recovery.example.yaml` |

The mechanics are on the [Missed-window recovery](../systems/recovery.md) page.

## Runtime and dependencies

| Decision | Rationale | Record |
| --- | --- | --- |
| No model calls at runtime. Daily inspection, reports, registration and the cockpit are deterministic Python. Models are for development and complex fault analysis only. | Repeatable output, offline operation, no external dependency. | Invariant 1 in `PROGRESS.md`; `AGENTS.md` |
| Vendor dispatch uses a plugin registry (decision "R1") in `src/aion/vendors/` with `supports` / `commands` / `parse`. Collect only looks things up. Command tables stay in `src/aion/profiles/`. | Vendor differences go through the `vendor` field, not `hostname` or IP branches or `if/elif` inside collect. | `docs/profiles.md` decision table; `docs/conventions.md` |
| No Netmiko. The SSH layer is a self-written Paramiko client. | The session layer stays in-house. | `docs/profiles.md` decision table |
| No ntc-templates. Basic, standard and deep parsers are hand-written. | Output differs a lot across Huawei, H3C and DPtech, and the library does not cover the models on this site. | `docs/profiles.md` |
| Paramiko is pinned to `>=3.5,<4`. | Newer major versions dropped SHA-1 KEX, and some access switches (S5720 is the named example) cannot connect without it. Stay on 3.x until device SSH algorithms are upgraded. The legacy offer is per connection. | `docs/conventions.md` (dependency notes); `docs/ops-ssh-hostkeys.md` |
| Host key checks are never bypassed. Strict TOFU, or reject on mismatch. | Safety of read-only credentials. | Invariant 4; `docs/ops-ssh-hostkeys.md` |

See [ssh session](../systems/ssh-session.md) and [vendor registry](../systems/vendor-registry.md), and [security](../security.md).

## Profiles and parsing

| Decision | Rationale | Record |
| --- | --- | --- |
| The basic profile is frozen. No new commands. Capability differences go into standard as optional commands. | A stable inspection floor. | `docs/profiles.md`; invariant 5 |
| The first standard profile has every command optional. | Differences between switches, firewalls and WLCs, or stack and temperature support, must not fail a whole device. Optional failures are recorded in `meta.commands[].error` and do not lower the success flag. | `docs/profiles.md` rules and the "required/optional sync" note |
| Parse warnings are visible but never deducted. Examples are `environment_unparsed` and `command_failed`. | The warning is a guardrail, so the cause is never hidden. It does not change P0 to P3 outcomes or health. | `docs/reporting.md` |
| Standard parsers declare `inputs`: the commands each section really reads. | Collect passes only ok outputs to parsers, so a failed command would otherwise look like empty output. | `docs/profiles.md`; `PROGRESS.md` |
| Clock reliability is tracked through the report chain. The device NTP time is never trusted for age. | Device clocks can be wrong. The cockpit uses the collection date as the x-axis when the device clock is unreliable. | `docs/reporting.md` |
| `--date` for collection is accepted only when it equals the local calendar day. | A past date would label today's device state with that date. | `PROGRESS.md` |

See [profiles](../primitives/profiles.md), [parsers](../systems/parsers/index.md) and [risk engine](../systems/analysis/risk-engine.md).

## Cockpit and delivery

| Decision | Rationale | Record |
| --- | --- | --- |
| The cockpit is a stdlib HTTP server bound only to `127.0.0.1:8766`. No Node, no outside network, no SSH, no model. | An offline, read-only workbench. An earlier web prototype was rolled back in favor of this one. | `AGENTS.md` Architecture; `docs/archive/progress-phase0-5.md` |
| `frontend/dist/` is committed. | The collector machine pulls code and runs Python. It never installs Node. `.gitignore` uses `/dist/` so `frontend/dist` stays tracked. | `docs/conventions.md`; `.gitignore` |
| Every scheduled entry runs through a PowerShell wrapper in `scripts/run_*.ps1`. | Windows Task Scheduler needs a stable exit code and log handling. | `docs/archive/progress-phase0-5.md` |
| Wrappers decouple stderr from `$ErrorActionPreference = Stop`. They use `python -u`, and the exit code equals the Python exit code. | In Windows PowerShell 5.1, stderr merged with `2>&1` becomes a terminating error and kills a batch on non-fatal output. | `docs/archive/progress-phase0-5.md` |
| The registration wrapper still rebuilds the index when generation logged stderr and exited 1. | The index is a cache and should stay as fresh as the files allow. No fifth scheduled task is added. | `docs/archive/progress-phase0-5.md` |
| Missing data is shown as null or `no_data`, never as 0 or healthy. | A false zero reads as a healthy device. | `docs/archive/progress-phase0-5.md`; `PROGRESS.md` |

See [cockpit workbench](../features/cockpit-workbench.md) and [scheduling](../features/scheduling.md).

## Related reading

- [Pitfalls](pitfalls.md) for the traps these decisions leave behind.
- [Architecture](../overview/architecture.md) for how the pieces fit.
- Cleanup notes live under `cleanup-opportunities/`.
