# Licensing and data root

Active contributors: LanPZ, Lan-io

## Purpose

Two small mechanisms control where the platform runs and where it writes. The offline license hook (LAN-74) can stop a process from starting when a license file is missing or expired. The data root separation (LAN-72) lets the program tree and the runtime data tree live in different places. Both exist to make machine migration simple. Neither adds network calls.

The full migration runbook is `docs/ops-windows-migrate.md`. The [deployment](../deployment.md) page gives the wider picture.

## Key abstractions

| Name | What it is |
| --- | --- |
| `license.json` | Program-root `config/license.json`, gitignored. Example in `config/license.example.json`. |
| `license.required` | Boolean in `config/settings.yaml`. Default `false`. |
| `evaluate_license` / `enforce_license` | Check functions in `src/aion/license.py`. The second raises `ConfigError`. |
| Program root | The repo: source, `frontend/dist`, `config/`, `docs/device-inventory.json`, `.venv`. |
| Data root | Parent of `raw/`, `data/`, `reports/`, `backups/`, `logs/` and `data/cockpit.sqlite`. |
| `resolve_data_root` | Single resolver in `src/aion/config.py`. |
| `AION_DATA_ROOT` | Environment override for the data root. |

## How it works

### License file

The file is a JSON object with these keys, checked in `src/aion/license.py`:

- `issued_to`: non-empty string.
- `expires`: strict `YYYY-MM-DD` string. Loose forms like `2026-1-5` are rejected.
- `note`: optional, must be a string if present.

The check passes when `expires >= today`, using the local calendar date (`date.today()`, the same clock as the daily inspection). There is no online activation, no hardware binding and no signature.

| `license.required` | File state | Result |
| --- | --- | --- |
| false (default) | absent | allowed |
| false | present | structure and expiry still checked |
| true | absent, malformed or expired | denied |

A non-boolean `required` value is a `ConfigError`. The file is always looked up under the program root, never under the data root.

### Where it is checked

Collect, report, registration and cockpit start check the license right after settings load. A failure exits with code 2 and writes an `[error]` line to the log in the data root `logs/`. `scripts/cleanup_old_data.py` does not check it, so retention cleanup still works without a license.

Without a license and with `required=false`, everything runs as before, including live collection. The cockpit workbench is described in [cockpit workbench](cockpit-workbench.md).

### Data root precedence

`resolve_data_root` (defined in `src/aion/config.py`) uses one order for the whole repo:

1. Non-empty `AION_DATA_ROOT` environment variable.
2. Non-empty `paths.data_root` in `config/settings.yaml`.
3. The program root.

Relative values expand against the program root. Empty or missing means "not split", and then the repo root holds both program and data. A wrong type raises `ConfigError` (exit 2). Do not hard-code drive letters.

`src/aion/paths.py` builds every path (`raw/`, `data/`, `reports/`, `backups/`, `data/cockpit.sqlite`) from this resolver, so scripts do not compute their own. PowerShell wrappers ask `scripts/_print_data_root.py` for the value and write their logs under it. The working directory stays the program root.

### No automatic migration

Nothing moves data for you, and symlinks are not the primary mechanism. To split, copy the data tree by hand and then set `paths.data_root` or `AION_DATA_ROOT`. Use one of the two, not both with different values. This keeps the behavior explicit and avoids partial moves on a production collector.

### Machine migration summary

Moves:

- Git repository with committed `frontend/dist/`, and the `.venv` (or rebuild it with Python 3.11+ and `requirements.txt`).
- `docs/device-inventory.json`, including any uncommitted edits.
- Runtime dirs `data/`, `reports/`, `raw/`, `backups/`, and `logs/` if history is wanted.

Does not move:

- `config/settings.yaml`: write a fresh one from `config/settings.example.yaml`.
- `config/license.json`: recreate in the program root if enforcement is wanted.
- SSH private keys in `~/.ssh/`: place them for the new user by hand.
- `data/cockpit.sqlite`: rebuild with `python scripts/rebuild_cockpit_index.py --all-days`.
- `node_modules/`: not needed.

Do not run `collect.py --all` during migration, and do not register the cockpit as a scheduled task. The four daily batches are registered as before. See [daily inspection workflow](daily-inspection-workflow.md) and [security](../security.md) for key and host-key policy.

## Integration points

- `src/aion/config.py` loads settings and owns `resolve_data_root`.
- Collect, report, registration and `scripts/serve_cockpit_api.py` call the license check after settings load.
- Windows wrappers in `scripts/` use `scripts/_print_data_root.py` for log paths.
- Cockpit index location comes from `cockpit_index_file` in `src/aion/paths.py`. See [cockpit backend](../systems/cockpit/index.md).

## Entry points for modification

- License rules or fields: `src/aion/license.py`, plus its tests and `config/license.example.json`.
- New command that should be gated: call `enforce_license` after settings load.
- New runtime directory: add a helper in `src/aion/paths.py` using `_data_base`.
- Resolution order: only `resolve_data_root` in `src/aion/config.py`. Do not add another resolver.
- Docs to keep aligned: `docs/conventions.md` and `docs/ops-windows-migrate.md`.

## Key source files

| Path | Role |
| --- | --- |
| `src/aion/license.py` | License parsing and enforcement |
| `src/aion/paths.py` | Data-root-based path helpers |
| `src/aion/config.py` | Settings load, `resolve_data_root` |
| `config/settings.example.yaml` | `license.required`, `paths.data_root` |
| `config/license.example.json` | License file template |
| `scripts/_print_data_root.py` | Data root query for wrappers |
| `docs/ops-windows-migrate.md` | Migration runbook |
| `docs/conventions.md` | Program root, data root and license rules |
