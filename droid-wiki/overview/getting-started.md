# Getting started

This page walks through setting up a working environment, running the test suite, and executing the main commands by hand before touching the nightly schedule.

## Prerequisites

- Windows 10/11 (the production collector is a single Windows machine)
- Python 3.11+
- SSH private keys for the read-only account under `~/.ssh/` (file names come from each device's `ssh_key` field in `docs/device-inventory.json`; there is no global key path setting)
- Git (for cloning; the repository also carries `frontend/dist` so the runtime machine needs no Node)

## Install

```powershell
git clone https://github.com/Lan-io/ai-om-platform.git
cd ai-om-platform
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

`requirements.txt` pins four runtime dependencies: `paramiko>=3.5,<4`, `PyYAML`, `jinja2`, and `openpyxl`. The paramiko pin is deliberate: Paramiko 4 removes SHA-1 key exchange, and several Huawei access switches still only offer those algorithms.

Copy the settings template and edit as needed (thresholds, timeouts, retention, optional data root):

```powershell
copy config\settings.example.yaml config\settings.yaml
```

`config/settings.yaml` is gitignored; `config/settings.example.yaml` is the reference copy. An offline license file (`config/license.json`) is optional and off by default (`license.required: false`); see [Licensing and data root](../features/licensing-and-data-root.md).

## Verify the environment

```powershell
python scripts\_print_data_root.py   # prints the resolved data root
python -m pytest                    # full suite (~620 tests)
pyright                             # type check, 0 errors expected
```

The suite uses the repo `.venv`; tests never open a real SSH session (host key checks and transports are mocked). See [Testing](../how-to-contribute/testing.md) for scoping test runs by module.

## Run a single device (safe first step)

```powershell
python scripts\collect.py --profile basic --device-id dev-01
```

This reads `docs/device-inventory.json`, connects with that device's `ssh_key`, runs the `basic` command table, and writes:

- `raw/YYYY-MM-DD/dev-01/<command>.txt` (raw output)
- `data/YYYY-MM-DD/dev-01/*.json` (parsed sections plus `meta_basic.json`)
- `backups/YYYY-MM-DD/dev-01.cfg` (running config)

Exit codes: `0` success, `1` collection failure, `2` argument/inventory/config error. Collection only accepts `--date` when it equals the collector's local today; past or future dates exit 2.

## Run the analysis chain

```powershell
python scripts\generate_daily_report.py                # today, from data/ already on disk
python scripts\generate_daily_report.py --date 2026-10-14
python scripts\generate_registration.py
python scripts\rebuild_cockpit_index.py --all-days    # first time on a machine with history
python scripts\serve_cockpit_api.py                   # then browse http://127.0.0.1:8766/
```

The report and registration read only `data/YYYY-MM-DD/` plus inventory; they never touch a device. Prefer `--all-days` for the first index rebuild so the 14-day matrix has history.

## Run everything the way the nightly schedule does

The four Task Scheduler wrappers in `scripts/` (`run_basic_all.ps1`, `run_standard_all.ps1`, `run_report_daily.ps1`, `run_registration_daily.ps1`) plus the weekly `run_cleanup.ps1` and the manual `run_cockpit_api.ps1` exist so PowerShell 5.1 stderr handling cannot kill a batch. Registration is the last daily step and ends with a cockpit index rebuild. Registration docs for the scheduled tasks are in `docs/ops-windows-basic-schedule.md`, `docs/ops-windows-standard-schedule.md`, `docs/ops-windows-report-schedule.md`, and `docs/ops-windows-registration-schedule.md`.

Batch collection (`--all`) runs devices in inventory order, single-process, sequentially. Do not
run the four daily tasks together. `StartWhenAvailable` is already set and is not ordered
recovery. The four daily wrappers share a pipeline lock (`temp/recovery/pipeline.lock`) and exit 3
when it is busy; the serial recovery coordinator behind it is code on main and is not registered.
See [Scheduling](../features/scheduling.md) and [Missed-window recovery](../systems/recovery.md).

## Frontend (development machine only)

The committed `frontend/dist` bundle is what the cockpit serves. To change cockpit pages:

```powershell
cd frontend
npm ci
npm run build     # tsc --noEmit + vite build, writes dist/
```

Commit the rebuilt `dist` together with the source change. The collection machine never runs npm.

## Where to go next

- [Systems](../systems/index.md) for a tour of the subsystems
- [Development workflow](../how-to-contribute/development-workflow.md) for the change/PR/doc-sync loop used in this repo
- [Debugging](../how-to-contribute/debugging.md) when a run misbehaves
