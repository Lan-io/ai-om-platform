# Cockpit workbench

## Purpose

The cockpit workbench is the user-facing side of the cockpit: an offline, read-only web app for looking at inspection results that the daily batches already wrote to disk. It was rebuilt in LAN-155 and replaced the first workbench (Dashboard / DayInspection / DeviceDetail pages).

It never collects from devices, never calls a model, and needs no Node at runtime and no CDN. Backend internals (index, read models, HTTP handler) are covered in [cockpit backend](../systems/cockpit/index.md). Endpoint shapes are in the [HTTP API reference](../api/index.md).

## Key abstractions

| Name | What it is |
| --- | --- |
| Gate | Route `/`. Entry page with no fleet data; one button into the system. |
| Home | Route `/home`. Headline, daily pipeline (02:30 → 04:15) with real start times, readouts, rack of all devices, "how it works" with that day's numbers. |
| Overview | Route `/deck`. Daily brief (plain-language summary built from the day's numbers), health gauge, KPI strips, device tile board by role, 30-day trends, Top CPU / memory, plant totals, recommendations. |
| Fleet | Route `/deck/fleet`. Filterable table or tile board (tiles by default on phones). |
| Risk ledger | Route `/deck/risks`. Risks with impact / advice / raw sample, alarm lines, day-over-day change, parse warnings. Card list on phones. |
| Timeline | Route `/deck/timeline`. 14–90 day series and the device × day status matrix. |
| Operations | Route `/deck/ops`. Basic / standard runs, per-device collection Gantt, command results, archive. |
| Device dossier | Route `/deck/device/:id`. Ten sections from identity to command tables, with 14–90 day trends. |
| `DeckProvider` | `frontend/src/state.tsx`. Selected date (`?date=`), day list, dataset mode, theme, search palette. |
| `Shell` | `frontend/src/components/Shell.tsx`. Desktop rail and top bar; on ≤ 900 px a compact header, date bar, bottom tab bar and a "more" sheet. |

## How it works

### Responsive model

- Content width is capped (`--content-max`, 1760 px) so wide screens do not stretch rows.
- At ≥ 2200 px and ≥ 3000 px viewport width the root is zoomed (1.2 / 1.5) so 2K and 4K at 100 % scaling keep legible type. `--vh` divides `100vh` back through the zoom.
- At ≤ 900 px the phone shell replaces the rail; grids collapse to one column, KPI strips go to two columns, wide tables scroll with a sticky first column, the risk ledger becomes cards. Landscape phones hide tab labels.

### Demo datasets

When `/api/days` reports `dataset.mode: "demo"`, every page shows a "DEMO · 脱敏现场数据 · 截至 <day>" badge and a one-line note that names, IPs, MACs, serials and accounts were replaced and that the deployment does not collect. Withheld exports (`registration.xlsx`) are labelled as withheld, not missing.

### Export

The top bar (and the phone "more" sheet) link to `/export/daily_inspection.html` and `/export/registration.xlsx` for the selected date. These are the archived files, not regenerated ones; links are disabled when the day has none.

### Offline constraints

- No Node on the collector machine. `frontend/dist` is committed and served as-is.
- No CDN or external fonts. Geist and Geist Mono are bundled; charts are hand-drawn SVG.
- No collection and no model call from any page.
- The server binds `127.0.0.1:8766` only. There is no `--host` option. See [security](../security.md).

### Serving model

`scripts/serve_cockpit_api.py` (logic in `src/aion/cockpit/serve.py`) serves `frontend/dist` and the JSON API from one Python stdlib server. If `dist` is missing, the root page reports the frontend as not built instead of failing. Day-to-day start is `scripts/run_cockpit_api.ps1`, run by hand and not as a scheduled task. See [deployment](../deployment.md).

### Frontend and API contract

Types are in `frontend/src/api/types.ts`. Points the UI relies on:

- `counts.attempted`, `inspected`, `failed` and `not_run` are different numbers. Do not derive one from another.
- A day with no data returns `counts` fields as `null`, not `0`. The UI shows "—" or "no data" for null.
- Status labels name the P level directly ("风险 · P1/P2"); nothing re-maps report severity.
- `alarm_outcome == "unevaluated"` is shown as "N/E", never as 0.

### Dev workflow

```text
cd frontend
npm ci
npm run dev      # vite on 127.0.0.1, proxies /api and /export to 127.0.0.1:8766
npm run build    # tsc && vite build -> frontend/dist
```

Commit `frontend/dist` with the source change. The collector machine never builds. A sub-path build for a reverse proxy uses `AION_BASE=/aion/ npm run build` into a separate output; the committed dist stays at `/`.

Tests are Python tests with no Playwright and no browser: `tests/test_cockpit_frontend.py` (static host, headers, committed dist), `tests/test_cockpit_deck.py` (payloads, routes, SPA fallback), `tests/test_cockpit_api.py` and `tests/test_cockpit_quality.py` (read-model contracts).

## Integration points

- Reads only the cockpit API from [cockpit backend](../systems/cockpit/index.md).
- Data comes from the [daily inspection workflow](daily-inspection-workflow.md) batches.
- The server start checks the offline license and honors the data root. See [Offline license](../deployment.md#offline-license-optional).

## Entry points for modification

- New page or route: `frontend/src/App.tsx`, a page in `frontend/src/pages/`, and the module list in `Shell.tsx`.
- New field: add it to `src/aion/cockpit/deck.py` first, then `frontend/src/api/types.ts`, then the component.
- Layout breakpoints: `frontend/src/styles/responsive.css`.
- After any UI change: `npm run build` and commit `frontend/dist`.

## Key source files

| Path | Role |
| --- | --- |
| `frontend/src/App.tsx` | Routes |
| `frontend/src/state.tsx` | Date, days, dataset, theme |
| `frontend/src/components/Shell.tsx` | Desktop and phone navigation |
| `frontend/src/pages/` | Gate, Landing (home), Overview, Fleet, Risks, Timeline, Operations, Device |
| `frontend/src/api/client.ts` | Fetch cache, `useResource`, URL builders (deploy base aware) |
| `frontend/src/styles/` | Tokens, components, pages, gate, responsive |
| `frontend/vite.config.ts` | Build, `AION_BASE`, dev proxy |
