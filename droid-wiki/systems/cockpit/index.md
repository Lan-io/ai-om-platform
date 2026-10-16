# Cockpit

Active contributors: LanPZ, Lan-io

## Purpose

The cockpit backend turns the day folders written by nightly collection into something a browser can query. It has three jobs:

1. Keep a small SQLite index of per-day and per-device results.
2. Assemble typed read-model objects from that index, `analysis.json`, and the device inventory.
3. Serve those objects as JSON, plus the committed React bundle, from a Python-stdlib HTTP process on `127.0.0.1:8766`.

The filesystem stays the source of truth. `data/cockpit.sqlite` is a derived read cache. You can delete it and rebuild it at any time. Nothing in this package collects from devices, calls a model, or writes to `raw/`, `data/<day>/`, `reports/` or `backups/`.

The UI is documented in [Cockpit workbench](../../features/cockpit-workbench.md). The endpoint reference is in [HTTP API](../../api/index.md).

## Key abstractions

| Abstraction | What it is | Where |
| --- | --- | --- |
| Cockpit index | SQLite file with `day_index`, `device_index`, `schema_meta` tables. Derived, rebuildable. | `src/aion/cockpit/index.py` |
| `rebuild_index` | Writes index rows for one day or every discovered day. | `src/aion/cockpit/index.py` |
| `is_valid_analysis` | Strict structural check for `analysis.json`. Used by both the index and the read model. | `src/aion/cockpit/index.py` |
| Read model | `DaySummary`, `DeviceDay`, `RiskEvent` dataclasses and the `assemble_*` functions that fill them. | `src/aion/cockpit/models.py`, `src/aion/cockpit/read_model.py` |
| Display status | Eight-value enum (`healthy`, `info`, `warning`, `critical`, `collect_failed`, `not_run`, `no_data`, `parse_warning`) with a first-match mapping. | `src/aion/cockpit/read_model.py` |
| `dispatch` | Pure routing function: method + path in, `ApiResponse` out. | `src/aion/cockpit/api.py` |

## How it works

```mermaid
flowchart LR
    F["data/ and reports/ day folders<br/>summary.json, analysis.json,<br/>html and xlsx exports"] --> R["rebuild_cockpit_index.py"]
    R --> S[("data/cockpit.sqlite")]
    S --> M["read_model.assemble_*"]
    F -. "fallback when index<br/>is missing or stale" .-> M
    M --> A["api.dispatch<br/>127.0.0.1:8766"]
    A --> B["Browser<br/>frontend/dist"]
```

### Derived index

The nightly registration wrapper `scripts/run_registration_daily.ps1` runs `generate_registration.py` and then `scripts/rebuild_cockpit_index.py` for today (see [Registration](../registration.md)). `scripts/run_cockpit_api.ps1` rebuilds once more and then starts the server. A full scan is available through `--all-days`.

The index holds counts and per-device JSON projections. It never stores raw CLI output or backup `.cfg` bodies. Details are in [SQLite index](sqlite-index.md).

### Truth fallback

The read model never trusts the index blindly. `assemble_day` accepts the index only when all of these hold:

- the schema version is 2 or higher,
- the day row exists and has a `rebuilt_at` value,
- every stored `inspected`, `risks` and `parse_warnings` blob parses as the expected JSON type,
- a day that has `analysis.json` also has analysis columns filled in.

Otherwise it reads `analysis.json` straight from `reports/<day>/` and runs it through the same `is_valid_analysis` check. An `analysis.json` that exists but fails validation marks the day as corrupted. Devices then show `not_run` and the day cannot report `healthy`. A day with no `data/` and no `reports/` folder returns `no_data` as ordinary JSON, not an error. See [Read model and API](read-model-and-api.md).

### Offline serving model

`src/aion/cockpit/api.py` uses `ThreadingHTTPServer` bound to the constant `BIND_HOST = "127.0.0.1"`. `serve()` raises `ValueError` for any other host and the CLI has no `--host` flag. The process needs no Node, no network and no model. `frontend/dist` is a committed build. If it is missing, `GET /` returns a structured `frontend_missing` JSON body and the API keeps working.

Only `GET` is supported. Static hosting refuses URL prefixes `raw`, `data`, `backups`, `reports`, `logs` and `temp`. The two export routes only return `daily_inspection.html` or `registration.xlsx` from the matching `reports/<day>/` folder. Serving logs go through the wrapper described in [How to monitor](../../how-to-monitor.md).

### Hardening summary (LAN-123)

| Concern | Behavior |
| --- | --- |
| Concurrent access | WAL and `busy_timeout=5000` on writable connections. Read-only connections set only `busy_timeout`. |
| Lock vs corruption | Transient lock errors re-raise. Only confirmed corruption deletes and recreates the file. |
| Schema upgrade | v1 to v2 uses `ALTER TABLE ADD COLUMN`, no data loss. |
| Bad `analysis.json` | Rejected by `is_valid_analysis`, filesystem fallback, `not_run` instead of `healthy`. |
| Cost | `load_details=False` is the default for day, overview and history. |

## Integration points

- Upstream inputs: `summary_basic.json` / `summary_standard.json` under `data/<day>/` and `reports/<day>/analysis.json`. Shapes are in [Data contract](../../primitives/data-contract.md).
- Path helpers come from `aion.paths` (`cockpit_index_file`, `daily_analysis_file`, `registration_xlsx_file`, and others).
- Inventory comes from `docs/device-inventory.json` through `aion.inventory.load_inventory`. A failed load yields an empty list, not an error.
- The server wrapper calls `enforce_license` before binding.

## Entry points for modification

- New field in the per-device view: add it to `_INSPECTED_PROJECTION_KEYS` in `src/aion/cockpit/index.py`, to `_PASS_INSPECTED` or `_PASS_NTP` in `src/aion/cockpit/read_model.py`, and to `DeviceDay` in `src/aion/cockpit/models.py`.
- New schema column: bump `SCHEMA_VERSION`, extend `_SCHEMA_SQL`, add it to the `ALTER TABLE` lists in `_ensure_schema`, and keep `load_devices` working for older versions.
- New endpoint: add a branch in `dispatch` in `src/aion/cockpit/api.py` and a test in `tests/test_cockpit_api.py`.
- Status rules: change `display_status` and `_STATUS_RANK` together, and update `tests/test_cockpit_behavior.py`.

Do not add a write path, a collect call or a non-loopback bind. These are hard rules in `AGENTS.md`.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/cockpit/__init__.py` | Re-exports `main`, `rebuild_index`, `connect_index`, `RebuildResult`. |
| `src/aion/cockpit/index.py` | Schema, migration, corruption handling, per-day rebuild. |
| `src/aion/cockpit/cli.py` | Rebuild CLI (`--date`, `--all-days`, `--root`). |
| `src/aion/cockpit/queries.py` | Read-only SELECT helpers. |
| `src/aion/cockpit/read_model.py` | Assembly and status mapping. |
| `src/aion/cockpit/models.py` | Dataclasses and status ranking. |
| `src/aion/cockpit/api.py` | Routing, static hosting, exports, `serve()`. |
| `src/aion/cockpit/serve.py` | Server CLI (`--port`, `--root`). |
| `scripts/rebuild_cockpit_index.py` | Thin launcher for the rebuild CLI. |
| `scripts/serve_cockpit_api.py` | Thin launcher for the server CLI. |
| `tests/test_cockpit_index.py`, `tests/test_cockpit_api.py`, `tests/test_cockpit_behavior.py` | Contract tests. |

Sub-pages: [SQLite index](sqlite-index.md), [Read model and API](read-model-and-api.md).
