# Deployment

"Deployed" means one Windows host with a git checkout, a `.venv`, the inventory, SSH keys and four registered daily tasks. There is no CI/CD release, container or server fleet; an update is `git pull`. The shape is drawn on [Architecture § 7](overview/architecture.md#7-deployment). Step-by-step runbooks live in `docs/ops-windows-*.md` and win over this page.

## Prerequisites

| Item | Requirement |
| --- | --- |
| Host | Windows on the office network. Never collect off the office network. |
| Python | 3.11+ `.venv` in the program root, `pip install -r requirements.txt`. No Node. |
| Code | Git checkout including the committed `frontend/dist/`. |
| Inventory | `docs/device-inventory.json` (copy uncommitted edits by hand). |
| Keys | Read-only private keys in the task user's `~/.ssh/`, named by each device's `ssh_key`. Never in scripts or task arguments. |
| Host keys | `~/.ssh/known_hosts`; the first collection appends entries (TOFU). Never disable the check. |
| Settings | `config/settings.yaml`, written fresh from `config/settings.example.yaml` (gitignored). |

## Register the tasks

Each runbook has the exact `Register-ScheduledTask` script; run it from the program root. All tasks call `powershell.exe -NoProfile -ExecutionPolicy Bypass -File <repo>\scripts\<wrapper>.ps1`, start in the repo root, and run as the logged-on user (Interactive, Limited) so Python can read `~/.ssh`.

| Task | Runbook |
| --- | --- |
| `AI-OM-basic-daily` 02:30 | `docs/ops-windows-basic-schedule.md` |
| `AI-OM-standard-daily` 03:30 | `docs/ops-windows-standard-schedule.md` |
| `AI-OM-report-daily` 04:00 | `docs/ops-windows-report-schedule.md` |
| `AI-OM-registration-daily` 04:15 | `docs/ops-windows-registration-schedule.md` |
| `AI-OM-cleanup-weekly` Sun 05:00 (optional) | `docs/ops-windows-cleanup-schedule.md` |

- Report, registration and cleanup reuse the `Principal` of an existing daily task; on a WORKGROUP host `USERDOMAIN\USERNAME` may fail to map to a SID.
- Do not rename tasks, change trigger times, add a fifth daily task, add an `EndBoundary`, or register the cockpit or the recovery coordinator.
- Verify with `Start-ScheduledTask` then `Get-ScheduledTaskInfo`, and check the day's `summary_<profile>.json` or `reports/YYYY-MM-DD/`.

Behaviour and caveats of the chain: [Daily inspection workflow](features/daily-inspection-workflow.md).

## Start the cockpit

Started by hand, never scheduled (`docs/ops-windows-cockpit.md`):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_cockpit_api.ps1
```

The wrapper rebuilds today's index, then serves `http://127.0.0.1:8766/` until `Ctrl+C`; its log is `logs/cockpit-api-YYYY-MM-DD.log`. On a host that already holds several days, run `python scripts\rebuild_cockpit_index.py --all-days` once first, or the timeline matrix shows only today.

## Separate program and data roots (optional)

By default the repo holds both. To move runtime data elsewhere, copy the whole data tree by hand, then set **one** of:

1. `AION_DATA_ROOT` (environment, e.g. on the task), or
2. `paths.data_root` in `config/settings.yaml`.

`resolve_data_root()` applies that order and falls back to the program root; relative values expand from the program root. The data root holds `raw/ data/ backups/ reports/ logs/` and `data/cockpit.sqlite`. Code, `frontend/dist`, inventory, `config/`, `.venv`, wrappers and `temp/recovery/` locks stay in the program root. No drive letters are written into the repo.

## Offline license (optional)

Off by default (`license.required: false`). To require it, copy `config/license.example.json` to `config/license.json` in the **program root**, fill `issued_to` and `expires` (`YYYY-MM-DD`), and set `license.required: true`. When enforced, collect, report, registration and the cockpit server exit 2 with an `[error]` line on a missing, malformed or expired file; cleanup never checks it. A present file is validated even when not required. It is an expiry date check, not access control ([Security](security.md)).

## Machine migration

Runbook: `docs/ops-windows-migrate.md`. No Node, and no `collect.py --all` during the move.

| Move | Recreate on the new host | Never move |
| --- | --- | --- |
| Git checkout (with `frontend/dist`) | `.venv` (or copy it) | `config/settings.yaml` (may hold old paths) |
| `docs/device-inventory.json` | `config/settings.yaml` from the example | `config/license.json` (recreate if needed) |
| `data/ reports/ raw/ backups/`, and `logs/` if history is wanted | The scheduled tasks | `~/.ssh` keys (place by hand) |
| | `data/cockpit.sqlite` via `--all-days` | `node_modules/` |

Order on the new host: repo + `.venv` + settings + keys → copy runtime trees → register the four tasks → `rebuild_cockpit_index.py --all-days` → start the cockpit. Done when the page loads (not `frontend_missing`), the matrix shows the copied days, and no `node.exe` runs.

## Backups of the host

Git holds no runtime data, and nothing in the repo backs it up. A lost data root cannot be rebuilt from Git; only the cockpit index can be regenerated. Back up the data root and the key files with the site's own tooling.
