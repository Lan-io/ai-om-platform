# Getting started

Set up a working copy, run the checks, and exercise each stage by hand. Production scheduling is in [Deployment](../deployment.md).

## Prerequisites

- Windows 10/11 and Python 3.11+.
- For live collection only: the read-only account's private keys in `~/.ssh/`, named by each device's `ssh_key` field, and a machine on the office network.
- Node only if you change the cockpit UI. `frontend/dist` is committed.

## Install

```powershell
git clone https://github.com/Lan-io/ai-om-platform.git
cd ai-om-platform
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt pytest pyright
copy config\settings.example.yaml config\settings.yaml   # optional; defaults apply without it
```

`paramiko` is pinned below 4 on purpose: Paramiko 4 dropped the SHA-1 key exchange that older Huawei access switches still need. `config/settings.yaml` and `config/license.json` are per machine and gitignored. The license check is off by default.

## Verify

```powershell
.venv\Scripts\python.exe -m pytest tests          # 701 tests, no device access
.venv\Scripts\python.exe -m pyright src tests     # 0 errors expected
.venv\Scripts\python.exe scripts\_print_data_root.py
```

These are the same commands CI runs. Tests use temporary roots and fake SSH channels; they never touch the real data tree or a device.

## Run the stages by hand

Collection talks to real devices. Start with one device and never run `--all` unless the owner asks for it.

```powershell
python scripts\collect.py --profile basic --device-id dev-01
python scripts\collect.py --profile standard --device-id dev-01
```

This writes `raw/<today>/dev-01/`, `data/<today>/dev-01/` (section JSON plus `meta_<profile>.json`) and, for basic, `backups/<today>/dev-01.cfg`. Exit codes: `0` ok, `1` collection failed, `2` argument, inventory or config error. `--date` must equal today; anything else exits 2 before any connection.

Everything downstream reads only files on disk:

```powershell
python scripts\generate_daily_report.py [--date YYYY-MM-DD] [--no-markdown]
python scripts\generate_registration.py [--date YYYY-MM-DD]
python scripts\rebuild_cockpit_index.py --all-days     # first time on a machine with history
python scripts\serve_cockpit_api.py                    # then open http://127.0.0.1:8766/
```

To try analysis on a copy of real data, point `AION_DATA_ROOT` at the copy. See [Debugging](../how-to-contribute/debugging.md).

## Frontend (development machine only)

```powershell
cd frontend
npm ci
npm run dev      # Vite on 127.0.0.1, proxies /api and /export to :8766
npm run build    # tsc --noEmit + vite build -> frontend/dist
```

Commit the rebuilt `frontend/dist` with the source change. The collector never builds.

## Next

- [Architecture](architecture.md) for the big picture.
- [How to contribute](../how-to-contribute/index.md) for the change and PR loop.
