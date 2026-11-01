# SQLite index

## Purpose

`data/cockpit.sqlite` is a derived cache of per-day and per-device results. It exists so the API can answer overview and history requests without opening every `analysis.json`. It is gitignored and safe to delete. The module header in `src/aion/cockpit/index.py` states the rule: filesystem JSON is the truth, and the index never calls a model, SSH or the risk engine.

The index is not a database of record. It also does not hold registration contents. For registration it only records whether `registration.xlsx` exists (`has_registration_xlsx`). The batch that writes the file is described in [Registration](../registration.md). The overall flow is on the [Cockpit](index.md) page.

## Key abstractions

| Name | Meaning |
| --- | --- |
| `SCHEMA_VERSION = "2"` | Version string stored in `schema_meta`. |
| `day_index` | One row per day: presence flags, basic and standard collection counts, export-file flags, analysis rollups, `rebuilt_at`. |
| `device_index` | One row per (day, device_id): statuses, worst severity, and JSON text columns `inspected`, `risks`, `parse_warnings`, plus `parse_warning_count`. |
| `schema_meta` | Key/value table holding `version`. |
| `RebuildResult` | Frozen dataclass: `index_path` and the tuple of days written. |
| `_INSPECTED_PROJECTION_KEYS` | Whitelist of `inspected[]` keys copied into `device_index.inspected` (hostname, vendor, backup fields, CPU and memory, NTP and clock fields). |
| `is_valid_analysis` | Gate applied before any `analysis.json` content is projected. |

## How it works

### Rebuild entry points

`scripts/rebuild_cockpit_index.py` calls `aion.cockpit.main` (`src/aion/cockpit/cli.py`). Options:

| Flag | Behavior |
| --- | --- |
| none | Rebuild today only. |
| `--date YYYY-MM-DD` | Rebuild that day only. Mutually exclusive with `--all-days`. |
| `--all-days` | Scan `data/YYYY-MM-DD` and `reports/YYYY-MM-DD`, rebuild the union, then delete rows for days no longer on disk. |
| `--root PATH` | Data-tree root. Defaults to the resolved data root. |

Exit codes: 0 when the index was written (missing days are recorded as empty rows), 2 for bad arguments, a bad root, or an `OSError` / `sqlite3.Error` / `ValueError`. Output is `[ok] index=...` and `[ok] days=N ...`.

In `--all-days` mode, if no day folder exists, both tables are emptied.

### Projecting one day

`rebuild_day` replaces the rows for one day and commits once at the end. It does not raise for missing folders.

1. Read `summary_basic.json` and `summary_standard.json` through `summary_profile_file`. Take eligible, attempted, succeeded and failed counts. If `attempted_count` is absent, count device rows with status `ok` or `fail`.
2. Check whether `analysis.json`, `daily_inspection.html` and `registration.xlsx` exist.
3. Load `analysis.json` and validate it. An invalid file is treated as absent for projection, but `has_analysis_json` still records that the file exists.
4. From a valid file, compute `inspected_count`, `healthy_devices` / `healthy_rate` (via `aion.health`, derived for pre-LAN-159 files), `analysis_risk_level`, and device-level risk rollups. `high_risk_count` counts devices whose worst severity is P0, P1 or P2. `info_risk_count` counts P3 devices. `risk_total` is the union.
5. Build per-device projections: the whitelisted `inspected` keys (null values dropped), all risk rows, all parse-warning rows. `clock_unreliable` and `device_recorded_time` found on risk rows are copied into the inspected projection when the inspected row lacks them.
6. The device set is the union of devices seen in either summary, risks, inspected and warnings. Each gets one `device_index` row. `risk_level` is the worst severity across the inspected row and its risk rows.

Because the union includes every source, a device that failed collection still gets a row with its `fail` status.

### Validation contract

`is_valid_analysis` fails closed:

- The payload must be a non-empty dict.
- `inspected` must be a list of dicts, each with a non-empty string `device_id`.
- `risks` must be a list of dicts with a non-empty `device_id` and a `severity` in P0 to P3.
- `parse_warnings`, when present, must be a list of dicts with a string `device_id`. An empty `device_id` (profile-level warning) requires `profile` to be `basic` or `standard`.

The read model imports the same function, so index and fallback agree on what counts as valid. See [Data contract](../../primitives/data-contract.md) for the file shape.

### Schema and v1 to v2 migration

`_ensure_schema` creates `schema_meta` first, then runs `_SCHEMA_SQL` (all `CREATE TABLE IF NOT EXISTS`).

- No version row: insert the current version (3).
- Version differs: read `PRAGMA table_info`, then `ALTER TABLE ... ADD COLUMN` for each missing column. `day_index` gains `inspected_count`, `high_risk_count`, `info_risk_count`, `risk_total`, `healthy_devices`, `healthy_rate`, `analysis_risk_level`, and a v2 `analysis_health_score` column is dropped (schema v3, LAN-159). `device_index` gains `inspected`, `risks`, `parse_warnings`, `parse_warning_count`. Then the version row is updated.

The migration keeps existing rows. Old v1 day rows have null analysis columns, so the read model falls back to `analysis.json` for them until the day is rebuilt. `load_devices` in `src/aion/cockpit/queries.py` selects the short column list when the version is below 2.

### Connection and corruption handling

`connect_index` opens the file, sets `journal_mode=WAL` and `busy_timeout=5000`, runs `PRAGMA integrity_check`, and ensures the schema.

On a `sqlite3.Error`:

1. `_is_transient_lock_error` checks the message ("database is locked", "database is busy"), the error name (`SQLITE_BUSY`, `SQLITE_LOCKED`, and variants) and the codes 5, 6, 261, 517. A match re-raises. The file is left alone.
2. `_is_confirmed_corruption` checks messages such as "file is not a database", "malformed", "unsupported file format", the injected "failed integrity_check" error, the `SQLITE_CORRUPT*` and `SQLITE_NOTADB` names, and codes 11 and 26. A match calls `_remove_db_files` (the db plus `-wal`, `-shm`, `-journal`), opens a fresh file and creates the schema. Because rebuilds are cheap, the cost is one empty index until the next run.
3. Any other error re-raises without deleting anything.

Readers never repair. `open_index_readonly` in `src/aion/cockpit/queries.py` uses a `mode=ro` URI, returns `None` for a missing or unreadable file, and verifies it can select from `day_index`. A `None` connection sends the read model to the filesystem.

## Integration points

- Called nightly from `scripts/run_registration_daily.ps1` (skipped if registration exited 2) and at server start from `scripts/run_cockpit_api.ps1`.
- Read by `src/aion/cockpit/read_model.py` through `load_day`, `load_devices`, `get_schema_version`. See [Read model](read-model.md).
- Tested by `tests/test_cockpit_index.py`.

## Entry points for modification

- Add a projected inspected field: extend `_INSPECTED_PROJECTION_KEYS`, then rebuild with `--all-days`. Old rows will not have the field until then.
- Add a column: update `_SCHEMA_SQL`, the `ALTER TABLE` lists, the `INSERT` in `rebuild_day`, and `load_devices` for v2.
- Tighten validation: edit `is_valid_analysis` and cover both the index test and a read-model fallback test.
- Change what counts as corruption: edit `_is_confirmed_corruption`. Keep the lock check first so a busy file is never deleted.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/cockpit/index.py` | Schema, migration, `connect_index`, `rebuild_day`, `rebuild_index`, `discover_days`. |
| `src/aion/cockpit/cli.py` | Argument parsing and exit codes. |
| `src/aion/cockpit/queries.py` | Read-only open and SELECT helpers. |
| `scripts/rebuild_cockpit_index.py` | Launcher. |
| `tests/test_cockpit_index.py` | Index contract tests. |
