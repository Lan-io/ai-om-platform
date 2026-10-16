# Cockpit HTTP API

Active contributors: LanPZ, Lan-io

## Purpose

The cockpit server gives the offline workbench a small, read-only HTTP surface. It answers `GET` requests only. It serves the committed React build from `frontend/dist`, a JSON API under `/api/`, and two file downloads under `/export/`. It never collects, never calls a model and never writes. This page lists every route and the contract the JSON keeps.

For how the read model is built, see [Read model and API](../systems/cockpit/read-model-and-api.md) and [SQLite index](../systems/cockpit/sqlite-index.md). For the user view, see [Cockpit workbench](../features/cockpit-workbench.md).

## Key abstractions

| Route | Query params | Returns |
| --- | --- | --- |
| `GET /api/overview` | `date` | Day summary without the device list, plus an `attention` list of compact devices that need a look |
| `GET /api/day` | `date` | Full day summary with every device (`load_details=False`) |
| `GET /api/history` | `date`, `days` | Per-day summaries ending at `date` |
| `GET /api/device/{id}` | `date` | One `DeviceDay` with details loaded |
| `GET /api/device/{id}/history` | `date`, `days` | History for one device |
| `GET /export/daily_inspection.html` | `date` | Archived daily report, sent as an attachment |
| `GET /export/registration.xlsx` | `date` | Archived registration workbook, sent as an attachment |
| `GET /` and other non-API paths | none | Static file from `frontend/dist`, or the `index.html` fallback |

Device ids must match `[A-Za-z0-9_-]+`. Any other shape is a 404 `not_found`.

### Parameter rules

- `date` is `YYYY-MM-DD`. If missing or empty, the server uses the local date of the machine. A bad value returns 400 `invalid_date`.
- `days` is an integer. Missing or empty gives 14. Values below 1 become 1. Values above 90 become 90. A non-integer returns 400 `invalid_days`. The limits are `_HISTORY_DEFAULT_DAYS` and `_HISTORY_MAX_DAYS` in `src/aion/cockpit/read_model.py`, applied by `clamp_history_days`.
- A path containing a `..` segment returns 404.

### Errors

Errors are JSON with `error` and `message`, plus context fields.

| Status | `error` | When |
| --- | --- | --- |
| 400 | `invalid_date`, `invalid_days` | Bad query value |
| 404 | `not_found` | Unknown path, unknown export name, forbidden static prefix, missing asset file |
| 404 | `unknown_device` | Id not in inventory or index (device routes) |
| 404 | `export_missing` | The named file is not in `reports/<date>/`, or cannot be read |
| 405 | `method_not_allowed` | Any method other than `GET` |

### Static serving

`serve_frontend` resolves paths inside `frontend/dist` only. It rejects anything that escapes the directory. URL prefixes `raw`, `data`, `backups`, `reports`, `logs` and `temp` always return 404. An unknown path with a known asset suffix (`.js`, `.css`, `.png` and so on) returns 404. Other unknown paths return `index.html`, so client-side routes work.

If `frontend/dist` or its `index.html` is missing, the server returns a structured JSON body with `error: "frontend_missing"` and a hint to run `git pull`. The status is 200, not 500. The JSON API keeps working. The collector never installs Node. The dist folder is committed (LAN-79).

### Exports

Exports are whole-file reads. The server calls `read_bytes()` and sends the body with `Content-Length` and `Content-Disposition: attachment; filename="<name>"`. It does not stream. Only two names are allowed. `resolve_export_file` checks that the target sits inside `reports/<date>/` and is a real file with the exact name.

### Response headers

Every response carries `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and `Content-Security-Policy: default-src 'self'`. Request logging is turned off.

## How it works

```mermaid
sequenceDiagram
    participant B as Browser
    participant H as CockpitAPIHandler
    participant D as dispatch()
    participant R as read_model
    participant S as SQLite index + files
    B->>H: GET /api/day?date=2025-01-15
    H->>D: path, root, program_root
    D->>D: parse date, check method
    D->>R: assemble_day(root, day)
    R->>S: read-only index query, filesystem fallback
    S-->>R: rows / analysis.json
    R-->>D: DaySummary
    D-->>H: ApiResponse(200, JSON)
    H-->>B: body + security headers
```

`make_handler` builds a `BaseHTTPRequestHandler` subclass. `do_GET` and `do_POST` both call `dispatch`. POST therefore gets the same 405 JSON body as any other non-GET method. `serve` wraps the handler in `ThreadingHTTPServer`. It raises `ValueError` if `host` is anything other than `127.0.0.1`.

`root` is the data root (holds `data/` and `reports/`). `program_root` is the repo root (holds `frontend/dist`). They are the same directory when `--root` is given.

### JSON contract invariants

These hold for `/api/overview`, `/api/day` and the device routes. See also [Data contract](../primitives/data-contract.md).

- `attempted`, `inspected`, `failed` and `not_run` are separate counts. They do not mean the same thing. `attempted` counts devices with a basic or standard status of `ok` or `fail`. `failed` is the `collect_failed` status count. `not_run` is the `not_run` status count.
- A day with no data and no reports has `day_status: "no_data"`. All of its counts (`attempted`, `inspected`, `failed`, `not_run`, `high_risk`, `info`, `risk_total`) are `null`, not 0. Zero would claim a clean day.
- Missing or empty days return structured JSON with status 200. A corrupt `analysis.json` downgrades a `healthy` day to `not_run` instead of raising.
- `DeviceDay` carries `clock_unreliable` and `device_recorded_time` when the data has them, so the UI can warn about drifted device clocks.

## What the API never exposes

- Nothing from `raw/`, per-command JSON, or `backups/*.cfg`. No route reads them. The static handler blocks those URL prefixes.
- No `POST`, `PUT`, `PATCH` or `DELETE`. All return 405.
- No collection trigger, no model call, no settings or secrets.
- Only the two named report files from `reports/<date>/`. No directory listing.

## Server flags and exit codes

Run `python scripts/serve_cockpit_api.py`. The script is a thin wrapper for `aion.cockpit.serve.main`.

| Flag | Default | Meaning |
| --- | --- | --- |
| `--port` | 8766 | TCP port, 1 to 65535 |
| `--root` | resolved data root | Data tree holding `data/` and `reports/`. Also used as the program root |

There is no `--host`. The bind address is the constant `BIND_HOST = "127.0.0.1"`.

| Exit code | Meaning |
| --- | --- |
| 0 | Server stopped (Ctrl+C) |
| 2 | Bad arguments, port out of range, `--root` not a directory, `ConfigError` (including a failed license check), or the port could not be bound |

At startup the script loads settings and calls `enforce_license`. See [Security](../security.md) and [Licensing and data root](../features/licensing-and-data-root.md).

## Integration points

- The read model reads the derived SQLite index and falls back to filesystem truth. See [Read model and API](../systems/cockpit/read-model-and-api.md).
- The index is rebuilt from `data/` and `reports/`. See [SQLite index](../systems/cockpit/sqlite-index.md).
- Exports are the files written by [Report](../systems/report.md) and [Registration](../systems/registration.md).
- The React workbench is described in [Cockpit workbench](../features/cockpit-workbench.md).

## Key source files

| File | Role |
| --- | --- |
| `src/aion/cockpit/api.py` | Routing (`dispatch`), static serving, exports, handler, `serve` |
| `src/aion/cockpit/serve.py` | CLI parser, license check, startup messages, exit codes |
| `src/aion/cockpit/read_model.py` | `assemble_*` functions, count rules, `clamp_history_days` |
| `scripts/serve_cockpit_api.py` | Script entry point |
| `tests/test_cockpit_api.py` | API tests |
