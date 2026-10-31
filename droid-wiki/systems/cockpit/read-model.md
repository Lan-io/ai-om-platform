# Read model

## Purpose

The read model reads the [SQLite index](sqlite-index.md), `analysis.json` and the inventory, and builds the typed objects the API returns. This page covers its rules: status mapping, index-vs-file trust, lazy loading and history. Endpoints are on [Cockpit HTTP API](../../api/index.md).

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

Defaults are `load_details=False` for `assemble_day` and `assemble_history`. The device dossier (`deck.assemble_device_dossier`) passes `load_details=True`. History calls share one read-only connection across the whole span and pass the inventory in once.

### History

`clamp_history_days` returns 14 for missing input, and clamps to the range 1 to 90. `assemble_history` returns `end`, `days`, and one row per device with a `cells` list (`date`, `status`, `parse_warning`). Inventory devices come first, in order, then unknown extras sorted by id. A device absent from a day gets `not_run`, or the day status if the whole day has no data.

`deck.assemble_device_trend` returns `None` only when the device is neither in inventory nor found on any day in the span. The API turns that into a 404 `unknown_device`.

### HTTP surface

Routes, parameter rules, error codes, static hosting, exports, response headers and server flags are documented once, on [Cockpit HTTP API](../../api/index.md). `dispatch` in `src/aion/cockpit/api.py` is a pure function (method + path in, `ApiResponse` out), so the whole surface is tested without a socket.

## Integration points

- Index producers and `is_valid_analysis`: [SQLite index](sqlite-index.md).
- Consumer: [Cockpit workbench](../../features/cockpit-workbench.md), which fetches these routes from the same origin.
- Input shapes: [Data contract](../../primitives/data-contract.md).
- Log and run conventions: [How to monitor](../../how-to-monitor.md).

## Entry points for modification

- Change status precedence: `display_status` and `_STATUS_RANK`. Both are covered by `tests/test_cockpit_api.py`.
- Change history limits: `_HISTORY_DEFAULT_DAYS` and `_HISTORY_MAX_DAYS` in `src/aion/cockpit/read_model.py`.
- Add a field to JSON output: `to_dict` or `to_cell` in `src/aion/cockpit/models.py`, plus the `_PASS_*` tuples if it passes through from `inspected[]`.
- Add a route: new branch in `dispatch`, before the catch-all `/api/` 404.
- Add an export type: extend `_EXPORT_TYPES` and the matching `aion.paths` helper.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/cockpit/read_model.py` | `assemble_day`, `assemble_history`, `display_status`, `load_inventory_meta`. |
| `src/aion/cockpit/deck.py` | Fleet, timeline, device dossier and trend payloads built on `assemble_day`. |
| `src/aion/cockpit/models.py` | `DeviceDay`, `DaySummary`, `RiskEvent`, status ranking. |
| `src/aion/cockpit/queries.py` | `open_index_readonly`, `load_day`, `load_devices`, `get_schema_version`. |
| `src/aion/cockpit/api.py` | `dispatch`, exports, static hosting, `serve`. |
| `src/aion/cockpit/serve.py` | Server CLI. |
| `scripts/serve_cockpit_api.py` | Launcher. |
| `tests/test_cockpit_api.py`, `tests/test_cockpit_deck.py`, `tests/test_cockpit_quality.py` | Contract tests. |
