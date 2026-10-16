# Read model and API

Active contributors: LanPZ, Lan-io

## Purpose

This layer reads the [SQLite index](sqlite-index.md), `analysis.json` and the inventory, and builds the objects the browser needs. It then exposes them over a loopback-only HTTP server. The package overview is on the [Cockpit](index.md) page. Endpoint-by-endpoint reference lives in [HTTP API](../../api/index.md). This page covers the rules behind it.

## Key abstractions

| Name | Meaning |
| --- | --- |
| `DeviceDay` | One device on one day: display status, inventory fields, statuses, risk level, `RiskEvent` list, parse warnings, backup, CPU/memory, NTP and clock fields. Has `to_dict(compact=)` and `to_cell()`. |
| `DaySummary` | One day: `day_status`, presence flags, counts, `status_counts`, device list, health score and level. `to_dict(include_devices=)`. |
| `RiskEvent` | One risk row with problem, impact, recommendation, trend status and clock flags. |
| `DisplayStatus` | Literal of eight statuses. `worst_status` rolls devices up using `_STATUS_RANK` (`no_data` < `critical` < `collect_failed` < `warning` < `parse_warning` < `info` < `not_run` < `healthy`). |
| `display_status` | First-match-wins mapping for one device. |
| `ApiResponse` | Frozen dataclass: status, body bytes, content type, extra headers. |
| `dispatch` | Route function, testable without a socket. |

## How it works

### Per-device status mapping

`display_status` in `src/aion/cockpit/read_model.py` checks in this order:

1. No `data/` and no `reports/` folder: `no_data`.
2. In inventory but no index row and not in analysis: `not_run`.
3. Basic or standard status is `fail`: `collect_failed`.
4. Risk level P0: `critical`. P1 or P2: `warning`. P3: `info`.
5. Parse warnings present: `parse_warning`.
6. Analysis was corrupted: `not_run`.
7. Basic or standard status `ok`, or device found in analysis: `healthy`.
8. Otherwise `not_run`.

Risk level for a device comes from the index row first, then the inspected row's `worst_severity`, then the worst severity across its risk rows. The code does not add its own deductions. Severity semantics belong to the report layer, not here.

### assemble_day

`assemble_day(root, day, conn=None, inventory=None, program_root=None, load_details=False)` is the core function. Steps:

1. Check folder and export-file presence on disk.
2. Load inventory through `load_inventory_meta`. It looks under `root/docs` first, then `program_root/docs`. A failed load returns `[]`.
3. Use the supplied connection or open one read-only. Read `day_index` and `device_index` rows.
4. Decide whether the v2 projection is valid. It must have schema 2 or higher, a `rebuilt_at`, parseable JSON columns of the right type, and filled analysis columns when `has_analysis_json` is 1. One bad blob invalidates the whole projection.
5. Load `analysis.json` from disk when `load_details` is true or the projection is not valid. When the projection is valid and `load_details` is false, use the index columns and parsed blobs and skip the file entirely.
6. If analysis fell back to disk, drop `risk_level` from index rows so stale index values cannot outrank the fresh file.
7. Mark `analysis_corrupted` when an `analysis.json` file (or `has_analysis_json = 1`) exists but no valid analysis loaded.
8. Build device rows from inventory order, then extra ids sorted. Each goes through `assemble_device_day`.
9. Roll up counts. With no source folders, counts are `None` and the day status is `no_data`. A corrupted day cannot be `healthy`; it becomes `not_run`. Without analysis, `inspected` is the number of devices with an `ok` status and risk counts stay `None`.

### Lazy loading

Defaults are `load_details=False` for `assemble_day`, `assemble_overview` and the history functions. The single-device endpoint passes `load_details=True`. History calls share one read-only connection across the whole span and pass the inventory in once.

### History

`clamp_history_days` returns 14 for missing input, and clamps to the range 1 to 90. `assemble_history` returns `end`, `days`, and one row per device with a `cells` list (`date`, `status`, `parse_warning`). Inventory devices come first, in order, then unknown extras sorted by id. A device absent from a day gets `not_run`, or the day status if the whole day has no data.

`assemble_device_history` returns `None` only when the device is neither in inventory nor found on any day in the span. The API turns that into a 404 `unknown_device`.

### Routes

`dispatch` in `src/aion/cockpit/api.py` handles these paths:

| Path | Behavior |
| --- | --- |
| `GET /api/overview` | Day summary without devices, plus an `attention` list of compact devices in `critical`, `warning` or `collect_failed`. |
| `GET /api/day` | Full `DaySummary` with devices, `load_details=False`. |
| `GET /api/history?days=N` | History matrix. |
| `GET /api/device/{id}` | One `DeviceDay` with details. |
| `GET /api/device/{id}/history?days=N` | Per-device list across the span. |
| `GET /export/daily_inspection.html` | Attachment from `reports/<day>/`. |
| `GET /export/registration.xlsx` | Attachment from `reports/<day>/`. |
| any other `/api/...` | 404 `not_found`. |
| everything else | Static frontend. |

All take an optional `date=YYYY-MM-DD`, defaulting to today.

Error handling:

- Bad `date`: 400 `invalid_date`. Bad `days`: 400 `invalid_days`.
- Method other than GET: 405 `method_not_allowed`.
- A path containing `..`, or a device id outside `[A-Za-z0-9_-]`: 404.
- Unknown device: 404 `unknown_device`.
- Missing export: 404 `export_missing`.
- A day with no data is a 200 response with `day_status: "no_data"`, not an error.

### Exports

`resolve_export_file` allows only the two names in `_EXPORT_TYPES`. It resolves the target and requires it to sit inside `reports/<day>/` inside `reports/`, and the file name to match. The handler reads the file into memory and sends it with `Content-Disposition: attachment`. It is not chunked streaming; the files are small daily artifacts.

### Static hosting

`serve_frontend` serves `frontend/dist` from the program root. Rules:

- URL prefixes `raw`, `data`, `backups`, `reports`, `logs`, `temp` return 404.
- Resolved paths must stay inside `dist`.
- An existing file is returned with a content type from a fixed map, falling back to `mimetypes`.
- A missing file with an asset suffix (`.js`, `.css`, `.png`, and so on) is 404.
- Any other missing path returns `index.html`, so client-side routes work.
- If `dist` or `index.html` is absent, the response is a 200 JSON body with `error: "frontend_missing"`, a hint to `git pull`, and a pointer to `/api/overview`.

Every response carries `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and `Content-Security-Policy: default-src 'self'`. The handler suppresses stdlib access logging.

### Server process

`scripts/serve_cockpit_api.py` calls `aion.cockpit.serve.main`. Options: `--port` (1 to 65535, default 8766) and `--root`. With `--root`, the same directory is used as both data root and program root. Without it, the data root comes from `resolve_data_root()` and the program root is the project root. The server checks the license through `enforce_license`, binds `127.0.0.1`, and prints the available routes. Exit code 2 covers invalid arguments, a bad root, config errors, and a port that cannot be bound.

## Integration points

- Index producers and `is_valid_analysis`: [SQLite index](sqlite-index.md).
- Consumer: [Cockpit workbench](../../features/cockpit-workbench.md), which fetches these routes from the same origin.
- Input shapes: [Data contract](../../primitives/data-contract.md).
- Log and run conventions: [How to monitor](../../how-to-monitor.md).

## Entry points for modification

- Change status precedence: `display_status` and `_STATUS_RANK`. Both are covered by `tests/test_cockpit_behavior.py`.
- Change history limits: `_HISTORY_DEFAULT_DAYS` and `_HISTORY_MAX_DAYS` in `src/aion/cockpit/read_model.py`.
- Add a field to JSON output: `to_dict` or `to_cell` in `src/aion/cockpit/models.py`, plus the `_PASS_*` tuples if it passes through from `inspected[]`.
- Add a route: new branch in `dispatch`, before the catch-all `/api/` 404.
- Add an export type: extend `_EXPORT_TYPES` and the matching `aion.paths` helper.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/cockpit/read_model.py` | `assemble_day`, `assemble_overview`, `assemble_device`, `assemble_history`, `assemble_device_history`, `display_status`. |
| `src/aion/cockpit/models.py` | `DeviceDay`, `DaySummary`, `RiskEvent`, status ranking. |
| `src/aion/cockpit/queries.py` | `open_index_readonly`, `load_day`, `load_devices`, `get_schema_version`. |
| `src/aion/cockpit/api.py` | `dispatch`, exports, static hosting, `serve`. |
| `src/aion/cockpit/serve.py` | Server CLI. |
| `scripts/serve_cockpit_api.py` | Launcher. |
| `tests/test_cockpit_api.py`, `tests/test_cockpit_behavior.py` | Contract tests. |
