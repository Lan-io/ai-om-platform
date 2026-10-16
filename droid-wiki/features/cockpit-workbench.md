# Cockpit workbench

Active contributors: LanPZ, Lan-io

## Purpose

The cockpit workbench is the user-facing side of the cockpit: an offline, read-only, desktop-first web app for looking at inspection results that the daily batches already wrote to disk. It shows today's situation, a 14-day health history, one day at a time with filtering and export, and a drill-down per device.

It never collects from devices, never calls a model, and needs no Node at runtime and no CDN. Backend internals (index, read models, HTTP handler) are covered in [cockpit backend](../systems/cockpit/index.md). Endpoint shapes are in the [HTTP API reference](../api/index.md).

## Key abstractions

| Name | What it is |
| --- | --- |
| Dashboard page | Route `/`. Today overview, 14-day history matrix, density strip, attention list, backup summary. |
| DayInspection page | Route `/day`. One date, client-side device filter, export bar, device table. |
| DeviceDetail page | Routes `/device` and `/device/:deviceId`. Identity, day status, signals, risk list, resource charts, 14-day trend. |
| `CockpitProvider` | Shared context in `frontend/src/nav/cockpit.tsx`. Loads `/api/overview` and `/api/history?days=14` for the selected date. |
| `Shell` | Layout and navigation wrapper in `frontend/src/components/Shell.tsx`. |
| Day filter | `all`, `p0`, `p1`, `p2`, `p3`, `collect_failed`, applied in the browser to `devices[]`. |
| Export kinds | `daily_inspection.html` and `registration.xlsx`, fetched from `/export/...`. |

## How it works

### Pages

Routing is in `frontend/src/App.tsx` (React Router). Any unknown path redirects to the dashboard and keeps the `date` query parameter.

- **Dashboard** (`frontend/src/pages/Dashboard.tsx`): fetches `/api/day` for the chosen date. Together with the shared overview and history it renders `TodayOverview`, `HistoryMatrix` (devices by 14 days), `DensityStrip`, `HealthDistribution`, `AttentionList` and `BackupSummary`.
- **DayInspection** (`frontend/src/pages/DayInspection.tsx`): fetches `/api/day` and `/api/overview`. `DayFilterBar` filters devices without a new API call. The `collect_failed` bucket is separate and is never treated as P0. `not_run` and `no_data` devices appear only under `all`. `DayExportBar` offers the archived report and register for that day.
- **DeviceDetail** (`frontend/src/pages/DeviceDetail.tsx`): fetches `/api/device/{id}` and `/api/device/{id}/history?days=14`. It shows identity, risks, parse warnings, CPU and memory, backup status and a trend chart (`frontend/src/components/DeviceTrendChart.tsx`, ECharts).

### Export

`frontend/src/day/export.ts` downloads `/export/daily_inspection.html` and `/export/registration.xlsx` as blobs. These are the archived files for the date, not regenerated ones. A 404 or an `export_missing` error code shows the copy "该日无此归档".

### Offline constraints

- No Node on the collector machine. `frontend/dist` is committed and served as-is.
- No CDN or external fonts. Charts use bundled ECharts.
- No collection and no model call from any page.
- The server binds `127.0.0.1:8766` only. There is no `--host` option. See [security](../security.md).

### Serving model

`scripts/serve_cockpit_api.py` (logic in `src/aion/cockpit/serve.py`) serves `frontend/dist` and the JSON API from one Python stdlib server. If `dist` is missing, the root page reports the frontend as not built instead of failing. Day-to-day start is `scripts/run_cockpit_api.ps1`, run by hand and not as a scheduled task. The first start on a new machine needs `python scripts/rebuild_cockpit_index.py --all-days`, otherwise the matrix has only today. See [deployment](../deployment.md).

### Frontend and API contract

Types are in `frontend/src/api/types.ts`. Points the UI relies on:

- `counts.attempted`, `inspected`, `failed` and `not_run` are different numbers. `attempted` is not `inspected`. Do not derive one from another.
- A day with no data returns `counts` fields as `null`, not `0`. The UI must show "no data" for null.
- `clock_unreliable` and `device_recorded_time` mark devices whose clock cannot be trusted. `frontend/src/device/clock.ts` keeps such a clock off the trend axis.
- `risk_level` uses P0 to P3. Health and risk semantics come from the reporting rules, not the frontend.
- Errors are JSON with an `error` string. `getJson` in `frontend/src/api/client.ts` wraps it in `ApiError` with `status` and `code`.

### Dev workflow

```text
cd frontend
npm ci
npm run dev      # vite on 127.0.0.1, proxies /api and /export to 127.0.0.1:8766
npm run build    # tsc --noEmit && vite build -> frontend/dist
```

Commit `frontend/dist` with the source change. The collector machine never builds. Vite config is `frontend/vite.config.ts` (`base: "/"`, no sourcemaps, `emptyOutDir`).

Frontend tests are source-assertion tests in Python, with no Playwright and no browser:

- `tests/test_cockpit_frontend.py`: missing-dist behavior, static host, HTTP headers, committed dist check.
- `tests/test_cockpit_behavior.py`: missing-day null counts, attempted vs inspected, date and matrix handling, filters and export, clock axis, and the "no Playwright" guard.

## Integration points

- Reads only the cockpit API from [cockpit backend](../systems/cockpit/index.md); the API reads a derived SQLite index plus `reports/` archives.
- Data comes from the [daily inspection workflow](daily-inspection-workflow.md) batches.
- The server start checks the offline license and honors the data root. See [licensing and data root](licensing-and-data-root.md).

## Entry points for modification

- New page or route: `frontend/src/App.tsx`, then a page in `frontend/src/pages/`.
- New field: add it to the backend read model first, then `frontend/src/api/types.ts`, then the component.
- New filter: `frontend/src/day/filter.ts` and `frontend/src/components/DayFilterBar.tsx`.
- After any UI change: `npm run build`, commit `frontend/dist`, and update the source-assertion tests.

## Key source files

| Path | Role |
| --- | --- |
| `frontend/src/App.tsx` | Routes |
| `frontend/src/pages/Dashboard.tsx` | Dashboard page |
| `frontend/src/pages/DayInspection.tsx` | Day page |
| `frontend/src/pages/DeviceDetail.tsx` | Device page |
| `frontend/src/nav/cockpit.tsx` | Shared overview and history loader |
| `frontend/src/api/client.ts` | Fetch wrapper and `ApiError` |
| `frontend/src/api/types.ts` | API payload types |
| `frontend/src/day/export.ts` | Archive download |
| `frontend/vite.config.ts` | Build and dev proxy |
| `tests/test_cockpit_frontend.py` | Static host and dist tests |
| `tests/test_cockpit_behavior.py` | Behavior assertions on API and source |
