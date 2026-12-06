# Changelog

All notable changes to `AI-OM-Platform` are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

---

## [Unreleased]

### check: LAN-173 on the aiom 2026-12-06 nightly batch (2026-12-06)

- **Scope**: owner choice A. No device contacted; read-only scripts on aiom compared 2026-12-05 (old `_clean_output`) with 2026-12-06 (new). Prints were aggregates only.
- **Batch**: four `AI-OM-*` tasks result 0; basic and standard 22/22 each; 417 raw files both days; `parse_warnings` 0 both days.
- **raw/**: files with 8+ space runs 0 → 205; lines with trailing whitespace 6225 → 0. Line counts equal for 409 of 417 files (8 changed with device output).
- **Parse**: 12-06 raw re-parsed as saved and with the old collapse: 44/44 device × profile results equal (19 identical, 25 equal after space normalisation). Wide runs only reach raw-line fields (`interfaces_sample[].line`, CPU / memory raw lines, log samples).
- **Report**: 12-06 analysis regenerated in a temp root with stored strings vs collapsed strings: 0 differences. Backups: all 22 equal under `normalize_backup_text`, matching the report's 无配置变更.
- `recent_log_events` drops on several devices follow the 24 h window, not LAN-173 (same counts either way).

### LAN-174: cockpit react-router 7.18.7 (2026-12-05)

- **Changed** (`frontend/`): `react-router-dom` 6.30.6 is replaced by `react-router` 7.18.7 (`^7.18.7`). Fifteen modules import from `react-router`. React 18.3.1 and Vite 6.4.5 stay at the locked versions. No framework mode, data router, or SSR.
- **Fixed**: `npm audit` is 0 (was 4 high + 1 moderate). `npm ls react-router-dom` is empty.
- **Rebuilt** `frontend/dist`.
- **Boundary**: declarative `BrowserRouter` only. Routes, query handling, and styles are unchanged. The v7 `startTransition` and relative-splat defaults were checked in the browser.
- **Verified**: `npm ci`; `tsc` + `vite build`; `node --test` 15 passed; synthetic-root browser smoke (PR body); `pytest` 830 passed / 35 skipped; `pyright` 0; markdown lint ok. aiom and the cloud demo are not updated here.
- **Deployed** 2026-12-05: aiom `e37b969` → `8d3e208` (also ships LAN-173; owner choice A) + `setup_aion_web.ps1`; cloud `:443` release/batch `20261205-204151` via `publish_demo.py --with-app`. `gate.json` sha256 unchanged on both.

### docs: LAN-111 closed, LAN-110 re-scoped, LAN-174 opened (2026-12-05)

- **LAN-111** closed without code: aiom registers the four tasks with Password logon (`register_aiom_tasks.ps1`), so no console window is left. aiom logs 2026-11-24 → 12-05: 48 stages, one `start` each, all `exit=0`, `NumberOfMissedRuns=0`. The Interactive snippets in `docs/ops-windows-*-schedule.md` (gw / manual installs) are unchanged.
- **LAN-110** re-scoped: the LAN-130 coordinator stays unregistered; the plan is a read-only cockpit status for tonight's four stages plus a manual recovery runbook. Evidence: basic ≈ 4 min, standard ≈ 3.5 min on aiom.
- **LAN-174** opened: `react-router` v7 for the `npm audit` advisories; its aiom push also ships LAN-173.
- **Boundary**: `PROGRESS.md` and `CHANGELOG.md` only; aiom was read (logs, task info), nothing changed there.

### LAN-173: keep rendered column spacing in raw/ and backups (2026-12-05)

- **Fixed** (`src/aion/ssh/client.py`): `_clean_output` no longer collapses runs of 8+ spaces or tabs. `raw/` and `backups/` keep the rendered screen after the echoed command, paging marker, trailing prompt, and leading/trailing blank lines are removed. Each line is `rstrip`ed, so a pager pad does not stay as a wide blank line and column alignment stays.
- **Parsers**: no regex change. Literal spaces are prose (`uptime is`, `There is no … information`, `Unrecognized command`), not column gaps. Widening isolated column gaps (a non-letter on at least one side → 10 spaces) and re-parsing the Huawei, H3C, and DPtech fixtures left the normalized parse unchanged. H3C basic has no fixture directory.
- **Boundary**: command tables, paging, and collect flow unchanged. No `--all` and no historical re-collect. One read-only `--device-id` basic+standard check per vendor is waiting on an owner device list.
- **Docs**: `docs/conventions.md` states that `raw/` and `backups/` are rendered text with trailing whitespace stripped and inline spaces kept.
- **Verified**: `pytest` 830 passed / 35 skipped; `pyright` 0; markdown lint ok. Live devices not contacted.

### ops: LAN-172 rollout to aiom and the cloud demo (2026-12-05)

- **aiom**: `git push aiom main` (`1e486ee` → `c1ca6c8`), `rebuild_cockpit_index.py --all-days` (114 days; journal WAL → DELETE, no `-wal`/`-shm` left), `setup_aion_web.ps1` exit 0. Gate page 200 with prod copy, 0 `<script>`; unauthenticated `/api/*` 401; `gate.json` sha256 unchanged; served `index.html` = repo blob. Index read by `aionweb` (Users RX): all 16 devices without a December change show their earlier `last_change`; no empty `standard_status` (item 1 confirmed fixed).
- **Cloud**: `publish_demo.py --with-app` → batch `20261205-160355`, nginx site updated (4 `error_page` 5xx fallbacks), self-check passed, `gate.json` unchanged, older release and batch removed. 15 of 16 unchanged devices show an earlier `last_change` (the 16th had no change in the 30-day window).
- **Host checks**: cloud certbot deploy hook is already installed as `reload-nginx.sh` 0755; time zones are UTC+8 without DST on both (cloud `Asia/Shanghai`, aiom China Standard Time) — equivalent to Asia/Taipei, left unchanged.
- **Ops**: ZeroTier to aiom and gw was down at 15:58 and back at 16:00; no jump host needed.

### LAN-172 final: auto refresh, OSPF and reporting decisions (2026-12-05)

- **Added** (`frontend/src/api/client.ts`, `state.tsx`): data refresh every 5 minutes while the page is visible, and at once when a page returns to view after 5 minutes; the cache is cleared and mounted resources refetch in place — no loader, last good data kept on failure, a 401 still goes to the gate. /wall without `?date=` follows the new latest day the next morning (19). `frontend/dist` rebuilt.
- **Changed** (`alarm_text.py`, owner-delegated decision): `ospfIfStateChange` into a working state (`IfState` 4–7 / PointToPoint / DR / BDR / DROther) is a recovery and not a risk; Down / Waiting / Loopback / unknown stay P2·3 (48).
- **Docs** (`docs/reporting.md`): P2 row for OSPF interface changes; generic level rows (Emergency/Alert/Critical/Fatal/Error → P1·6, Major → P2·3); P3 row now says non-access half-duplex and Huawei Minor, matching the code (access half-duplex and empty PSU slots are planned) (49).
- **Verified**: `pytest` 824 passed / 35 skipped; `pyright` 0; markdown lint ok; `tsc` ok; browser on a synthetic root: /wall switched 12-04 → 12-05 after a simulated 6-minute tick with no loader, no refresh before 5 minutes, data kept when the server was stopped.

### LAN-172: post-rebuild deep review — bug fixes (2026-12-05)

- **Fixed (cockpit/deploy)**: `rebuild_index` leaves the index in DELETE journal mode so `?mode=ro` opens it from a read-only dir (cloud `ProtectSystem=strict`, aiom `aionweb`) (1); gate answers a non-ASCII cookie / >4-field form instead of dropping the request (6); cloud nginx gets the aiom 5xx fallback pages (17); `certbot-reload-nginx.sh` is 100755 (5).
- **Fixed (publish)**: any error or Ctrl-C after the switch rolls back; bad base64 in the self-check no longer escapes (4); the `/tmp` upload dir is cleaned only after preflight reports it created it (10); aiom temp cleanup exits non-zero when a path is left (11).
- **Fixed (frontend)**: /wall evidence uses fault-token states only and supplying/present (2); zero inspected says collection failed, not "全部健康" (3); /wall ratio is succeeded/eligible (9); month/year arrows walk back from outside the data range (7); picker focus uses a state tick, Esc closes the backups month picker, any open picker blocks `[` `]` / digits (8); backups header sticks and a month switch no longer draws last month's grid (12, 13); dataset mode survives a failed `/api/days` (14); trend says 无数据 when a brief lacks the fields (15); missing exports have no href / tabindex -1 (16). `frontend/dist` rebuilt.
- **Fixed (SSH)**: TOFU append starts a fresh line; unparseable known_hosts → non-retryable SSHError naming the line (21); prompt regex anchors to the tail end (22); after an idle timeout the next command first waits for the prompt (31); a closed channel is reported at once (33); relative `ssh.known_hosts` resolves against the program root (36).
- **Fixed (analysis/report)**: port Down counted per second, not per log line (24); per-port `port_consecutive_days` (25); EMERGENCY/ALERT score as CRITICAL, Huawei Minor as Warning (27, 28); malformed yesterday fields read as empty (47); duplicate id-less meta warning dropped (46); H3C legacy memory row uses Used/Total (50).
- **Fixed (CLI/config)**: cleanup continues past an undeletable path and exits 1, rejects a future `--date-ref` (23, 37); split `--root` falls back to the program inventory (29, 38, 41); empty `ssh:` / `paths:` keep defaults, timeouts must be > 0 (32); inventory ids must be unpadded strings, unique case-insensitively, `enabled` boolean (35); xlsx strips control chars and writes `=` text as text (39, 40); thresholds reject nan/inf (45); recovery probe rejects nan timeout / overlong host (42); `register_aiom_tasks.ps1` keeps registering after a failure, updates other aiomsvc tasks, exits 1 on stale passwords (18); cleanup doc no longer claims aiom registers the cleanup task (20).
- **Not changed**: 19 (API caching), 34 (raw whitespace collapse — needs live-device check), 43 (by design), 48/49 (owner decision), host-only items (cloud certbot hook mode on the host, aiom index check, time zones).
- **Verified**: `pytest` 823 passed / 35 Windows-only skipped (new `tests/test_lan172_regression.py` + additions in cleanup / gate / publish / SSH / pager / LAN-123 tests; the SSH and split-root tests fail on the old code); `pyright` 0; markdown lint ok; `tsc` + `node --test` (15) ok; browser check on a synthetic root (sticky header, picker focus/Esc/shortcuts, disabled exports).

### docs + test: AGENTS.md rule fixes from the 2026-12-05 rule audit (2026-12-05)

- **Changed** (`AGENTS.md`, `PROJECT.md`): deployment text now matches production — aiom (Windows Server 2022 VM) is the only collector and serves the cockpit through nginx 443 + access gate (Python services bind `127.0.0.1` only); gw is the disabled rollback; the cloud demo host serves sanitized data only. Source-of-truth table points to `docs/ops-migrate-gw-to-vm.md`.
- **Changed** (`AGENTS.md`): ntc-templates reason corrected — it has some Huawei VRP / H3C Comware templates, but none for DPtech and none for the standard power / fan / alarm / log-buffer commands. Decision unchanged.
- **Added** (`tests/test_readonly_commands.py`): code-side read-only guard. Every command from the plugin tables (each vendor × basic/standard/deep × inventory device types), series commands, `scripts/probe_*.py` `PROBES` tables and the SSH session paging commands must be one line starting with the vendor read verb (Huawei / H3C `display`, DPtech `show`), with no pipe, redirect or separator; paging is pinned to `screen-length 0 temporary` / `screen-length disable`. Self-tests prove the checker rejects `save`, `system-view`, chained and redirected commands. The read-only Hard Rule now names this test.
- **Moved**: the two cloud demo security red lines from `PROGRESS.md` §3 into `AGENTS.md` Hard Rules (same content); §3 keeps a pointer.
- **Boundary**: docs and one new test only; no command table, collector, SSH or deploy change; no Linear ticket (audit follow-up).
- **Verified**: new test 9 passed (16 subtests); mutating a table entry to `save` makes it fail; `pyright` 0 errors on the new test; full `pytest` / `pyright` / markdown lint left to CI (paramiko not installed in the authoring sandbox).

### docs: LAN-171 + LAN-170 #153 rollout to aiom and the cloud demo (2026-12-04)

- **Merged**: #153 (`ec54b4b`), then `main` merged into #155 (PROGRESS conflict only; full `pytest` / `pyright` / lint on the merge, CI green on `f037fda`), #155 (`1e486ee`). LAN-171 Done; LAN-168 back to In Progress.
- **aiom**: new `nginx-aion-aiom.conf` passed `nginx -t` on aiom before rollout; `git push aiom main` (`9f8fa18` → `1e486ee`), `setup_aion_web.ps1` exit 0. Gate page 200, 16,064 bytes, 0 `<script>`, 0 URLs, prod copy + 「夜巡」 + `© 夜巡`, phase `ph-night` at 22:2x, no runtime info; one CSP header; unauthenticated `/api/*` 401; `gate.json` sha256 unchanged; `index.html` = repo blob; `backups/` ACL kept, `raw/` closed. `/api/backups` without `?month=` now P50 65 ms (was ~330 ms in-process).
- **Cloud**: `publish_demo.py --with-app` → batch `20261204-222445`, self-check passed, `gate.json` unchanged; demo gate page 16,074 bytes with the demo copy, 0 `<script>`.
- **Ops**: ZeroTier to aiom was down; reached aiom via gw on the office LAN with strict host-key checking (`HostKeyAlias`) and `--aiom-host`; a test login probe from 127.0.0.1 was cleared with `demo_gate.py unlock`.
- **Closed**: owner logged in on aiom and the cloud demo (2026-12-04); LAN-168 Done.
- **Docs**: `PROGRESS.md` (LAN-171 and LAN-168 → §2, pitfall line), `docs/ops-cloud-demo.md` rollout line.

### LAN-171 Stage 2: 夜巡 login page rebuild — direction A 巡轨 (2026-12-04)

- **Changed** (`src/aion/demo/gate.py`): gate page rewritten as one self-contained document (inline CSS/SVG, base64 `data:` images, zero script): hero mark with orbit track, trail and halo; 2.6s entrance (plain visits only, not error re-renders); slow idle loops; keyframes animate only `transform`/`opacity`; `prefers-reduced-motion` lands on the static end state; no card, raised input strip, grain texture, horizon light; footer `© 夜巡`.
- **Added**: `time_phase()` + `render_page(now=...)` — clock-only `ph-night` / `ph-patrol` (02:30–04:00) / `ph-dawn` (04:00–08:00) / `ph-day` (08:00–18:00) on `<html>`, fixed UTC+8 (`GATE_TZ`, no tzdata); the HTTP handler passes the gate's injectable clock.
- **Changed** (`deploy/aiom/nginx-aion-aiom.conf`): `@gate_down` 503 page is a static night-phase version of the same visual (hero mark, inline styles only, no form, < 4KB so it stays one nginx config token).
- **Docs**: `yexun-brand.md` gate hero mark + halo exception; `assets/yexun-mark-hero.svg`; `DESIGN.md` ambient tokens ratified; design note records the decisions.
- **Boundary**: form contract (`POST /_gate/login`, `code`), mode copy, the four notices, cookie / PBKDF2 / lock / rate limits unchanged; standard mark, favicon and `frontend/` unchanged (direction A keeps the geometry); nginx 429 untouched.
- **Verified**: `tests/test_demo_gate.py` 34 (8 new: phase boundaries, injected clock over HTTP, self-contained < 80KB in every state × phase × mode, copy, transform/opacity-only keyframes, no runtime info, 503 mark sync + < 4KB); `pytest tests` 776 passed / 35 Windows-only skipped; `pyright` 0 errors; page 15.7–16.2KB; browser under the production CSP at 1440 / 1920 / 375: no console errors, no overflow at 375.

### LAN-171 Stage 1: gate/login page & mark redesign — design proposal (2026-12-04)

- **Added** (`docs/designs/yexun-login.md`): design note — constraint mapping (CSP, exact `/_gate/` path, form contract, verbatim mode/notice copy, no runtime info), three mark directions (A 巡轨 keeps the geometry and adds rounded tips, an orbit track and a hero-only halo — recommended; B 落月 adds a horizon; C 轨环 a full orbit ring) with 64-grid / ≤32px / lockups, transform/opacity-only motion (2.6s entrance, slow idle loops, reduced-motion = static end state), four clock-only time phases (night / patrol 02:30–04:00 / dawn 04:00 / day), page layering without a card, states, texture options, size budget (~17KB measured), stage-2 checklist and cockpit extension ideas.
- **Added** (`docs/designs/mockups/yexun-login.html`): zero-script, no-external-resource mockup — live recommended page at real size with `:target` phase switching, mark boards, looping motion previews, phase comparison, 10 artboards (1440 / 1920 / 375 × prod / demo, wrong, locked), texture swatches.
- **Changed** (`DESIGN.md`): proposed ambient tokens `ambient-night` / `ambient-dawn` / `ambient-day` / `skyline-day` (gate page only).
- **Decided**: owner picked direction A 巡轨 (2026-12-04).
- **Open for owner**: halo exception to the brand "no glow" rule; ticket says locked shows remaining minutes but code locks until `unlock` (kept as code); 429 is nginx's own page; cloud host time zone.
- **Boundary**: design only — `src/aion/demo/gate.py`, `frontend/`, nginx templates, tests untouched.
- **Verified**: `lint_markdown.py`; mockup in the built-in browser at 1440×900 and 375×812: 0 `<script>`, 0 resource loads, no non-fragment `href`/`src`, no layout overflow at 375.

### docs: LAN-170 rollout to aiom and the cloud demo (2026-12-04)

- **aiom**: `git push aiom main` (`ac1fb28` → `9f8fa18`), `setup_aion_web.ps1` rerun (exit 0). `backups/` now lists `aionweb:(OI)(CI)(RX)`; `raw/` has no `aionweb`; `gate.json` sha256 unchanged; gate `--mode prod`; unauthenticated `/api/*` and `/export/backup/...` 401; served `index.html` = repo blob. No `requirements.txt` / index change, so no pip install or index rebuild.
- **aiom acceptance (real data)**: `/api/backups` over HTTP P50 57 ms / P95 67 ms (2026-12), P50 81 ms / P95 89 ms (2026-11). All 71 analysis-judged `changed` cells in 2026-11/12 equal the `inspected[].backup_status == "changed"` rows of `analysis.json` (0 mismatches). Download of `dev-09` 2026-12-03: sha256 equals the `.cfg` on disk (hashed only). Traversal and unknown ids 404. Without `?month=` the default lookup took ~330 ms in-process; fixed in #153.
- **Cloud**: `publish_demo.py --with-app` → batch `20261204-210552`, self-check passed, `gate.json` unchanged; demo `/api/backups` has 0 downloadable cells, `/export/backup/...` 404 `backup_download_disabled`, batch holds no `.cfg`.
- **Docs**: `PROGRESS.md` (LAN-170 → §2, LAN-171 next, #153 pending), `docs/ops-cloud-demo.md` rollout line.

### fix (cockpit): LAN-170 `/api/backups` default month without a full day scan (2026-12-04)

- **Fixed** (`src/aion/cockpit/backups.py`): with no `?month=`, the default month came from `list_available_days()`, which stats every day folder (aiom: ~330 ms in-process). It now walks `reports/` newest-first for `analysis.json`, then `data/`, the same rule as `/api/days` `latest`. The pre-month `last_change` query pre-filters on `"backup_status": "changed"` instead of `%changed%` (which also matched every `unchanged` row).
- **Boundary**: same payload; the page always sends `?month=` and was already 57–81 ms P50 over HTTP on aiom.
- **Verified**: new test pins the default month to `/api/days` `latest`; `pytest tests` and `pyright` clean.

### LAN-170 Slice 2: 05 配置备份 page (2026-12-04)

- **Added** (`frontend/src/pages/Backups.tsx`, `components/BackupCalendar.tsx`, `lib/backups.ts`, `styles/backups.css`): `/deck/backups` — own `?month=` (`DatePicker mode="month"`, default = month of the top-bar date) and `?changed=1` filter; KPI row; `role="grid"` device × day calendar with sticky device column (number, hostname → device page, vendor / model, `本月变更 N 次 · 最近 MM-DD`), weekend-dim and today-dot headers, column hover highlight.
- **Encoding**: analysis change = orange square + dark ◆; bytes-only change = orange outline; unchanged = translucent moonlight squares joined by 2px version-band links whose tone alternates after each change; first = outline; missing = dashed red + slash; none = faint dot. Hovering / focusing a change outlines its rollback candidate (`previous_date`) and the tip says `回退候选：MM-DD`. One-shot column fade-in (≤400ms) and change glow (600ms); all motion off under `prefers-reduced-motion`; `forced-colors` styles.
- **Interaction**: downloadable squares are native `<a href download>` to `/export/backup/<day>/<id>.cfg`; demo squares are buttons that only show 「演示环境不提供配置下载」; roving tabindex with arrows / Home / End, Enter downloads; `aria-label` like 「dev-05 12月3日 有变更 下载」.
- **Changed**: `Shell.tsx` `MODULES` inserts `05 配置备份 / BACKUPS`, 系统架构 → `06` (digit keys, palette, rail legend follow `MODULES`); phone tab bar 7 columns with a new glyph; `Architecture.tsx` header `06 / ARCHITECTURE`, module count from `MODULES.length`; `Device.tsx` backup note links to the new page; `docs/ops-windows-cockpit.md` module list and `0`–`6`.
- **Boundary**: no new dependency, no API change, `frontend/dist` rebuilt and committed.
- **Verified**: `node --test frontend/tests/backups.test.mjs` (9) + calendar tests, `npm run build`, `pytest tests` 768 passed / 35 Windows-only skipped, `pyright` 0 errors, markdown lint; browser on temp local + demo roots: 1440×900 fits 30/31 columns with no scroll, 375×812 grid-only horizontal scroll (page width = viewport), keyboard nav, downloaded bytes sha256 = file, demo has no links and `/export/backup` 404.

### LAN-170 Slice 1: config-backup calendar API & single-file download (2026-12-04)

- **Added** (`src/aion/cockpit/backups.py`, `api.py`): `GET /api/backups?month=YYYY-MM` — one row per inventory device (inventory order, no credential/path fields), one cell per day with `status` (`changed`/`unchanged`/`first`/`missing`/`none`), `basis` (`analysis` from `inspected[].backup_status` via the sqlite projection or `analysis.json`; `bytes` when the day has no analysis), `previous_date`, `bytes`, `delta_bytes`, `change_summary` (re-run through `redact_change_summary`), `downloadable`; per device `month_changes` / `last_change` (up to the requested month end; before the month from the index only). Default month = latest inspected day; bad month → 400.
- **Added**: `GET /export/backup/<YYYY-MM-DD>/<device-id>.cfg` — demo root 404 `backup_download_disabled`; path shape, calendar date, `^[A-Za-z0-9_-]+$` + current inventory, `aion.paths` + symlink refusal + `resolve()` containment, fstat regular non-empty; bytes returned as stored with `text/plain; charset=utf-8`, `attachment; filename="<id>_<date>.cfg"`, `no-store`; one stderr line `backup-download time device date ip bytes` (X-Real-IP validated), never the body.
- **Changed** (`deploy/aiom/setup_aiomsvc.ps1`, `setup_aion_web.ps1`): `aionweb` gets `(OI)(CI)RX` on `backups/` only; `raw/` stays closed.
- **Docs**: `conventions.md`, `ops-windows-cockpit.md`, `ops-cloud-demo.md`, `ops-migrate-gw-to-vm.md` (aiom download record = nginx `access.log`), `PRODUCT.md`.
- **Boundary**: no `.cfg` body read outside the download; no index schema change; `backup_continuity` / `risk_engine` / nginx templates untouched; no frontend change (Slice 2).
- **Verified**: `tests/test_cockpit_backups.py` (23), `pytest tests` 766 passed / 35 Windows-only skipped on macOS, `pyright` 0 errors, `lint_markdown.py`; 22 devices × 90 days synthetic root: month payload P95 7.4 ms (index) / 7.2 ms (analysis.json fallback).

### fix (cockpit): rail lock moved under KEYS, compact logout in the foot bar (2026-12-04)

- **Fixed** (`frontend/src/components/Shell.tsx`, `styles/components.css`, `frontend/dist`): owner feedback on LAN-169 — the full-width logout button clashed with the foot bar and sat right under 锁定侧栏, so a pin click could sign the user out. 锁定侧栏 is a layout control and now closes the KEYS group (visible only while the rail is open); the foot bar keeps the status dot and a compact 24px logout control in the same mono/hairline style (icon only when collapsed, icon + 退出 when open).
- **Boundary**: layout and styles only; logout is still a native `POST /_gate/logout` shown only with `X-Aion-Gate: 1`; mobile 更多 drawer unchanged.
- **Verified**: browser check through a local header-injecting proxy (collapsed / hover / pinned, 1440×900; pin and logout ~425px apart); `npm run build`; `pytest` cockpit frontend / gate / API tests; `pyright` 0 errors.

### LAN-169: cockpit calendar date picker & gate-conditional logout (2026-12-04)

- **Added** (`frontend/src/lib/calendar.ts`, `frontend/src/components/DatePicker.tsx`, `frontend/tests/calendar.test.mjs`): dependency-free calendar picker supporting `mode="day"` and `mode="month"` (for LAN-170), strict local-date math (no `toISOString()`), Monday-first 6-row grid, three day states (`has_report` / `no_report` / `no_data`), selected/latest/today indicators, year/month drill-down with empty/out-of-range disabling, roving-tabindex keyboard nav (`Arrow*`/`PageUp`/`PageDown`/`Enter`/`Esc`), 140ms reduced-motion-aware transitions, and `<=900px` bottom-sheet drawer.
- **Changed** (`frontend/src/components/Shell.tsx`, `client.ts`, `state.tsx`, `styles/*`, `frontend/dist/`): replaced desktop/mobile `<select>` with `DatePicker`, moved latest-day shortcut into picker footer (fixed `224px` trigger prevents topbar jitter), gated digit module shortcuts via `MODULES.length`, detected `x-aion-gate: 1` on `/api/days` to render `<form method="post" action="..._gate/logout">` in rail footer and mobile More drawer (`/wall` untouched), and rebuilt `frontend/dist`.
- **Changed** (`deploy/aiom/nginx-aion-aiom.conf`, `deploy/cloud-demo/nginx-aion-demo.conf`): added `add_header X-Aion-Gate "1" always;` at the `server` block level alongside existing security headers.
- **Tests** (`tests/test_demo_gate.py`): verified both nginx templates carry `X-Aion-Gate`, exactly one `Content-Security-Policy` with `form-action 'self'`, and zero location-level `add_header` overrides.
- **Boundary**: no changes to gate auth/session/cookie/PBKDF2, `deck.days` API shape, or `/wall`; no runtime dependencies added.
- **Verified**: `node --test frontend/tests/calendar.test.mjs` (6 passed, Node v26.13.1), `npm run build` (0 errors), `pytest tests` (743 passed, 35 Windows-only skipped on macOS), `pyright` (0 errors), `lint_markdown.py` (passed), browser verified on `:8766` (direct, no logout) and local mock gate proxy (login/logout 303 + 401, 1440/1024/375).

### docs: LAN-158 cloud demo rollout closeout (2026-12-04)

- **Docs** (`docs/ops-cloud-demo.md`): rollout record — `:443` on `e4b7b19` with batch `20261204-150532`, `:8443` v3 retired (service, site, ufw v4/v6, fail2ban `port = http,https`, directories; security group closed by the owner), health-check timer installed.
- **Docs** (`PROGRESS.md`): LAN-158 moved from §1 to §2; LAN-168 round 2 queued (LAN-169 → LAN-170, LAN-171 in parallel).
- **Boundary**: docs only. aiom pushed to `e4b7b19` (no `deploy/aiom/` change, setup not rerun); `gate.json` sha256 unchanged on both hosts; `aqunta-demo` / `:8090` / `:8790` untouched.
- **Verified**: `publish_demo.py --with-app` self-check passed twice (first with `--migrate-app-dir`); health check all-pass, and alerts when `aion-cockpit` is stopped; `lint_markdown.py`.

### fix (cloud demo): health check runs as a static system user (2026-12-04)

- **Fixed** (`deploy/cloud-demo/aion-healthcheck.service`): under `DynamicUser=yes` the unit cannot reach the system D-Bus ("Transport endpoint is not connected"), so all four `systemctl is-active` checks reported `unknown` and the first real run failed. The unit now runs as `User=aion-hc` / `Group=aion-hc` (no-login system account, created once) with `RemoveIPC=yes`; all other hardening unchanged.
- **Docs** (`docs/ops-cloud-demo.md`): health-check section names the account and adds the one-time `useradd`.
- **Tests** (`tests/test_publish_demo.py`): the unit must name `User=aion-hc` and carry no `DynamicUser=`.
- **Boundary**: unit account only; script, timer, gate, nginx and data unchanged. Found during the LAN-158 stage C rollout.
- **Verified**: on the cloud host a transient `systemd-run` with the same hardening and a static user passes all checks (exit 0); `DynamicUser=yes` alone reproduces the failure. `pytest tests/test_publish_demo.py`, `pyright`, `lint_markdown.py`.

### fix (audit): gate-expiry redirect, cross-platform recovery tests (2026-12-04)

- **Fixed** (`frontend/src/api/client.ts`, `frontend/dist`): an open cockpit tab behind the access gate (aiom, cloud demo) showed a data error after the 8-hour session expired or the code was changed; a 401 `{"error":"unauthorized"}` from nginx now returns the browser to `/_gate/`. The local cockpit API never answers 401, so the offline workbench is unchanged.
- **Fixed** (`tests/test_lan130_recovery.py`): the kernel32 lock / PowerShell wrapper suites skip off Windows instead of failing 33 tests, so `pytest tests` is green on the macOS dev machine; CI (windows-latest) still runs them all.
- **Docs**: `AGENTS.md` Commands notes the macOS interpreter path; `PROGRESS.md` records the LAN-158 merge, the owner's gate-code reset, LAN-111 status after the aiom move and pending cloud security updates.
- **Boundary**: no API, gate, nginx or data change; no device access.
- **Verified**: `pytest tests` (macOS, no ignore) green, `pyright` 0 errors, `lint_markdown.py`, `npm run build` (tsc + vite).

### LAN-158: one-command cloud demo publish, `:8443` v3 retired, daily health check (2026-12-04)

- **Added** (`scripts/publish_demo.py`, `src/aion/demo/publish.py`): dev-machine publish: aiom builds the sanitized dataset (`--rerender-reports`, leak -> exit 3), only the sanitized tarball comes back (aiom temp removed), local byte recheck against the repo inventory's identifying fields, `--with-app` `git archive` (clean tree + HEAD on `origin/main`), cloud `/opt/aion/releases/<stamp>` + `/srv/aion-demo/<stamp>` with atomic `ln -sfn` + `mv -T` switches, one-time `--migrate-app-dir`, `aion-demo` site / unit sync with backup and `nginx -t` restore, self-check (demo mode + `last_day`, demo gate copy, public 401, single CSP, `index.html`, `gate.json` sha256), rollback on failure (nothing deleted), then list-and-delete of older releases / batches / backups. 02:30–04:30 refused without `--force-window`. One ControlMaster connection per host (cloud port 22 is ufw `LIMIT`); stdlib + system `ssh` / `scp` only. Exit 0 / 2 / 3 / 4.
- **Added** (`deploy/cloud-demo/aion-healthcheck.{service,timer,sh}`): daily `DynamicUser` check of this project only (cockpit / gate / nginx / fail2ban active, 443 certificate < 3 days, `/_gate/` 200, unauthenticated `/api/days` 401); journald only, unit fails on alert.
- **Added** (`src/aion/demo/sanitize.py`, `build_demo_dataset.py --rerender-reports`): re-render each day's `daily_inspection.html` from the sanitized `analysis.json` with the current template, sanitize again; days that do not fit keep the sanitized original and print `[warn]`. Pseudonyms (demo IPv4 / IPv6 / MAC / serial) now map to themselves, so a second `sanitize_text` pass does not re-map them.
- **Removed** (`deploy/cloud-demo/`): `aion-cockpit-v3.service`, `nginx-aion-demo-v3.conf`; fail2ban `aion-gate` back to `port = http,https`. `.gitattributes`: `*.sh` always LF.
- **Docs**: `ops-cloud-demo.md` (publish usage, health check, aiom first step, restart-after-switch fact, shared-host rule; parallel preview section removed), `ops-migrate-gw-to-vm.md` (cockpit upgrade steps).
- **Boundary**: no gate code / cookie / lockout change, `gate.json` only hashed; production `reports/` never written; no collection.
- **Verified**: `pytest` (macOS, `--ignore=tests/test_lan130_recovery.py`), `pyright` 0 errors, `lint_markdown.py`; read-only aiom trial on the real last 30 days: 30/30 reports re-rendered, aiom leak scan and local recheck clean, temp dirs removed.

### LAN-167: daily report display name 「拂晓简报」 (2026-12-03)

- **Changed** (`src/aion/report/templates/daily_report.html`, `styles.css`, `renderer.py`, `docs/reporting.md`): renamed HTML `<title>` to `拂晓简报 · YYYY-MM-DD`, header eyebrow to `夜巡 · 只读巡检 · 未调用模型`, `<h1>` to `拂晓简报` with inline dark-bg Fuxiao SVG sub-mark (zero scripts/external links), footer sign-off `夜巡 · NIGHTWATCH` (without `©`, preserving existing `©` owner notice for demo sanitizer), debug `.md` heading to `# 拂晓简报（调试） {date}`, and noted the display name in `docs/reporting.md`.
- **Tests** (`tests/test_daily_report.py`): updated old title assertions and added `test_fuxiao_brief_branding_and_filenames` locking title, header, sub-mark path, zero `<script>`, `©` copyright preservation, no-`©` sign-off line, `.md` title, and unchanged filenames (`daily_inspection.html` / `analysis.json`).
- **Boundary**: display title/header/footer copy only; no changes to output filenames, `analysis.json`, risk/health rules, `registration.xlsx`, light-paper colors, `src/aion/demo/`, or `deploy/`.
- **Verified**: `pytest` (macOS with `--ignore=tests/test_lan130_recovery.py`), `pyright` 0 errors, `lint_markdown.py` 0 errors, offline `generate_daily_report.py --date 2026-09-15` on copied `prod-22` + browser & A4 portrait PDF preview.

### LAN-163: 夜巡 gate page & demo footer dual-mode alignment (2026-12-03)

- **Added** (`src/aion/demo/gate.py`): `--mode {prod,demo}` CLI option on `serve` (default `demo` for cloud compatibility) with distinct `prod` (`内网生产环境 · 请输入门禁码`) and `demo` (`演示环境 · 脱敏数据 · 请输入门禁码`) subtitles; dark-only Calibrated Obsidian styling (`#08090c`/`#101217`/`#ff6a2b` focus ring), inline 夜巡 mark + synced `YEXUN_PATH` wordmark SVG, base64 SVG favicon, zero `<script>`, zero external requests, and generic lockout footer/message.
- **Changed** (`deploy/aiom/setup_aion_web.ps1`, `deploy/aiom/nginx-aion-aiom.conf`, `src/aion/demo/sanitize.py`, `docs/ops-cloud-demo.md`, `docs/ops-migrate-gw-to-vm.md`): appended `--mode prod` to `AION-web-gate` (pure ASCII); replaced `@gate_down` 503 page with visitor-only 夜巡 dark HTML (zero `'`, `$`, `<script`, `AION-web`, or `docs/` paths, operator notes moved to nginx comments); updated `DEMO_OWNER_NOTICE` to `© 夜巡 演示环境 · 脱敏数据` and synced ops docs.
- **Tests** (`tests/test_demo_gate.py`, `tests/test_demo_sanitize.py`): verified CLI `--mode` defaults/validation, strict `prod`/`demo` copy separation, zero `<script>` / external URLs / implementation detail leaks, locked 403 rendering, `YEXUN_PATH` sync with `YexunWordmark.tsx`, `@gate_down` & `setup_aion_web.ps1` assertions, and `DEMO_OWNER_NOTICE`.
- **Boundary**: gate UI/mode, `deploy/aiom/`, sanitizer footer, and docs only; no changes to `aion_gate` cookie, `AION-web-*`/`aion-cockpit.service`, PBKDF2/lockout/session logic, `deploy/cloud-demo/aion-gate.service`, or `frontend/`.
- **Verified**: `pytest` 694 passed (`tests/test_lan130_recovery.py` Windows-only ignored on macOS; 42 passed in `test_demo_gate.py` + `test_demo_sanitize.py`), `pyright` 0 errors, `lint_markdown.py` passed (25 files), Chrome DevTools verified `--mode prod` and `--mode demo` at 1920×1080 and 390×844 (0 `<script>`, 0 external requests, 0 overflows, strict copy separation).

### LAN-165: 夜巡 presentation mode `/wall` (2026-12-03)

- **Added** (`frontend/src/wall/`, `App.tsx`, `state.tsx`): standalone `/wall` presentation route bypassing workbench `Shell` shortcuts, fixed 1920×1080 stage scaled with integer `left`/`top` and `transform-origin: 0 0` (zero `will-change`, zero bitmaps, 60px overscan safe area), five manually paged scenes (`overview`, `fleet`, `risks`, `trend`, `delivery`), URL `scene`/`lock`/`date` sync via `setSearchParams(..., { replace: true })`, presenter clicker/keyboard/window-third click navigation, `demo` badge + `演示不发布` chain state, blank loading / no-report / targeted `R` retry states, and rebuilt `frontend/dist`.
- **Changed** (`frontend/src/wall/FleetScene.tsx`, `RisksScene.tsx`, `docs/designs/yexun-wall.md`, `docs/ops-windows-cockpit.md`): runtime font-ready overflow fallbacks (Fleet density downgrade `cards -> compact -> summary`; Risks `problem -> codeLabel -> hide impact -> cap 2 cards`); corrected `yexun-wall.md` (`status === "healthy"` and `03:30 标准巡检`); documented clicker/multi-screen/overscan usage in `ops-windows-cockpit.md`.
- **Tests** (`tests/test_cockpit_frontend.py`): added `/wall` and `/wall?scene=fleet&lock=1` `index.html` fallback assertions.
- **Boundary**: frontend `/wall` and spec/ops docs only; no backend, risk-rule, `/deck/*`, `chain.ts`, or font subset changes.
- **Verified**: font subset check (283 non-ASCII chars, 0 missing), `npm run build` 0 errors, `impeccable detect` (src + live `/wall`) 0 findings, `pytest` 688 passed (`test_lan130_recovery.py` Windows-only ignored on macOS), `pyright` 0 errors, `lint_markdown.py` 0 errors, Edge DevTools 1920×1080/2560×1440/3840×2160 (100% & 200%)/1366×768/1024×768 + 22/demo/36/72 datasets + lock/empty/retry states (0 overflows, 0 console errors, 0 external requests).

### LAN-166: 夜巡 workbench hardening (2026-12-02)

- **Added** (`docs/designs/lan-166-workbench-plan.md`): 4-slice implementation plan and layout evaluation.
- **Changed (Slice 1/4 — `client.ts`, `state.tsx`, `ui.tsx`, `Shell.tsx`, `App.tsx`, styles, `DESIGN.md`)**: eliminated initial `/api/fleet` double-fetch waterfall (`latest ?? localToday()`), added `useResource.retry()` + `ErrorNote` retry button, preserved non-`date` query params in `setDate()`, redirected `/` and `/home` to `/deck` (removing `Gate.tsx`, `Landing.tsx`, `gate.css`), narrowed rail to `56px` with `216px` overlay/pin (`yexun-rail-pinned`), removed CSS `zoom` and `RailChain`, enforced WCAG AA `#08090c` ink on semantic solid badges (`#f2f1ec` on `not_run`/`no_data`/fallback `.sev`), and cleared all `codex-grid-background` findings.
- **Changed (Slice 2/4 — `fleet.ts`, `Fleetviz.tsx`, `Overview.tsx`, styles)**: redesigned `/deck` overview (4-stop nightly track, 3-col brief / 2-col no-report collapse, severity-sorted `OverviewBoard` with URL `?role=` chips, folded A3 distro/legend, `CPU Δ`/`MEM Δ` toggle, and dormant card telemetry) and unified risk-device counts via `riskDeviceCount(fleet)`.
- **Changed (Slice 3/4 — `DeviceDrawer.tsx`, `Fleet.tsx`, `Risks.tsx`, `Overview.tsx`, `Shell.tsx`, styles)**: added native `<dialog>` shared `DeviceDrawer` (`?inspect=`, `j`/`k`/`Esc`, 404/retry, neutral PSU, raw error `null`/`0` distinction, `unevaluated`/`clock_unreliable` focusable alerts, 14d trend), 9-column zero-overflow `Fleet` reusing cached 30d timeline for 14d micro-bars, semantic-colored `Risks` `R0` + keyboard-accessible `<button aria-expanded>` rows + full URL filter sync (`q`/`vendor`/`role`/`status`/`view`/`abn`/`tab`/`sev`/`code`/`inspect`), unified `Shell` `isEditableTarget` + `Esc` top-layer stack, and Slice 2 `Overview` review fixes.
- **Changed (Slice 4/4 — `Device.tsx`, `Timeline.tsx`, `Operations.tsx`, `Architecture.tsx`, `Overview.tsx`, `Fleetviz.tsx`, styles)**: reordered `Device` dossier (risk & env first, removed `<Barcode />`, neutral PSU with `env_power_fault` `SEV_COLOR` highlight, `headroom_ratio`/`hottest` & missing-upper-limit notice, strict `null`/`0` port errors, unified `alarmUnconfirmed` & focusable `clock_unreliable`, `设备分` spacing), moved `Timeline` `StatusMatrix` under KPIs with `?days=` URL sync, score/unscored tooltips, and `已巡检风险设备` label, upgraded `Operations` to 55/45 desktop split and fixed demo `withheld_exports` (`演示不发布`), fixed `Architecture` `1440×900`/`1920×1080` `NodeDetail` clipping and aligned risk-device count to `riskDeviceCount(fleet)`, and deduplicated `OverviewBoard` filtering/sorting.
- **Boundary**: frontend `/deck/*` workbench only (Slices 1–4); no backend, risk-rule, `/wall`, brand-foundation, or gate changes.
- **Verified**: `npm run build` 0 errors, `impeccable detect` `[]`, `pytest` 687 passed (`test_lan130_recovery.py` Windows-only skipped on macOS), `pyright` 0 errors, `lint_markdown.py` 0 errors, Edge DevTools 7 routes × 4 viewports (22-dev & demo) `scrollWidth <= innerWidth`, 5 states, 0 console errors, 0 external requests.

### LAN-166 input: overview layout mockup (2026-12-02)

- **Added** (`docs/designs/mockups/yexun-overview.html`): static, offline layout mockup for `/deck` 总览 with
  sample-data toggles (6 / 22 devices; risk / calm / no-report states) and canvas widths 1440 / 1920 / 390.
  Brief band becomes conclusion · today's P0–P2 list (host + management address) · 30-day health rate; the fleet
  board becomes one severity-sorted grid with role filter chips (no per-role rows); A3 outcome panel folds into the
  board header; 56px rail with hover overlay; nightly-pipeline track as the page-head signature.
- **Boundary**: docs only; no frontend code, no backend or risk-rule change. Sample data is fictional.
- **Verified**: checked in the browser at 1440×900, 1920×1080 and 390×844 with no horizontal overflow and
  0 console errors; markdown lint ok.

### LAN-164: 夜巡 brand & foundation (2026-12-02)

- **Added** (`YexunMark.tsx`, `YexunWordmark.tsx`, `frontend/tools/`): `YexunMark` (40px standard/small variants),
  `FuxiaoMark`, `YexunLockup`, and Noto Serif SC 900 SVG-path wordmarks (`夜巡`, `拂晓简报`); offline subsets for
  `Noto Serif SC` 600/900 + renamed `Yexun Mono` 400/500 (from IBM Plex Mono) with SIL OFL licenses.
- **Changed** (`tokens.css`, `index.html`, `favicon.svg`, `Shell.tsx`, pages): consolidated to dark-only Calibrated
  Obsidian palette + `--dawn`, replaced all visible `AION` brand strings and `日报` copy with `夜巡` / `拂晓简报`,
  fixed `.delta-row`/`.change-row` side-border finding, and rebuilt `frontend/dist`.
- **Removed**: `AionCore.tsx`, `BrandMark`, Paper light theme / theme toggle / `aion-theme` storage, and legacy
  `Geist` / `Geist Mono` / `AION Display` / `Oxanium` fonts. Internal `aion` identifiers, routes, and exports unchanged.
- **Verified**: `npm run build` 0 errors, `impeccable detect` 0 findings, `pytest` 687 passed (`test_lan130_recovery.py`
  skipped on macOS), `pyright` 0 errors, markdown lint ok, Edge DevTools 1440×900 & 1920×1080 0 errors/0 external requests.

### LAN-162: 夜巡 brand and presentation-mode specs (2026-12-02)

- **Added** (`docs/designs/yexun-brand.md`, `docs/designs/assets/`): display name 夜巡 / 拂晓简报, mark geometry and
  SVG paths, colour aliases, font roles. Display-only: `aion` package, env, cookie, task and file names unchanged.
- **Added** (`docs/designs/yexun-wall.md`, `docs/designs/mockups/`): `/wall` spec — fixed 1920×1080 stage, five
  manually paged scenes, `?scene=&lock=1` for multi-screen, field mapping to `/api/fleet` and `/api/timeline`,
  information budgets, 4K/DPI acceptance. No backend change.
- **Added** (`PRODUCT.md`, `DESIGN.md`): committed the LAN-162 product/design baselines with decisions D6–D9
  (name, `/wall`, dark only, Noto Serif SC subset + IBM Plex Mono). `docs/designs/lan-162-upgrade-proposal.md`
  kept as the audit input, marked partly superseded.
- **Changed**: the uncommitted tactical draft was archived to branch `wip/lan-162-tactical` (not for merge).
- **Verified**: docs only; markdown lint and pytest run locally.

### fix: post-audit cockpit, nginx CSP & test fixes (2026-11-29, no Linear ticket)

- **Fixed** (`frontend/src/lib/status.ts`, `tests/test_cockpit_code_labels.py`): added missing backend risk/warning
  codes (`cpu_critical`, `mem_critical`, `mem_high`, `temperature_abnormal`, `json_invalid`, `json_unexpected_type`,
  `missing_file`) to `CODE_LABEL` while keeping legacy keys, locked by an AST/module alignment test (runs standalone;
  also pins the variable-passed `command_failed` / `capability_unsupported`).
- **Fixed** (`deploy/aiom/`, `deploy/cloud-demo/`): added `proxy_hide_header` for `Content-Security-Policy`,
  `X-Frame-Options`, `X-Content-Type-Options`, and `Referrer-Policy` across all 3 nginx configs so upstream headers
  do not duplicate nginx's policy headers.
- **Fixed** (`Device.tsx`, `Operations.tsx`, `Charts.tsx`, `pages.css` + rebuilt `frontend/dist`): wrapped Device
  slot-memory and command tables in `.tbl-wrap` to remove horizontal overflow; fixed 5-card `.kpis-5` row and 5-tick
  Gantt axis spacing on Operations; prevented right-edge x-axis clipping and date collisions in `LineChart` / `Columns`.
- **Fixed** (`tests/test_data_root.py`, `docs/ops-windows-cockpit.md`): resolved `Path(tmp)` symlink mismatch on macOS;
  documented module `05 系统架构` and shortcuts `0`–`5`.
- **Verified**: `npm run build`, `pyright` 0 errors, markdown lint ok, `pytest` green (Windows lock suite verified on CI).

### Security: fixes from the 2026-11-20 read-only review (2026-11-25, no Linear ticket)

- **Fixed** (medium): `short_change_summary` snippets could carry plaintext SNMP community, `simple` password,
  `password` / `key` / `secret` / `pre-shared` lines into `analysis.json`, report HTML, `registration.xlsx`, the
  cockpit and the demo. Such snippet lines now read `敏感配置行已隐藏`; +/- counts and `normalize_backup_text`
  equality unchanged (a changed community still counts as a change). Demo `sanitize_text` redacts stored summaries.
- **Fixed** (low): the summary snippet is the first changed block; a later replace block no longer overwrites it.
- **Fixed** (low): `report/renderer.py:bar_svg` HTML-escapes bar labels.
- **Added** (hardening): optional per-device inventory boolean `legacy_algorithms` overrides
  `ssh.allow_legacy_algorithms` (absent / null = global; non-bool rejected). Global default, settings example and
  every inventory row unchanged, so production behaviour is the same. Unit tests only, no device contact.
- **Accepted risk**: `react-router-dom` 6.30.6 open-redirect advisories need v7; not upgraded here (PROGRESS §5).
- **Observed OK**: cockpit read-only WAL access: the 04:15 index rebuild ran fine on the new collector after the
  2026-11-24 cutover. No code change.
- **Verified**: `tests/test_security_review_20261125.py`; pytest, pyright 0 errors, markdown lint.

### chore: drop Droid (Factory.ai) (2026-11-25)

- **Removed**: `droid-wiki/` (50 generated pages) and `.github/workflows/droid.yml` (`@droid` trigger). The team
  dropped Droid because its subscription quota was too low; a replacement wiki will be written separately.
- **Changed**: `AGENTS.md`, `CLAUDE.md`, `PROGRESS.md`, `docs/conventions.md`, `.gitignore`, `.markdownlintignore`
  and `tests/test_lint_markdown.py` no longer reference Droid, `droid-wiki/` or `.factory/`. PR gating stays CI only.
- **Boundary**: docs / config / one test fixture list. No `src/` / `scripts/` change. History entries untouched;
  the wiki stays recoverable from git history.
- **Verified (macOS)**: pytest failure set identical to `main` (Windows-only cases), pyright 0 errors, markdown lint ok.

### ops: collector move gw → aiom, standby + cutover (2026-11-20 / 11-24)

- **Added**: `docs/ops-migrate-gw-to-vm.md`: machines, accounts, collection gate, cockpit on 443, push-from-Mac code
  delivery, phase A record / acceptance, phase B sync, phase C cutover / rollback, phase D decommission, pitfalls.
- **Added**: `deploy/aiom/`: `setup_aiomsvc.ps1` (account, logon rights, read-only program roots, `raw/` `backups/`
  closed to other users), `register_aiom_tasks.ps1` (four daily tasks as `aiomsvc`, Password logon, state kept), `setup_aion_web.ps1` + `nginx-aion-aiom.conf` (nginx 443 → LAN-156 gate → read-only API,
  as non-admin `aionweb`, private name-constrained CA). No keys, passwords or gate code in the repo.
- **Changed** (owner decisions): schedule docs note the aiom account principle (Interactive stays gw-only);
  cockpit / migrate docs note the aiom 443 exception. `AGENTS.md` lists `deploy/aiom/`; worktree pyright hint no
  longer hardcodes the old host's drive path.
- **Boundary**: docs + deploy templates. No `src/` / `scripts/` change. Cutover 11-24: gw tasks Disabled, aiom
  tasks enabled; device contact limited to handshake + auth-only checks (no shell, no commands).
- **Verified on aiom**: 56,884 runtime files sha256-identical to gw; pytest 711 passed, pyright 0 errors, markdown
  lint ok; reports / registration for 11-18..11-20 identical except timestamps; wrappers exit 0 as `aiomsvc` on a
  scratch data root; 443 gate flow (redirect, 401, login, 200) checked from the LAN. Cutover: 59,648 files
  sha256-identical after final sync; 22/22 host keys match, 22/22 read-only auth ok.

### LAN-160: Cockpit v3 polish + system architecture module (2026-11-02)

- **Fixed**: hover tooltips (device status strip, fleet tiles, charts, gantt) were offset from the cursor:
  `position: fixed` resolved against the animated `.page`. The tip now portals to `<body>`; restyled to the theme.
- **Changed**: overview re-laid out: KPI tiles carry small graphics (device cell bars, P0–P3 stack, load meters,
  signal lamps); the 30-day trend row no longer leaves dead space (change panel follows the chart height and
  scrolls); recommendations read in two columns; the duplicate severity panel is gone.
- **Changed**: less prose: landing subtitle / description / "how it works" paragraph removed, demo note moved into
  the DEMO badge tooltip, page subtitles shortened. Landing adds a 30-day healthy-rate strip; rail shows the
  nightly chain for the selected day.
- **Added**: module `05 系统架构` (`/deck/arch`, key `5`): 20 real components / 22 paths (scheduler → SSH →
  vendors / profiles → parsers → raw/ data/ → analysis → report / registration → index → API → UI, plus the
  sanitize → gate → cloud demo chain); packets on one rAF loop, phase replay, live per-component readouts.
  Landing entry: animated AION core.
- **Added**: fonts (OFL): Smiley Sans subset renamed "AION Display" for headlines (`frontend/tools/subset_display_font.py`),
  Oxanium for readouts. Licenses in `frontend/src/assets/fonts/`.
- **Added**: `deploy/cloud-demo/` v3 preview on `:8443` (`aion-cockpit-v3.service` → `127.0.0.1:8768`, same gate);
  fail2ban jail covers 8443. Boundary: frontend + deploy only; no API, collection, rule or threshold change.
- **Verified**: `npm run build`, pytest, pyright, markdown lint; headless Chrome sweep of every route (dark / light,
  1600 / 1100 / 390 px), no console errors, map at display refresh rate.

### LAN-157: H3C releases with no current-alarm command (2026-11-01)

- **Finding**: S5120-EI 2202 / S5120-SI 1513 / S5130S-HI R612x–R63xx manuals have no current-alarm command
  (only transceiver / RMON alarms). No live probe: no candidate to run. Evidence in the Linear comment.
- **Added**: `ConfirmedUnsupported` in `profiles/capabilities.py` (vendor + series token + software token +
  manual): `S5120`+`2202P06`, `S5120`+`1513P62`, `S5130S`+`6113` → `alarm`. Command table unchanged.
- **Added**: `meta_standard.json` per-command `unsupported` (CLI reject + registry match only; never timeouts).
  `load_day` then emits `capability_unsupported` instead of `command_failed`: still unevaluated, P3, no deduction.
- **Added**: raw-reject `alarm.txt` fixtures for the three families; `tests/test_lan157_regression.py`.
- **Changed**: cockpit shows parse-warning code labels and counts alarm-unevaluated devices (not zero alarms).
- Boundary: old meta keeps `command_failed`. **Verified**: pytest, pyright, markdown lint, `npm run build`.
- **Production** (main `d1a21e2`, 2026-11-01): same-day single-device standard rerun on dev-14/15/17/18/19
  (backed up first): alarm `unsupported=true`, other commands as at 03:30; risks / counts unchanged,
  5 × `command_failed` → `capability_unsupported`; cockpit lists exactly those 5 as alarm-unevaluated.

### Review: post-merge code review of #105–#114 (2026-11-01, in PR #115)

- **Fixed**: demo gate handler had no socket timeout; one stalled connection blocked every login and
  `auth_request` on the single-threaded server (now 10 s).
- **Fixed**: device dossier matched recommendations by hostname prefix, so `SW-1` also showed `SW-10`'s rows.
- **Fixed**: demo sanitizer now fails closed past 254 management addresses instead of writing invalid IPs.
- **Found, not code**: the collector checkout ran `e3c0980` (LAN-159 not pulled), index v2. Resolved
  2026-11-01: pulled `d1a21e2`, `rebuild_cockpit_index.py --all-days` (81 days, v3 columns).
  Reviewed without findings: LAN-159 health / index / read model, cockpit API path checks, sanitizer leak scan,
  nginx template, CI, markdown lint script.

### LAN-159: Healthy-device rate replaces the summed health score (2026-11-01)

- **Changed**: fleet metric is `healthy_rate` = inspected devices with no P0–P2 row / inspected (floored %),
  with `healthy_devices`; it no longer falls as the fleet grows. `inspected[].device_score` = 100 − that
  device's deductions (floor 0). Shared pure module `aion/health.py`. `health_score` is no longer written.
- **Changed**: daily report KPI shows the rate and "N/M 台无 P0–P2 风险"; device table has a 设备分 column.
- **Changed**: cockpit index schema v3 (`healthy_devices` / `healthy_rate`; `analysis_health_score` dropped on
  upgrade, un-rebuilt rows fall back to `analysis.json`). Overview gauge / brief / 30-day chart, landing,
  timeline use the rate; fleet table and device dossier show the device score. `frontend/dist` rebuilt.
- **Removed** (F-6): unused `DeviceRecord.alarm_max_severity`; `alarms.json` `max_severity` stays.
- Boundary: P0–P3 rules and deduction numbers unchanged; old `analysis.json` not rewritten (the cockpit
  derives the rate from `inspected` + `risks`). **Verified**: pytest, pyright, markdown lint clean; 30-day
  read-only replay: derived = re-run rate on every day (54–86%; old score 5–72); demo cockpit checked.

### Docs: status sync after LAN-156 (2026-11-01, no Linear ticket)

- **Changed**: PROGRESS §1 keeps only LAN-110; LAN-156 and LAN-152 (closed in Linear after the post-collection
  check: USG9560 temperature parsed, 5 H3C alarm hints still shown as unevaluated) added to §2; LAN-124/125/127
  rows moved to `docs/archive/progress-phase6.md` §7.
- **Removed**: stale follow-up F-9 (cockpit P1 label), resolved by LAN-155.
- **Changed**: follow-ups F-6 and the H3C alarm gap became LAN-159 / LAN-157; §1 lists the queued tickets.
  LAN-159 now also covers the health-score redesign. dev-14/15 fan fault moved to §3 as known and reported.
- **Changed**: PROJECT.md notes the demo access gate. No code change.

### LAN-156: Public cloud demo with access gate (2026-11-01)

- **Added**: `aion.demo.gate` + `scripts/demo_gate.py`: stdlib gate on `127.0.0.1:8767`, nginx `auth_request`
  target. PBKDF2-hashed code (never in the repo); 2 wrong codes per address lock it until `unlock`; 10 wrong
  codes per hour site-wide pause new logins for 1 h (open sessions keep working); 8 h HMAC session cookie
  (HttpOnly / Secure / SameSite=Strict). CLI: `serve`, `set-code`, `revoke`, `unlock`, `status`.
- **Added**: `deploy/cloud-demo/`: nginx (gate on every path, GET only, login rate limit, CSP and other
  security headers), hardened systemd units (no write paths, localhost-only network), fail2ban jail
  (80/443 only), certbot reload hook for Let's Encrypt IP certificates.
- **Fixed**: demo sanitizer leaked login names in device log phrasing (`SSH user X (IP: ...)`,
  `User X logged out`, `-User=X-IPAddr=`, `username ...: (X,`) and the report footer's organisation
  name and phone. Both are now replaced and the leak scan refuses to publish if either survives.
- Deployed to the cloud demo host; docs: `docs/ops-cloud-demo.md`. No cockpit API, collection, profile
  or threshold change. **Verified**: pytest, pyright, markdown lint clean; live gate lock/unlock checked.

### Chore: Markdown lint baseline and CI gate (2026-10-31, no Linear ticket)

- **Changed**: MD013 (line length) off in `.markdownlint.json` and `.pymarkdown.json`; it was 85% of
  findings, and hard-wrapping Chinese prose breaks sentences. The two configs now hold the same rules.
- **Changed**: `.markdownlintignore` also skips `droid-wiki/` (generated), `docs/archive/` (verbatim) and
  `tests/fixtures/` (probe records); these were 82% of editor findings.
- **Added**: `scripts/lint_markdown.py`: git-tracked `*.md` minus `.markdownlintignore`, run with
  `--config .pymarkdown.json` (pymarkdown never auto-loaded that file). `lint_markdown.ps1` wraps it.
  CI runs it (`pymarkdownlnt==0.9.40`). Tests: `tests/test_lint_markdown.py`.
- **Fixed**: blank line after 51 CHANGELOG headings (MD022/MD032); `<x>` in backticks (MD033);
  `CLAUDE.md` starts with a heading (MD041). Maintained docs: 18 files, 0 findings.
- **Removed**: `check_markdown_line_length.py`, `wrap_markdown_lines.py` (it dropped list indentation)
  and their test.
- No code, profile, threshold or schedule change. **Verified**: pytest, pyright, markdown lint all clean.

### Chore: Windows dev-environment hardening (2026-10-31, no Linear ticket)

- **Added**: `.gitattributes` (`* text=auto`, binary assets). The index was already all LF;
  `git add --renormalize .` changes nothing. Working-tree endings still follow `core.autocrlf`.
- **Added**: `tests/test_ps1_encoding.py`: `scripts/*.ps1` must be ASCII or UTF-8 with BOM, because
  Task Scheduler runs them with Windows PowerShell 5.1, which reads BOM-less UTF-8 as GBK.
- **Fixed**: non-ASCII `→` / `—` removed from `_data_root.ps1` (comments) and `lint_markdown.ps1`
  (an error string).
- **Changed**: CI and `AGENTS.md` run `pyright src scripts tests`; `scripts/` was never type-checked in CI.
- **Changed**: seven text-mode `subprocess.run` calls in tests add `errors="replace"`, so a GBK
  child output fails the assertion instead of raising `UnicodeDecodeError`.
- **Docs**: `docs/conventions.md` adds「文本 I/O 与 Windows 编码」; `AGENTS.md` Commands covers the venv-only
  interpreter, pyright from a worktree, and `powershell.exe` for wrapper checks. PROGRESS: LAN-155 moved to done.
- No `src/` change, no profile, threshold, schedule or device change.
- **Verified**: pytest all passed (default and `PYTHONUTF8=1`), pyright `src scripts tests` 0 errors.

### LAN-155: Cockpit rebuilt, promoted to `/`, final polish and demo datasets (2026-10-31)

- **Added**: new `frontend/` (React + Vite, SVG charts, offline Geist, light/dark), dist committed. Gate `/` →
  home `/home` → overview (daily brief), fleet, risk ledger, timeline, operations, device dossier.
- **Added**: `cockpit/deck.py`; read-only `GET /api/days|fleet|timeline`, `/api/device/{id}[/trend]`; status and
  risk level reuse `read_model.assemble_day`. `/api/days` reports `dataset` (`local` / `demo`).
- **Added**: responsive system (content cap, 2K/4K zoom, ≤ 900 px phone shell with tab bar, risk cards);
  deploy base `AION_BASE` for sub-path builds; Factory-style buttons; count-up readouts.
- **Added**: `scripts/build_demo_dataset.py` / `aion.demo.sanitize`: sanitized demo data root (hostnames,
  sites, IPs, MACs, serials, accounts, paths), index rebuilt, leak scan, `DEMO_MANIFEST.json`; demo roots
  never fall back to the program inventory. `docs/ops-cloud-demo.md`.
- **Removed**: old workbench UI, `/api/overview|day|history`, `/api/device/{id}/history`, v1-only read-model
  functions and UI-source tests, `.agents/skills/verify-cockpit`.
- **Kept**: sqlite index schema, rebuild CLI, daily chain, `/export/*`, 127.0.0.1 bind, CSP.
- **Verified**: pytest 668 passed, pyright 0 errors, frontend build; browser pass at 1440, 2560, 3840,
  390 (portrait / landscape), 820; sanitizer run on 30 live days, independent grep clean.

### Docs: Refresh and restructure droid-wiki (2026-10-29, no Linear ticket)

- **Changed**: `droid-wiki/` re-synced to main `b9a8584` (was `d007dd5`). Vendor
  registry, collection, parser and day-loading pages now describe series command
  selection (`profiles/capabilities.py`), `plumbed_sections()`, `parse(commands=...)`
  as the planned table, the H3C `alarm_outcome` / `foreign_commands` chain, and the
  import-boundary rules. Stale `section_command_names` references removed.
- **Changed**: `overview/architecture.md` rewritten as C4-style views (context,
  containers, layered packages + exact dependency table from the import graph,
  runtime sequence, nightly Gantt, data lineage, deployment) plus an
  invariants-to-tests table. All Mermaid diagrams render-checked.
- **Removed/merged**: 59 → 49 pages; `fun-facts`, `by-the-numbers`,
  `cleanup-opportunities/*` (→ `background/tech-debt.md`), `features/scheduling`
  and `features/licensing-and-data-root` (→ daily workflow / deployment),
  `development-workflow` and `tooling` (→ contribute index / testing). Contributor
  lines, ticket citations and dated incident logs dropped. `.wiki-meta.json` updated.
- No code, test, profile, threshold, CI, or scheduling change. No device SSH.

### Docs: Slim agent instruction files (2026-10-29, no Linear ticket)

- **Changed**: `PROGRESS.md` is a short status board (769 → ~110 lines): active
  tickets, done index, production prohibitions, pitfalls, follow-ups. Former
  sections 1–5 moved verbatim to `docs/archive/progress-phase6.md`.
- **Changed**: `AGENTS.md` adds `Commands`, a write budget for `PROGRESS.md` /
  `CHANGELOG.md`, multi-agent worktree rules, and a no-`@droid` rule (Droid
  review is paid and on demand); the handoff rule now points to the budget.
- **Added**: `CLAUDE.md` imports `AGENTS.md`, so all agents share one rule file.
- **Moved**: closed LAN-121 validation reports and the LAN-144 bug report from
  `docs/` to `docs/archive/`; path mentions in `CHANGELOG.md` and the archive
  are updated (the only change to the verbatim snapshot).
- **Fixed**: stale `.cursor/` path in `verify-cockpit/MARKDOWN.md`;
  `docs/conventions.md` names the three agents that share `AGENTS.md`.
- No code, test, profile, threshold, CI, or scheduling change. No device SSH.

### LAN-154 follow-up: Tighten review-flagged tests (2026-10-29)

- **Scope**: tests only, from the last Droid review of PR #100. The
  empty-chain check in `test_parser_names_follow_the_collect_edit` removed
  the `alarms` rows and then asserted that no `alarms` rows were left, so it
  could not fail. It now passes that table through `H3CPlugin.parse` and
  asserts `inputs.alarms == []` and `alarm_outcome == "unevaluated"`.
  `import ast` moves to the top of `tests/test_lan149_regression.py`.
  `_FrozenDateTime.now` in `tests/test_lan154_regression.py` builds its
  instant from `_FIXED` instead of repeating the literal.
- **Unchanged**: all source under `src/`, fixtures, baselines, and expected
  values. LAN-154 merged on main as `ecf063f` (PR #100).
- **Tests**: `pytest tests`: 701 passed, 51 subtests. `pyright src tests`:
  0 errors.

### LAN-154: Pass the planned command table into plugin.parse (2026-10-27)

- **Scope** (PR #100): `collect._parse_outputs` and `_collect_profile` pass the planned
  `commands` into `plugin.parse`. `VendorPlugin.parse` gains keyword-only
  `commands: Sequence[CollectCommand] | None = None` (the plan for this run,
  not the execution result; plugins that do not use it ignore it). H3C
  standard builds the alarm chain from `plumbed_sections()` rows in that
  table, in table order, and still checks it with `h3c_supplied_alarm_names`.
  `commands is None` falls back to `H3C_ALARM_CANDIDATES`. A non-None table
  with no `alarms` rows is an empty chain and stays unevaluated (fail-closed;
  it does not restore the candidate names). The chain is not filtered by
  `result.ok`, raw keys, or meta. `plumbed_rename_sections(vendor, declared)`
  is the dict/key check from the old `_rename_plumbed` and does not look up a
  plugin. `apply_series_commands` takes `rename_sections` (default empty, so
  no renames). `get_standard_commands` passes
  `plumbed_rename_sections(vendor, plugin.plumbed_sections())`.
  `section_command_names`, `_vendor_standard_commands`, and `_rename_plumbed`
  are deleted. `capabilities.py` no longer imports `aion.vendors`.
- **Allowlist**: the `aion.profiles.capabilities` → `aion.vendors` exception
  is removed. A new check rejects any `aion.*` import from the root package
  `aion`. The basic and standard facade exceptions stay, so
  `{aion.profiles, aion.vendors}` stays. The synthetic unlisted-site example
  moved from the deleted capabilities edge to `aion.profiles.basic` →
  `aion.vendors` because that exception was removed.
- **Unchanged**: `parse_h3c_standard` signature, regexes, Huawei and DPtech
  parse logic, `SeriesProfile`, the USG9560 registration, meta/data/analysis
  JSON fields, the basic command table, and P0–P3. No new dependency. No
  device SSH, no `--all`, and no write to production `raw/` `data/`
  `reports/` `backups/` `logs/` or SQLite. Does not close LAN-121.
- **Tests**: `pytest tests`: 701 passed, 51 subtests. `pyright src tests`:
  0 errors. Standard fixture baselines were recorded on `bbd52fb` before the
  source change. A function-local `from aion.vendors import get_plugin` in
  `capabilities.py` failed `test_capabilities_does_not_import_vendors`.
  Filtering the H3C alarm chain by `raw_outputs` keys failed
  `test_rejected_alarm_absent_from_raw_stays_on_the_chain` (`inputs.alarms`
  became `[]` instead of `["alarm"]`). Those probes were reverted.
- **Review follow-up**: the helper is named `plumbed_rename_sections`, so it
  no longer shares a name with the `rename_sections=` keyword. The module
  docstring in `capabilities.py` is reflowed. The empty-chain test now also
  runs `load_day` / `analyze_day` and asserts one `command_failed` 未评估
  hint, health score 100, and outcome `parse_warning`. LAN-154 test temp
  roots are removed after each test. The baseline test reuses the vendor
  tests' fixture loaders instead of copying them; the S5720 mapping moved
  from a `setUp` into `test_huawei_standard._load_s5720_raw`.

### LAN-153: Import boundary test and VendorPlugin.plumbed_sections (2026-10-27)

- **Scope**: `tests/test_import_boundaries.py` (new, stdlib `ast` only).
  `VendorPlugin.plumbed_sections() -> dict[str, tuple[str, ...]]` is the
  rename allowlist. `HuaweiPlugin` and `DPtechPlugin` return `{}`.
  `capabilities._rename_plumbed` calls that method instead of probing with
  `getattr`. H3C's `plumbed_sections` is unchanged. The dict and
  non-empty-string key checks stay. The local `from aion.vendors import
  get_plugin` in `_rename_plumbed` stays for PR2. No parser, command table,
  SeriesProfile, collect, Basic, P0–P3, risk-rule, or stored JSON change.
  `section_command_names` and `_vendor_standard_commands` are unchanged. No
  new dependency. No device SSH, no `--all`, and no write to production
  `raw/` `data/` `reports/` `backups/` `logs/` or SQLite. Does not close
  LAN-121.
- **Allowlist** (source module → target package). The functions that import
  the target must equal the listed set. A missing name is a stale exception.
  Any other function, and any module-level import, fails as
  `unlisted site <source> -> <target>: <function or <module>>:<line>`:
  - `aion.profiles.capabilities` → `aion.vendors`: temporary. Delete this
    entry when LAN-154 (PR2) merges. Sites: `_rename_plumbed`,
    `_vendor_standard_commands`.
  - `aion.profiles.basic` → `aion.vendors`: long-term registry facade since
    R1. Sites: `get_basic_commands`, `supports_basic_profile`.
  - `aion.profiles.standard` → `aion.vendors`: long-term, same reason.
    Sites: `get_standard_commands`, `supports_standard_profile`.
  - `aion.config` → `aion.thresholds`: long-term. `_validate_settings` reuses
    threshold parsing. This ticket does not break that cycle.
- **Cycles**: Allowlisted edges are removed and that package graph must have
  no cycle. On the full graph, strong components with more than one package
  must equal `{aion.config, aion.thresholds}` and
  `{aion.profiles, aion.vendors}`. LAN-154 deletes only the capabilities edge.
  The basic and standard facades stay, so the profiles/vendors component
  stays. An extra or larger component fails and names its packages. The
  unused `type_checking_imports` helper is gone.
- **Tests**: `pytest tests`: 694 passed, 40 subtests. `pyright src tests`:
  0 errors. Guard checks were reverted and are not in this change. A
  function-local `from aion.profiles import standard` in
  `src/aion/parsers/h3c_basic.py` failed
  `test_parsers_do_not_import_forbidden_packages`. Removing the local import
  in `_vendor_standard_commands` failed
  `test_allowlist_entries_are_not_stale`. An extra function importing
  `aion.vendors` from `capabilities.py`, and a module-level
  `import aion.vendors` in `profiles/basic.py`, failed the same test as
  unlisted sites. A function-local `from aion import paths` in
  `src/aion/thresholds.py` failed
  `test_full_package_components_match_the_known_set`. Those probes were
  reverted.

### Docs: Sync ticket and merge status (2026-10-27)

- **Scope**: `AGENTS.md` (active ticket), `PROGRESS.md` (status lines and a
  2026-10-27 decision entry), this file. No code, test, profile, report, or
  wrapper change. No collection, no device SSH, no `--all`.
- **Registration correction**: LAN-151 (`8ac01d4`, PR #94) and LAN-149
  (`0f6a474`, PR #90) were recorded as "this branch, not merged"; their status
  lines and changelog entries now say merged. LAN-121 is Done in Linear since
  2026-10-20 (closed by the owner as stale); `AGENTS.md` now names LAN-152, which
  is In Progress in Linear, as the active ticket. The Linear project AI-OM-Platform is back to In Progress with a
  current summary.

### LAN-151: Align CI dependency resolution with pyrightconfig.json (2026-10-23)

- **Scope**: `.github/workflows/ci.yml` (creates `.venv`, installs dependencies
  into it, runs pytest and pyright from it), `docs/conventions.md` (CI bullet
  notes the venv). No source, test, parser, profile, report, or wrapper change.
  No runtime dependency added. No model call, no device SSH, no `--all`, and no
  write to production `raw/` `data/` `reports/` `backups/` `logs/` or SQLite.
  Does not close LAN-121. Merged on main as `8ac01d4` (PR #94).
- **Before**: CI installed requirements into the runner's setup-python
  environment. `pyrightconfig.json` points `venvPath: "."` / `venv: ".venv"` at
  a venv the runner never created, so pyright logged
  `venv .venv subdirectory not found` and resolved imports from the system
  site-packages instead of the configured venv (still 0 errors).
- **After**: CI creates `.venv` in the workspace, installs `requirements.txt`
  plus `pytest==9.1.1` and `pyright==1.1.411` into it, and runs `pytest tests`
  and `pyright src tests` from `.venv/Scripts/python.exe`. Runner dependency
  resolution now matches the local machine and the pyright venv warning is gone.
- **Tests**: local `pytest tests`: 632 passed, 21 subtests. `pyright src tests`:
  0 errors. On the PR, the CI run must be green and the `Type check` step log
  must not contain the venv warning.

### LAN-150: Commit-level CI workflow (2026-10-22)

- **Scope**: `.github/workflows/ci.yml` (new: `pytest tests` and `pyright src tests` on push to
  `main` and on `pull_request`), `docs/conventions.md` (CI pyright bullet points at the
  workflow). No source,
  parser, profile, report, registration, or wrapper change. No runtime dependency added;
  `pytest` and `pyright` are dev tools already used locally and are pinned in the workflow to
  the local versions. No model call, no device SSH, no `--all`, and no write to production
  `raw/` `data/` `reports/` `backups/` `logs/` or SQLite. Does not close LAN-121. Merged on
  main as `db79593` (PR #92).
- **Before**: Actions was enabled (`allowed_actions: all`), but no workflow ran on push or on
  `pull_request` `synchronize`. PR #90 head `5561c33` reported 0 check runs and an empty
  `statusCheckRollup`, so API-based PR reviewers saw no CI status for the head commit.
- **After**: Every push to `main` and every PR update (including `synchronize`) runs the unit
  suite and the type check on GitHub and posts check runs on the head commit, so reviewers
  and the GitHub API see CI status. The CI job runs on `windows-latest`: the LAN-130 recovery
  lock is
  kernel32-based (`src/aion/recovery/lock.py`), so its tests cannot run on a Linux
  runner. The first run on `ubuntu-latest` failed 33 of them (`LockError(0)`) while
  601 passed. The job also pins `TEMP`/`TMP` to the long form
  `C:\Users\runneradmin\AppData\Local\Temp`, because the windows-latest default is
  the 8.3 short form and made `tempfile` paths differ from their `Path.resolve()`
  expansion.
- **Tests**: local `pytest tests`: 632 passed, 0 failed, 0 skipped. `pyright src tests`:
  0 errors. Both workflow YAML files parse. This PR is the first in the repository to
  carry CI checks. Its first CI run (`ubuntu-latest`) failed 33 kernel32 lock tests while
  601 passed, which moved the job to `windows-latest`. The first `windows-latest` run
  then failed only `test_data_root.py::test_settings_override_absolute_and_relative`
  (631 passed; the runner's 8.3 `TEMP` quirk), fixed by the long-form `TEMP`/`TMP` pin.
  The merged head `f55ff47` then passed all checks on `windows-latest`.

### LAN-149: Series-scoped standard temperature command for USG9560 (2026-10-22)

- **Scope**: `src/aion/profiles/capabilities.py`; `get_standard_commands` and
  `get_basic_commands`; collect reads same-day `identity.json` `software_version`
  and passes inventory `model` plus that string into command lookup and
  `plugin.parse`. Huawei USG temperature rows. H3C alarm candidate walker
  with no production fallback registered. `load_day` warns when every alarm
  candidate is non-table text. Tests: `tests/test_lan149_regression.py`,
  `tests/fixtures/huawei_usg9560_standard/temperature.txt`, and
  `tests/fixtures/h3c_s9810_standard/alarm.txt` (sanitized 2026-10-22 S9810
  `display alarm`). Docs:
  `docs/profiles.md`, `docs/reporting.md`. No Basic command added. No P0–P3,
  threshold, deduction, inventory, wrapper, or Task Scheduler change. No
  `--all`. No write to production `raw/` `data/` `reports/` `backups/` `logs/`
  or SQLite. Does not close LAN-121. Squash-merged on main as `0f6a474` (PR #90).
- **Before**: USG9560 `display temperature all` failed with too many parameters,
  so temperature stayed unevaluated. `display health` on that device is a
  CPU/memory table. Five H3C devices on three software trains (Comware 5.20 Release
  2202P06 and 1513P62, and Comware 7.1.070 Release 6113) reject `display alarm`.
  `display trapbuffer` is not a current-alarm source.
- **After**: A registered series may replace or append one standard CLI when
  the vendor, model token, and verified software token all match. USG9560
  collects `display temperature` only when same-day identity software contains
  `V500R001C60SPC500`. Any other release keeps `display temperature all`.
  Parsed rows keep slot, sensor, status, current °C, and Fatal as `upper_c`.
  All-NORMAL output does not open `temperature_abnormal`. A non-NORMAL status
  still uses deduction 5. CPU/memory health still leaves the temperature
  warning in place. Unknown models keep `display temperature all`. H3C
  production alarms stay `display alarm` only, so those five warnings stay
  unevaluable. Alarm text that is not an alarm table is omitted from `inputs`.
  If the chain accepts no alarm table, that text is `foreign_commands` and the
  section stays unevaluated. The multi-chassis header is not an alarm row.
  Review round 2 on PR #90.
- **Review round 3 (PR #90)**:
  - The production single-`alarm` path uses the same candidate validation as
    a chain. Successful non-table text on an ordinary model is
    `foreign_commands`, `inputs.alarms` is empty, and the section stays
    unevaluated. A four-field log line is no longer counted as an alarm.
  - Alarm rows are read with the columns of their own header
    (`Slot Level Info`, `Slot CPU Level Info`, `Chassis Slot CPU Level Info`).
    A row counts only when it fills every column and its level is a known
    severity word. Three-column rows parse. Multi-chassis rows set
    `max_severity` (F-5 closed). A header followed only by rows that do not
    fit is `unparsed`: not declared, not a valid zero, and a later candidate
    can still supply the table. `No alarm information.` stays a valid zero.
  - `model_has_series` and `software_has_token` share one `_has_whole_token`
    helper.
  - The `foreign_commands` warning reads 「不是告警表或行无法解析」.
  - `_SECTION_DEFAULTS` is removed. `section_command_names` takes the
    parser's own declared generic names (`generic_names`) and only applies
    series edits, so the generic chain has one owner and a new vendor or
    section needs no registry entry.
  - `test_lan125_regression` records the names a parser reads at runtime
    (in addition to the literal `_text(outputs, "...")` scan), so a
    candidate chain that reads a variable name is still checked against
    the vendor command table.
- **Replay (round 3)**: read-only re-parse of stored 2026-10-22 H3C
  `display alarm` text, no writes. S9810 stops counting the header row
  (`active_count` 2 → 1) and `max_severity` null → `ERROR`. The
  `power_fault` finding is the same, so scoring is unchanged. The other seven
  H3C devices are unchanged; the five rejecting S5120 / S5130S stay
  unevaluated.
- **Replay**: Temp root `temp/lan149-replay` only. Stored 2026-10-22 still
  shows the same six `command_failed` rows. A separate temp simulation of the
  verified temperature text clears only that USG warning. Production hashes
  were unchanged.
- **Tests (through round 3)**: `pytest tests` 668 passed, 0 failed, 0 skipped,
  29 subtests, exit 0. `pyright src tests` 0 errors.
- **Review round 4 (PR #90)**: Merge commit `a16cd28` brings `origin/main`
  `8ac01d4` (LAN-150 / PR #92 and LAN-151) onto this branch. Doc conflicts
  kept both the merged
  CI records and the LAN-149 notes. Workflow files were not rewritten.
  A rejected `alarm` candidate plus a fallback that runs and returns
  non-table text now shares one `command_failed` hint. The hint names the
  execution failure and the successful invalid output, and does not say
  every command failed. Invalid text stays in `foreign_commands` and out of
  `inputs.alarms`. All-failed, all-invalid, a valid fallback table, and a
  valid zero keep their previous wording. `docs/reporting.md` states the
  single-hint rule.
- **Tests (round 4)**: `pytest tests` 668 passed, 0 failed, 0 skipped,
  29 subtests, exit 0. `pyright src tests` 0 errors.
- **Review round 5 (PR #90)**: A punctuation-suffixed alarm header (`Info:`,
  `Info.`) matched the header regex and raised `ValueError` from
  `tokens.index("info")`, failing the whole standard parse. Those tokens are
  not a header. The alarm text stays unevaluated and stack, environment, and
  clock still parse. A wrapped Info line is an alarm only when the fields
  before `Level` are the chassis id (digits) or slot/CPU index (digits or
  `-`) named by that header. `port link error on board 3` and
  `link error detected at 08:00` do not increase `active_count` or
  `max_severity`. Real three-column, four-column, and multi-chassis rows,
  including the saved S10506 fixtures, keep their levels. The five rejecting
  H3C devices stay unevaluated. No Basic command, P0–P3, threshold,
  deduction, Task Scheduler, workflow, or production data change.
- **Tests (round 5)**: `pytest tests` 671 passed, 0 failed, 0 skipped,
  36 subtests, exit 0. `pyright src tests` 0 errors.
- **Review round 6 (PR #90)**: Removed the synthetic multi-chassis sample
  `tests/fixtures/h3c_s10506_standard/alarm_chassis.txt`. The fixture is the
  sanitized 2026-10-22 S9810 `display alarm` capture at
  `tests/fixtures/h3c_s9810_standard/alarm.txt`: the header is not an alarm
  row, the only data row is `Chassis 2 power 4 is faulty.`, and
  `max_severity` is `ERROR`. No invented alarm row was added.
  `_split_failed_empty` is the shared failed/empty classification for
  `_uncovered_section_message` and `_alarm_section_warning`. `_error_detail`
  is the shared error clip. `tried` names are already in the command meta.
  Warning text is unchanged, and a mixed chain still emits one
  `command_failed` hint. The USG9560 `V500R001C60SPC500` gate and the round 5
  parser checks stay. The five rejecting H3C devices stay unevaluated. No
  Basic command, P0–P3, threshold, deduction, Task Scheduler, or production
  data change.
- **Tests (round 6)**: `pytest tests` 671 passed, 0 failed, 0 skipped,
  36 subtests, exit 0. `pyright src tests` 0 errors.
- **Review round 7 (PR #90)**: A series `replaces` edit applies only when the
  existing command's `section` is the profile's section. A missing target, or
  a target in another section, leaves the command table unchanged and does
  not append, so another section's command and its unevaluated warning stay.
  `verified_software` is the selection gate: a blank token, missing identity,
  or any other release keeps the generic command and does not clear an
  unevaluated temperature warning. The unreachable
  `_warn_foreign_alarm_text` helper is removed. The single `command_failed`
  hint for foreign alarm text still comes from `_alarm_section_warning`.
  `parse_h3c_standard` no longer imports `aion.profiles`. The H3C plugin
  passes the series-edited alarm names. No Basic command, P0–P3, threshold,
  deduction, Task Scheduler, or production data change. The five rejecting
  H3C devices stay unevaluated.
- **Tests (round 7)**: `pytest tests` 677 passed, 0 failed, 0 skipped,
  36 subtests, exit 0. `pyright src tests` 0 errors.
- **Review round 8 (PR #90)**: A `replaces` edit whose new logical name
  already belongs to another command leaves the command table unchanged.
  `section_command_names` applies the same profiles collect applies, so the
  parser chain rejects that collision too.
  A rename applies only for H3C alarms, the section whose parser recomputes
  names through `section_command_names`. Other sections may change the CLI
  string and must keep the logical name. A command declared for exactly one
  parser section carries that section tag; a command declared for several
  sections stays untagged. `docs/reporting.md` keeps `foreign_commands` and
  the single merged `command_failed` hint and points at `docs/profiles.md`
  for series selection and H3C alarm layout.
  H3C `_ALARM_INPUTS` keeps only `logs`. The generic alarm chain is
  `H3C_ALARM_CANDIDATES` alone.
  `tests/fixtures/huawei_usg9560_standard/temperature.txt` is the stored
  2026-10-22 `display temperature` capture (61 NORMAL sensors, abnormal 0).
  The previous fixture was a trimmed excerpt and its E3MB row did not match
  a stored row. The USG9560 `V500R001C60SPC500` gate and the five rejecting
  H3C devices stay unevaluated. No Basic command, P0–P3, threshold,
  deduction, Task Scheduler, or production data change.
- **Tests (round 8)**: `pytest tests` 682 passed, 0 failed, 0 skipped,
  40 subtests, exit 0. `pyright src tests` 0 errors.
- **Review round 9 (PR #90)**: H3C alarms record `alarm_outcome`. `rows` and
  `empty` (explicit no-alarm text, or a recognized header with no data rows)
  are a valid result. `unevaluated` keeps one `command_failed` hint when the
  only successes are blank, including a rejected primary plus a blank
  fallback. Huawei and DPtech do not set the field, so a blank Huawei
  `alarm_active` success stays silent. The rename allow-list is
  `h3c_plumbed_inputs()` (alarms only), read by the H3C plugin.
  `RENAME_PLUMBED_SECTIONS` is removed. A section the parser does not read
  raises when commands are selected, so the generic command is not replaced.
  `verified_software` still gates USG9560: another release, a missing
  identity, or an unreadable identity keeps `display temperature all`.
  `tests/fixtures/huawei_usg9560_standard/temperature.txt` is the full
  2026-10-22 14:11:27 `display temperature` probe (git blob: 120 LF lines,
  61 NORMAL sensors), not an excerpt. The five rejecting H3C devices stay
  unevaluated. No Basic command, P0–P3, threshold, deduction, Task
  Scheduler, or production data change.
- **Tests (round 9)**: `pytest tests` 686 passed, 0 failed, 0 skipped,
  40 subtests, exit 0. `pyright src tests` 0 errors.
- **Final verification (PR #90)**: The temperature provenance test compares
  newline-normalized text. The git blob is 120 LF lines; a checkout may
  rewrite those endings, and the test does not require raw CRLF bytes.
  `docs/profiles.md` says the same. No command-selection or parser change.
  No Basic command, P0–P3, threshold, deduction, Task Scheduler, or
  production data change.
- **Tests (final verification)**: `pytest tests` 686 passed, 0 failed,
  0 skipped, 40 subtests, exit 0. `pyright src tests` 0 errors.

### LAN-148: Parse USG9560 and AC6005 standard environment tables (2026-10-21)

- **Scope**: `src/aion/parsers/huawei_standard.py` (power, fan, and temperature
  row parsers, and temperature source / `inputs` selection). Fixtures:
  `tests/fixtures/huawei_usg9560_standard/`, `huawei_ac6005_standard/`. Tests:
  `tests/test_lan148_regression.py`. `docs/reporting.md` states that `health`
  is a temperature read only when it contains temperature rows. No command
  table, P0–P3, threshold, deduction, inventory, wrapper, or Task Scheduler
  change. No device SSH, no `--all`, and no write to production `raw/`
  `data/` `reports/` `backups/` `logs/` or SQLite. Does not close LAN-121.
  Merged on main as `38208d9`.
- **Before**: Those layouts parsed as count 0 with `source` set, so the report
  showed `environment_unparsed`. USG `display health` is a CPU/memory table
  and was still recorded as temperature `source: health`. The composite
  `Abnormal(0)/Normal(2)` was not an item. AC `NORMAL 58 0 35` was not split
  into status, upper, lower, and current.
- **After**: USG power is 2 items (`16` and `17`, online `Yes`, mode `DC`,
  state column `Normal`, `composite` `Abnormal(0)/Normal(2)`). That composite
  is not `state`, so it is not `env_power_fault`. USG fans are slots 18 and
  19, each `Yes` at `50%`, mode `AUTO`, `state` null. USG temperature `source`
  is null and `inputs.temperature` is `["temperature"]` only. A failed
  `temperature` command therefore emits `command_failed` and does not look
  healthy. AC temperature is one `TEMP` row, status `NORMAL`, upper 58, lower
  0, current 35, `abnormal` 0, `max_c` 35. AC power is `PWRI` / `Yes` / `AC` /
  `Normal`. AC fan is `Slot 0` / `FAN0` / `Normal`. A `health` text that does
  contain temperature rows still falls back with `source: health`. S12700 and
  S5720 fixtures are unchanged. Unrecognized fan text still warns.
- **Replay**: Temp root `temp/lan148-replay` only, from stored 2026-10-20
  standard text for these two layouts. No collector, report, or registration
  run. Production raw, `environment.json`, `reports/2026-10-20/analysis.json`,
  and `data/cockpit.sqlite` SHA-256 values were unchanged.
- **Tests**: `pytest tests` 632 passed, 0 failed, 0 skipped, 21 subtests, exit 0.
  `pyright src tests` 0 errors.
- **Review fix (round 1, docs only)**: `droid-wiki/systems/parsers/index.md`
  marks the Huawei temperature fallback as conditional in the mermaid graph,
  the declared-inputs table, and the fallback paragraph: `temperature` is
  preferred whenever it is non-blank, and `health` is used only when it parses
  to at least one temperature row. The generic fallback sentence no longer
  implies that every fallback is chosen from primary blankness alone.
  `droid-wiki/primitives/profiles.md` and `docs/profiles.md` now say the parser
  prefers the primary instead of "picks whichever returned usable text", and
  the `health` row of the Huawei command table marks it as the temperature
  fallback (only when the output holds temperature rows). The LAN-125 decision
  line in `PROGRESS.md` cross-references the LAN-148 refinement. No parser,
  command table, risk, threshold, or deduction change. `pytest tests` 632
  passed, 21 subtests, exit 0; `pyright src tests` 0 errors.

### Wiki: Refresh Pages, Add Recovery Page, Remove Video (2026-10-21)

- **Scope**: User-requested housekeeping, no Linear ticket. `droid-wiki/` only, plus this record
  and the LAN-147 status line in `PROGRESS.md`. No `aion` runtime code change; no profile,
  command-table, threshold, or scheduling change. No collection, no device SSH, no Task
  Scheduler edit, and no write to production data.
- **Wiki update**: pages refreshed to the merged state of main (`d007dd5`): new
  `systems/recovery.md` page, refreshed statistics in `by-the-numbers.md`, coverage of the two
  GitHub Droid workflows and the pipeline lock, stale `.cursorignore`/`.vscode` references
  removed, and the two remaining ticket citations stripped. `.wiki-meta.json` page order
  updated (59 pages).
- **Video removal**: the committed `droid-wiki/video/` files (`overview.mp4`, poster, two
  caption tracks) were deleted, and the local gitignored `.factory/video/` build workspace
  (about 1.3 GB) was removed. The overview video is postponed to project wrap-up.
- **Registration correction**: LAN-147 was recorded as "this branch, not merged" although its
  squash merge is on origin/main as `d007dd5` (PR #87); `PROGRESS.md` and this entry now say
  merged. LAN-121 stays open.

### LAN-147: Parse remaining H3C standard environment tables (2026-10-20)

- **Scope**: `src/aion/parsers/h3c_standard.py` (`_parse_powerid_table`,
  `_parse_fan_trays`, `_parse_temperature`, and the power/fan fallbacks that
  call them). Fixtures: `tests/fixtures/h3c_s9810_standard/`,
  `h3c_s5120ei_standard/environment.txt`, `h3c_s5120si_standard/environment.txt`,
  `h3c_s5130s_standard/power.txt`. Tests: `tests/test_lan147_regression.py`.
  No command table, P0–P3, threshold, deduction, inventory, wrapper, or Task
  Scheduler change. No device SSH, no `--all`, and no write to production
  `raw/` `data/` `reports/` `backups/` `logs/` or SQLite. Does not close
  LAN-121. Merged on main as `d007dd5` (PR #87).
- **Before**: Those layouts parsed as count 0 with `source` set, so the report
  showed `environment_unparsed`. S9810 Chassis 2 PowerID 4 `Fault` never became
  a power item. The existing `display alarm` row still produced
  `alarm_power_fault`. S5120-EI fan `State : Fault` was already `env_fan_fault`.
  S5120-EI temperature `59` against upper `55` was not an item, so it was
  unevaluated rather than normal.
- **After**: S9810 power is 8 items, one `2/PWR4` `Fault`. Fan-tray output is
  4 trays and 24 speed rows, all `Normal`. Chassis temperature is 41 items
  (`1 / 1 / hotspot 1` = 28°C, warning limit 80; `1 / 10 / hotspot 2` = 48°C).
  S5120-EI `37` stays `Normal`; `59` with upper `55` is `AboveUpper` and
  `abnormal` stays 0, so no new `temperature_abnormal` P2. S5120-SI hotspot
  rows keep slot 1 and warning limit 105 (`45` and `60`, both `Normal`).
  S5130S power is two `Normal` / `AC` rows. A parsed alarm sample still yields
  only `alarm_power_fault` (P1, deduction 8); `env_power_fault` stays deduped.
  S5120-EI `env_fan_fault` stays P1. Unrecognized text in another section still
  warns. S10506 rows do not shift into the chassis columns.
- **Replay**: Temp root `temp/lan147-replay` only, from stored 2026-10-20 raw.
  No collector, report, or registration run. Production raw, `environment.json`,
  `reports/2026-10-20/analysis.json`, and `data/cockpit.sqlite` SHA-256 values
  were unchanged.
- **Tests**: `pytest tests` 620 passed, 0 failed, 0 skipped, 21 subtests, exit 0.
  `pyright src tests` 0 errors.

### LAN-146: State each port's own Down count (2026-10-20)

- **Scope**: `alarm_text.brief_problem`, `risk_engine` port-down rows, and
  `day_trends` port-down entries. Docs: `docs/reporting.md` and the analysis
  wiki notes. Tests: `tests/test_lan146_regression.py`. No parser, profile,
  threshold, deduction, inventory, wrapper, or Task Scheduler change. No device
  SSH, no `--all`, and no write to production `raw/` `data/` `reports/`
  `backups/` `logs/` or SQLite. Does not close LAN-121. Merged on main as
  `5396e60` (PR #86).
- **Misread**: After `collapse_port_repeats`, `brief_problem` kept `items[0].title`.
  That title already said the first port's 「当日 N 次」, then the sentence listed
  the other ports. `day_trends._entry` copied that group sentence onto every
  port row. Stored 2026-10-20 `analysis.json` shows it: dev-20 says 「当日 6 次」
  while the five ports sum to 30 (max 18); dev-08 says 「当日 2 次」 while the
  six ports sum to 36 (max 18). Deduction on each row was already 3.
- **Fix**: A multi-port Down sentence states the port count and the summed event
  count, then up to four `name×count` labels in first-seen order. One port still
  says 「当日 N 次 up/down」 when N > 1. The risk row gains `port_repeats`.
  `repeat_count` remains the max and `sample_count` remains the sum. A trend row
  for `alarm_port_down` uses that port's own count. Without a per-port count, a
  multi-port sentence is not copied; the row says 「次数见明细」. A one-port
  legacy sentence that names no other port is unchanged.
- **Replay**: Temp root `temp/lan146-replay` only, from the stored 2026-10-20
  dev-08 and dev-20 logs plus the stored 2026-10-19 analysis. Production
  `reports/2026-10-20/analysis.json`, `reports/2026-10-19/analysis.json`, and
  `data/cockpit.sqlite` SHA-256 values were unchanged. Replay sentences:
  dev-20 「5 个端口共 30 次：…29×6、…45×2、…40×18、…43×2 等」; dev-08 「6 个端口共
  36 次：…40×2、…29×18、…42×2、…41×2 等」. Each trend row names one port and that
  port's count, including …38×2 and …30×10. Both rows stay P2, deduction 3.
- **Tests**: `pytest tests` 602 passed, 0 failed, 0 skipped, 21 subtests, exit 0.
  `pyright src tests` 0 errors.

### LAN-144: Stop false DPtech backup diffs and H3C legend counts (2026-10-19)

- **Scope**: `backup_continuity.py`, `h3c_basic.py`, `tests/test_lan144_regression.py`,
  and this review note. No new dependency. No basic-profile command. No P0–P3 or
  deduction change. No Task Scheduler edit. No recovery-coordinator deploy.
  No `--all`, no device SSH, and no write to production `raw/` `data/` `reports/`
  `backups/` `logs/`. Merged on main as `d9f8610` (PR #80). Does not close LAN-121. Related to LAN-121.
  Open PR #59 is not modified.
- **Backup compare**: A DPtech `%@%@` ciphertext is one token and is re-encoded on
  each `show running-config`. A weekday inside that token was stripped first, and
  the `$digit$` rule then replaced only an inner slice, so two encodings did not
  compare equal. The whole token is now `<CIPHER>` before the timestamp pass and
  before that rule. `Building configuration...` and `Current configuration:`
  are preamble and are dropped. Lone `!` lines were already dropped. A real
  added command is still `changed`. Health score and `backup_missing` deductions
  stay as documented in `docs/reporting.md`. A one-space indent difference that
  is already in the stored 2026-10-18 versus 2026-10-19 `.cfg` bytes is left
  as `changed`; stripping indent is not part of this fix.
- **H3C brief**: After the first `Interface` header, the bridge-mode legend
  (`Brief information...`, `Link: ADM - ...`, Speed/Duplex/Type) was counted as
  rows, and `Link:` became a false `admin_down`. Those lines are skipped. A real
  `ADM` link row is unchanged.
- **Review**: `docs/archive/bug-report-2026-10-19.md`. Baseline before the fix:
  `pytest tests` 596 passed, 21 subtests, exit 0; `pyright src tests` 0 errors.
- **Tests**: `tests/test_lan144_regression.py` calls `parse_h3c_basic` and
  `analyze_day(load_day(...))`. `pytest tests`: 599 passed, 21 subtests, exit 0.
  `pyright src tests`: 0 errors.

### LAN-143: Correct Missed-Window and Recovery Ops Notes (2026-10-19)

- **Scope**: Documentation only. No Python, PowerShell, tests, config templates, `.gitignore`,
  or other runtime files. No Task Scheduler edit. `config/recovery.yaml` was not created.
  No collection, no device SSH, no network probe, and no rewrite of production
  `raw/` `data/` `reports/` `backups/` `logs/` or SQLite. Not a deploy approval.
  Does not close LAN-121. Does not authorize a recovery-task registration, a scheduler edit,
  a manual recollection, or a 2026-10-15 backfill.
- **Merge facts**: On current `main`, LAN-130 is squash `78b48d7` (PR #62), LAN-131 is squash
  `727fc05` (PR #64), and LAN-132 is squash `ad25ff4` (PR #66). `PROGRESS.md` had still called
  LAN-130 In Review / not Done and LAN-132 READY_FOR_REVIEW / not merged. Those status lines
  now say Done and cite those commits. LAN-131's Done line was already correct.
- **StartWhenAvailable**: The four daily runbooks no longer say a missed window is caught up
  after boot, and no longer say the four tasks start together in the same second after a wake.
  The flag is not safe serial recovery and does not promise dependency order. Recorded facts:
  on 2026-10-15, standard, report, and registration had no wrapper log and
  `NumberOfMissedRuns` stayed 1 at 16:46 and at 2026-10-16 00:23; the operational log was
  disabled, so no event states an engine reason. Same-second starts on 2026-09-25,
  2026-09-26, and 2026-10-08 are the overlap record and predate the pipeline lock.
  A lock conflict now exits 3 and skips the stage. That skip is not a queue.
- **Recovery status**: LAN-130 code is on main and is not registered. The 2026-10-19 LAN-142
  preflight stays `READY_FOR_OPERATOR_DECISION`. No safe office-network anchor was recommended.
  Host, port, timeout, and fallback are not approved. `config/recovery.yaml` is absent.
  LAN-121 is not finally accepted. `docs/ops-windows-recovery.md`, `docs/conventions.md`,
  the five Windows schedule notes, and the wiki pages that still said the wrappers had no lock
  use this same wording.
- **Not claimed**: That Task Scheduler skipped the 2026-10-15 stages because the triggers have
  an empty `EndBoundary`. The Microsoft remark and the task XML are consistent with that
  reading. The operational log does not say it.

### LAN-132: Judge the Pager and the Prompt on the Visible Screen (2026-10-18)

- **Scope**: SSH read loop only (`src/aion/ssh/client.py`). No change to `config_command_timeout`,
  `max_more_pages`, command tables, inventory, daily wrappers, or Task Scheduler. No hostname,
  address, or device branch. No production `--all`, no device SSH, and no production artifact
  change. Does not close LAN-121. Synthetic tests do not prove the live device.
- **Misread**: The raw tail can still hold a More token about 595 bytes before the end: 24
  backspaces, 24 spaces, 24 backspaces, then the prompt padded to the 200-column PTY.
  `_paging_more_span` scans only the last 512 raw bytes, so it does not send a space.
  `_looks_like_prompt` used to read that raw line, still saw the More text, and rejected the
  prompt. The read then hit the idle timeout. Deleting the backspace characters leaves the More
  text in place. Widening the 512 window does not apply the overwrite.
- **Fix**: `_terminal_visible` applies backspace, DEL, CR, and CSI cursor motion. The pager check
  and the prompt check share that screen, cached until the buffer changes or an active pager is
  consumed. An erased marker is not active and does not get a space. A marker that is still
  visible at the tail still gets one space. Queued bytes are read before the decision. An
  erase-only read still returns the raw buffer. `_clean_output` renders the same screen, then
  drops a trailing prompt. Whitespace-only lines after a redrawn prompt do not keep that prompt
  in the command text.
- **Review round 1 (PR #66)**: The ready-chunk drain re-checks the idle deadline on every chunk
  and before the prompt decision, so control-only echoes that keep the channel ready cannot run
  past the idle timeout. Each new chunk is applied to the existing screen once. A quiet poll
  reuses the cached tail. A full render in the read loop is limited to removing an active pager.
- **Tests**: `pytest tests` — 596 passed, 0 failed, 0 skipped, 21 subtests passed.
  `tests/test_lan132_pager.py` — 14 passed, 6 subtests passed (erased 595-byte trailer finishes
  with no space; a visible More still pages; several pages finish; a long body and a slow-growing
  body wait for the real prompt; a control-only flood still idle-times out; many slow chunks feed
  only the new text). `tests/test_ssh_client.py` passed in the same run.
  pyright `src tests`: 0 errors.

### LAN-131: Isolate the Wrapper Lock Regression from the Production Tree (2026-10-18)

- **Scope**: Test isolation only. The four daily wrappers, `_pipeline_lock.ps1`, exit 3 / 4,
  and stage order are unchanged. No Task Scheduler edit, no `config/recovery.yaml`, no collection,
  no SSH, and no recovery deployment. LAN-121 stays open. The coordinator stays undeployed.
  dev-05 is untouched.
- **Before**: `TestWrappers.test_held_pipeline_lock_skips_wrapper_before_python_stage` launched
  source-tree `scripts/run_basic_all.ps1` with cwd at the source root, held source-tree
  `temp/recovery/pipeline.lock`, and set `AION_DATA_ROOT` to a temp directory. The skip writer
  uses the script parent as the repo root, so `temp/recovery/pipeline-skips.log` was appended in
  the source tree. The stage log went to the temp `AION_DATA_ROOT`.
- **After**: The test copies `run_basic_all.ps1` and `_pipeline_lock.ps1` into a temp repo outside
  the source tree and launches that copy. It holds `<temp>/temp/recovery/pipeline.lock`, leaves
  `AION_DATA_ROOT` unset, and requires exit 3 with `pipeline_busy`, no `start` marker, and no
  collector stage. `<temp>/temp/recovery/pipeline-skips.log` and `<temp>/logs/basic-all-<day>.log`
  must resolve inside the temp root and outside the source repo. The production lock expression
  remains `Join-Path $RepoRoot "temp\recovery\pipeline.lock"` with no new wrapper parameter.
- **Evidence**: Source `temp/recovery/pipeline-skips.log` SHA-256 stayed
  `306f64ad36b997cf5996cca69b85a2cd8904312de8fe818638a68912a53b3b10` (729 bytes) across the
  isolated test, `tests/test_lan130_recovery.py`, and full `pytest tests`. Today's four stage logs,
  `temp/recovery/pipeline.lock`, and `data/cockpit.sqlite`
  (`10f5a57bdbc673c51a309ea1a9987669a0118ab1e42905d8020b32f64470a51f`) were unchanged.
  `config/recovery.yaml` is still absent. `raw/` `data/` `reports/` `backups/` `logs/` `temp/`
  file counts and byte sizes were unchanged.
- **Tests**: `pytest tests` — 582 passed, 0 failed, 0 deselected, 15 subtests passed.
  `tests/test_lan130_recovery.py` — 43 passed, 7 subtests passed. pyright `src tests`: 0 errors.
- **Other tests**: No other test executes a source-tree `run_*.ps1`. Static reads of wrapper text,
  `recovery_check.py` usage rejects, and `_print_data_root.py` stay as they were.

### LAN-130: Fail-Closed Serial Recovery Coordinator (2026-10-16)

- **Scope**: Implementation, contract tests, and ops notes for independent review. Not deployed.
  No Task Scheduler registration or edit. No production `raw/` `data/` `reports/` `backups/` change.
  No historical backfill. Not `READY_FOR_PRODUCTION`. Does not close LAN-121 and does not patch dev-05.
- **Locks**: Program-root `temp/recovery/pipeline.lock` is an inheritable exclusive file handle shared by
  `run_basic_all.ps1`, `run_standard_all.ps1`, `run_report_daily.ps1`, `run_registration_daily.ps1`,
  and the coordinator while a stage runs. `temp/recovery/coordinator.lock` is a separate singleton.
  A conflict exits 3 with `skip=lock` before the normal `start` line and before stage Python.
  Exit 4 is fail-closed. A PID note is not consulted. There is no timed lock steal.
  The coordinator runs stage scripts in-process and does not call the wrappers.
- **State machine**: Each check re-reads the collector-local today. Stages stay at 02:30 / 03:30 / 04:00 / 04:15.
  Exit 1 with a consistent full summary (including 21/22) is complete and is not collected again.
  An open start, a second collection start, meta without summary, or a summary/log contradiction does not
  auto-run a full collect. Report and registration may be repaired once. A date change between stages stops.
  Stage commands do not pass a historical date or an all-days switch. `--watch` defaults to 300 seconds and 72 checks.
- **Probe**: `config/recovery.example.yaml` is unapproved and empty. `config/recovery.yaml` is gitignored.
  Missing or unapproved rules refuse every stage start and do not call the probe. No office address is committed.
- **Docs**: `docs/ops-windows-recovery.md` records the two locks, exit 0 / 1 / 3 / 4, the state machine,
  why collection is not auto-rerun, and the deploy and rollback steps that still need an operator.
  Short pointers are in `docs/conventions.md` and the four daily schedule docs. Task times are unchanged.
- **Tests**: 564 tests pass (25 in `tests/test_lan130_recovery.py`). pyright `src tests`: 0 errors.
- **Still needs the operator**: which host and port to probe, and whether a fallback target is allowed;
  registering one interactive logon task for the same user (`IgnoreNew`, bounded watch inside the script,
  no four-task catch-up, no `EndBoundary`); rollback by unregistering that task if it was ever registered
  and removing the lock calls. Do not delete the 2026-10-15 basic artifacts.

### LAN-130 Review Round 1: Watch Budget Exhaustion and Stage Output Logs (2026-10-17)

- **Scope**: Fixes the two REQUEST_CHANGES items from the independent review of PR #62, plus their fake-clock
  and fake-runner tests. Still PR-only and not deployed; no Task Scheduler, SSH, probe, or production-data change.
- **Fixed (P1 — `run_watch` budget exhaustion)**: an exhausted check budget with pending stages no longer
  returns exit 0. The default budget is 72 checks x 300 s, covering a 00:00 start through the 04:15
  registration with lock-retry margin. The last budget check never sleeps toward a target and then exits;
  every sleep is followed by a state re-read. Lock-exhaustion stays exit 3 `retries_exhausted` (retryable);
  any other pending work at exhaustion is exit 4 `checks_exhausted` with `pending_until` logged. A watch
  that runs zero checks also fails closed. The midnight stop (`date_changed`) is unchanged.
- **Fixed (P2 — recovery stage output persistence)**: coordinator-run stages persist stdout/stderr per stage
  in `logs/recovery-{stage}-{day}.log` (`recovery begin stage=... day=...` line, both streams, then a
  `recovery end stage=... exit=N` line), separate from the wrapper marker log the state machine parses, so
  raw stage output cannot be misread as extra `start` records. The coordinator log links the two with
  `stage_output stage=... file=...` alongside the existing start/exit/stop records. An unopenable output log
  stops before the run (`stage_log_open_error`, exit 4, no `start` marker, stage stays not_started);
  post-run log write failures record `stage_log_error` without swallowing exceptions or rewriting exit codes,
  and stage completion is still judged from artifacts, so a log problem never fakes completion.
- **Docs**: `docs/ops-windows-recovery.md` — the 72-check watch bounds, `checks_exhausted` /
  `retries_exhausted` exhaustion semantics, exit-4 reasons, and the new recovery stage output log section.
- **Tests**: 574 tests pass (35 in `tests/test_lan130_recovery.py`, +10 for P1/P2: early 00:05 start
  traversing all four stage times, complete-day no-op watch, wait-exhaustion non-success, last-check
  boundary without a trailing sleep, sleep-to-target followed by a real check, lock-exhaustion retryable,
  midnight stop during a lock sleep, stdout/stderr persistence and marker-log separation, unopenable output
  log stop, runner-error exit/output recording). pyright `src tests`: 0 errors.

### LAN-130 Review Round 2: Live Open Start, Unreadable Logs, Midnight Re-check (2026-10-17)

- **Scope**: Fixes the three REQUEST_CHANGES items from the second independent review of PR #62
  (head `1ff8063`). Still PR-only and not deployed; no Task Scheduler, SSH, probe, or production-data
  change. No historical backfill. Not `READY_FOR_PRODUCTION`.
- **Fixed (P1 — live open start)**: an open `start` in a stage marker log is no longer judged as a
  permanent ambiguity before the pipeline lock is checked. When the lock is held by another process
  the stage is live, so the coordinator returns retryable exit 3 `stage_running` (a `skip=lock` line
  before any marker in both the stage log and the recovery log; a watch sleeps an interval and
  re-reads). When the lock is free the same open start is an orphaned crash and stays fail-closed
  exit 4 `start_without_exit`.
- **Fixed (P1 — unreadable stage logs)**: `parse_wrapper_log()` now reports a distinct read-error
  state (`LogParse.error`) when a log exists but `read_text` fails (exclusive handle, permissions, or
  broken encoding). Collection, report, and registration all classify that as ambiguous
  `log_unreadable` instead of an empty log, so a self-consistent stale summary can no longer make an
  unread stage look complete and let the day advance to report/registration.
- **Fixed (P2 — midnight re-check)**: after taking the pipeline lock and before writing the `start`
  line or invoking the runner, `_execute_stage()` re-validates the frozen business day. A probe or
  lock window that crosses local midnight stops with `date_changed` and no runner call, no start
  marker, and no stage output log.
- **Docs**: `docs/ops-windows-recovery.md` — exit-3 `stage_running` semantics, `log_unreadable`
  ambiguity for all three artifact kinds, and the post-lock date re-validation.
- **Tests**: 582 tests pass (43 in `tests/test_lan130_recovery.py`, +8: live open start is
  retryable; a watch waits out a live wrapper then finishes standard/report/registration without
  re-collecting the complete basic batch; parse read-error state; unreadable collection/report/
  registration logs ambiguous despite current artifacts; coordinator stops on an unreadable log;
  probe crossing midnight stops before the stage runs). pyright `src tests`: 0 errors.

### Repo Cleanup: Placeholder Dirs, Dead Script, Wiki Ticket Refs (2026-10-16)

- **Scope**: User-approved housekeeping, no Linear ticket. No `aion` runtime code change; one
  unreferenced script removed and 33 wiki pages plus `.wiki-meta.json` hand-curated.
- **Removed from the repo**: empty placeholder dirs `dashboard/` and `topology/` (only a `.gitkeep`
  each; zero references in code, tests, or docs; `docs/conventions.md` never listed them), and
  `scripts/cloud-agent-install.sh` (zero references anywhere; Linux `.venv/bin/` paths that do not
  exist on this Windows deployment; leftover of the abandoned platform-server design).
- **Wiki curation (`droid-wiki/`)**: the wiki is architecture-focused now. Deleted `lore.md`
  (the 105-line ticket chronicle) and synced `.wiki-meta.json` to 58 pages. Stripped every
  specific `LAN-NNN` / `PR #NN` citation (~150 across 25 pages), rewriting sentences so behavior
  statements stand on their own; commit-subject examples keep a generic `LAN-NNN` placeholder.
  `background/design-decisions.md` Record cells now cite durable docs only. Removed stale rows
  for deleted items (`.vscode/settings.json`, `topology/`, `dashboard/`, `cloud-agent-install.sh`);
  `how-to-contribute/tooling.md` states the post-cleanup tooling (`pyrightconfig.json` is the only
  type-analysis config; no `.vscode/` or `.devin/`).
- **Validation**: `rg 'LAN-\d+|PR #\d+'` and `rg -i lore` return nothing under `droid-wiki/`;
  `.wiki-meta.json` is consistent (pageCount 58 equals pageOrder length). No tests run because
  no `aion` code changed.

### Agent Tooling Cleanup: Remove Devin and VS Code Config (2026-10-16)

- **Scope**: User-approved housekeeping, no Linear ticket. Factory Droid is the primary tool;
  no runtime code, profile, report, or task change.
- **Removed**: `.devin/config.json` (Devin permission rules; Factory never reads it) and the whole
  `.vscode/` folder (`settings.json`, `extensions.json` were tracked; local-only `keybindings.json`
  and `settings.example.json` went with it). The Devin-era pylance-unwanted rationale no longer
  applies. The repo now keeps no shared IDE config; type analysis stays on root `pyrightconfig.json`
  and the interpreter is the program-root `.venv`.
- **`.gitignore`**: `.vscode/` and `.devin/` are now fully ignored (recreated local editor config
  stays out of Git) and `.pytest_cache/` was added (previously only in `.markdownlintignore`).
- **`docs/conventions.md`**: Section 4 rewritten for the Factory era. The ignore-responsibility table
  no longer describes the deleted `.cursorignore` / `.cursorindexingignore`; durable rules kept
  (`资料库/**/*.md` stays readable, `config/license.json` local-only).
- **Kept**: `.agents/skills/verify-cockpit/` (Droid compatibility path, loads in current sessions),
  `.markdownlint.json` / `.pymarkdown.json` / `.markdownlintignore` (lint tooling),
  `pyrightconfig.json` (editor-agnostic). Generated `droid-wiki/` pages still mention `.vscode` /
  `.devin`; regenerate the wiki to refresh them.

### Scripts: Fix Frontmatter False Positive in Markdown Line-Length Check (2026-10-16)

- **Scope**: Repo housekeeping, no Linear ticket. One lint helper script plus its regression tests;
  no runtime code, profile, report, or task change.
- **Bug**: `scripts/check_markdown_line_length.py` treated any `---` line as a YAML frontmatter
  delimiter, so a leading horizontal rule (the section separators in `CHANGELOG.md` / `PROGRESS.md`)
  opened a fake frontmatter block and every line up to the next `---` was skipped unchecked.
- **Fix**: `_frontmatter_end` requires frontmatter to open with `---` on line 1 and close with a
  matching `---`; any other `---` is a horizontal rule and the body around it is checked.
  Code-block and table exemptions are unchanged.
- **Effect**: Over the lint paths the checker now reports 308 over-limit lines (was 225): 83 hidden
  violations surfaced, including 67 in `CHANGELOG.md` and 60 in `PROGRESS.md`. Re-wrapping them is
  an optional follow-up; the lint stays a non-blocking gate per `docs/conventions.md`.
- **Tests**: 7 tests in `tests/test_lint_markdown_line_length.py` (horizontal rule, missing close
  delimiter, real frontmatter exemption, code/table exemption, empty file, CLI exit codes).
  pyright 0 errors on both changed files.

### Repo Hygiene: Ignore Factory Droid Generated Workspaces (2026-10-16)

- **Scope**: User-requested repo housekeeping, no Linear ticket. `.gitignore` only; no code, profile,
  report, or task change.
- **Added to `.gitignore`**: `.factory/settings.local.json`, `.factory/artifacts/`, and `.factory/video/`.
  The 2026-10-15 Factory Droid wiki-video pass created a 1.2 GB build workspace under
  `.factory/video/wiki/ai-om-platform/` (Kokoro TTS models ~160 MB, `node_modules/`, `.tts-venv/`,
  per-scene wav files, rendered mp4). Nothing under `.factory/` was ever tracked, so no history
  rewrite was needed.
- **Deliberate scope**: `.factory/` itself is NOT ignored. Per Factory docs it is Droid's project-level
  config home; team-shared `.factory/skills/*/SKILL.md`, `.factory/settings.json`, and
  `.factory/output-styles/` are designed to be committed, while `settings.local.json` (machine-local)
  and generated build workspaces stay local. GitHub's 100 MB per-file limit would reject the 108.8 MB
  `kokoro-v1.1-zh.int8.onnx` regardless.

### LAN-121: dev-05 idle timeout cause, after the 2026-10-16 batch

- **No code or task change**: Read stored `show running-config` partials only. No new SSH session, no scheduled-task edit, no historical re-collection.
- **2026-10-16 natural chain**: basic 02:30:01–02:39:09 exit 1 (21/22, dev-05 only); standard 03:30:01–03:33:22 exit 0 (22/22, including dev-05); report 04:00:01–04:00:03 exit 0; registration 04:15:01–04:15:02 exit 0. Health 18, `CRITICAL`, 13 risk rows, 10 risk devices. dev-05 is P0 `collect_fail` and P1 `backup_missing`. One ed25519 signature exception on dev-03 was followed by a completed command set; the failure list is only dev-05.
- **Cause**: On 2026-10-13, 2026-10-14, and 2026-10-16 the partial ends with the same 595-byte trailer after `--More(CTRL+C break)--`: 24 backspaces, 24 spaces, 24 backspaces, then the angle-bracket prompt padded to the 200-column PTY. `_paging_more_span` looks only at the last 512 bytes, so it does not send a page-continue space. `_looks_like_prompt` rejects the line while the More text remains, because backspaces are applied too late. Applying them makes the prompt check succeed. Forty-eight earlier 24-backspace runs show that previous pages were consumed. The 2026-10-15 success file is cleaned and does not keep the trailer. The 300s idle timeout is this miss. The reader change is LAN-132. This entry stays the field record. LAN-121 stays open.
- **Record**: `docs/archive/LAN-121-phase4-followup-2026-10-16.md` section 10. LAN-121 stays open. Missed-window catch-up is still not claimed fixed.

### LAN-121 Phase 4: isolated HTTP, missed-batch evidence, dev-05 record (2026-10-16)

- **No code or production change**: Did not collect, did not start the four scheduled tasks, did not rebuild production `data/cockpit.sqlite`, and did not edit task definitions. LAN-121 stays open.
- **Cockpit HTTP on a fresh isolate of 2026-10-14**: `serve_cockpit_api.py --root` on `127.0.0.1:8767`, copied sqlite, no index rebuild. Overview, day, history, device detail, the 13 risk rows (`risk_total` 10 devices), and html/xlsx export match `analysis.json`. dev-05 stays `collect_failed` / P0 `collect_fail` plus P1 `backup_missing`. dev-14/dev-15 stay `env_fan_fault`. Forbidden static paths and traversal return 404. Headless Chrome rendered the home, day, and device pages. The numeric health score is the API field and the exported HTML label. Production sqlite hash unchanged.
- **2026-10-15 miss**: Still Basic-only. At 2026-10-16 00:23, Standard, report, and registration still had `NumberOfMissedRuns=1` after the 08:59 logon. The operational log is disabled. A temporary one-shot task with `StartWhenAvailable` did not start and was removed. That test does not reproduce the reboot-then-later-logon case. Proposal only: one serial recovery with predecessor checks. Not applied.
- **dev-05**: 2026-10-13 and 2026-10-14 `show running-config` idle timeouts are kept (about 11.9 KB buffered, 300s). 2026-10-15 succeeded in about 11s. That pass did not assign a cause. The later same-day entry does.
- **Verdict**: CONDITIONAL PASS. Report: `docs/archive/LAN-121-phase4-followup-2026-10-16.md`.

### LAN-121 follow-up: isolated cockpit, missed catch-up, dev-05 record (2026-10-15)

- **No code or production change**: Did not collect, did not start the four scheduled tasks, and did not rebuild production `data/cockpit.sqlite`. LAN-121 stays open.
- **Cockpit on an isolated copy of 2026-10-14**: `run_cockpit_api.ps1` was not used because it rebuilds the production index. The copy was served with `AION_DATA_ROOT` on `127.0.0.1:8766`. Overview, day, history, device detail, the 13 risk rows, and html/xlsx export match `analysis.json`. dev-05 is `collect_failed` / P0 `collect_fail` plus P1 `backup_missing`. dev-14/dev-15 stay `env_fan_fault`. `/raw/` and `/backups/` return 404. Production sqlite hash unchanged.
- **2026-10-15 miss**: At 16:46, Standard, report, and registration still had `NumberOfMissedRuns=1` after the 08:59 interactive logon. The machine was up at 03:30/04:00/04:15 with no interactive session. Daily triggers have no end boundary and no repetition, so `StartWhenAvailable` did not release them. The 2026-09-25, 2026-09-26, and 2026-10-08 same-second starts remain the overlap case (report exit 2, registration rebuilds before data exists). Proposal only: one serial recovery, predecessor guards, no four-task catch-up. Not applied.
- **dev-05**: 2026-10-13 and 2026-10-14 `show running-config` idle timeouts are kept. 2026-10-15 succeeded in 11s. The other six basic commands match across the three days. No separate session log. Root cause not assigned.
- **Report**: `docs/archive/LAN-121-phase3-followup-2026-10-15.md`.

### LAN-121 Phase 3 natural-schedule validation (2026-10-15)

- **Read-only, no code change**: Checked the 2026-10-14 unattended chain on main `8897656`. Basic 02:30 exit 1 (21/22; dev-05 required `show running-config` idle timeout), Standard 03:30 exit 0 (22/22), report 04:00 exit 0, registration 04:15 exit 0. No overlap. Health 18, 13 risk rows, `risk_total` 10 devices. dev-05 is P0 `collect_fail` / display `collect_failed`. dev-14/dev-15 `env_fan_fault` and Huawei Eth-Trunk exclusion still match the raw files. Registration, `day_index`, and the in-process read model match `analysis.json`.
- **2026-10-15 gap**: Basic finished 22/22 at 02:34 before the Windows Update reboots at 02:59 and 03:01. Standard, report, and registration have no log. `StartWhenAvailable` did not catch them up. Not backfilled.
- **Verdict**: CONDITIONAL PASS. Cockpit HTTP was not verified. Missed-window recovery is still not claimed fixed. LAN-121 was not closed. Report: `docs/archive/LAN-121-phase3-2026-10-14.md`.

### LAN-127: Guard Collection CLI Against Historical/Future Dates (2026-10-12)

- **Today-only collection CLI**: `aion.cli.main` accepts `--date` only when it equals local `date.today()`.
  Omitting `--date` keeps the previous default (`day=None`; collect stores local today).
  A past or future date prints an actionable `[error]` and exits 2 before settings, license, inventory, SSH,
  or any `raw/` `data/` `backups/` write.
  Invalid date text stays an argparse usage error. No `--force-date` and no environment-variable bypass.
- **Lower layer unchanged**: `collect_one` / `collect_batch` still take an explicit `day` for tests and temp roots.
  Rebuilding a historical report remains `generate_daily_report.py --date` against data already on disk.
  That path does not open SSH.
- **Docs**: CLI help, `docs/conventions.md`, `docs/reporting.md`, and the basic/standard Windows schedule docs
  state that collection is today-only. Historical report generation is not historical device collection.
- **Tests**: 13 tests in `tests/test_lan127_regression.py`.
  Past and future dates are rejected on both `--device-id` and `--all` (exit 2; collect and SSH are not called).
  An isolated temp root keeps `raw/` `data/` `backups/` byte-identical, including existing meta and summary files.
  Explicit local today and an omitted `--date` still reach collect. 532 tests pass, pyright 0 errors.

### LAN-125: Close Remaining False-Healthy / Fail-Open Paths (2026-10-11)

- **Incomplete-Batch Status Backfill (B1)**: `load_day` now resolves a device's profile status from a readable `meta_<profile>.json` when that profile has no summary (`success is True` → `ok`, otherwise `fail`), so the existing `collect_fail` rule applies. Previously a core device whose standard meta failed during an interrupted batch rendered `outcome=ok` in the report and `healthy` in the cockpit. `inspected[]` gains `basic_status_source` / `standard_status_source` (`summary` / `meta`); the HTML roster marks meta-sourced cells `批次未完成 · meta`. Summary rows still win when the summary exists. `docs/reporting.md` "批次缺 summary" rule updated (replaces the LAN-108 no-backfill rule).
- **`command_failed` Parse Warning (B2)**: Huawei/H3C/DPtech standard parsers write `inputs` (logical command names per section) into `environment.json`, `alarms.json`, and `clock.json`. `load_day` cross-checks `meta_standard.json.commands[]` and emits a visibility-only `command_failed` warning when every attempted input of a section (alarms, logs, power, fans, temperature, NTP) failed. A timed-out or rejected optional command no longer reads as "no alarms" / "no fan info". No deduction.
- **Full Recent-Log Risk Input (B3)**: `filter_recent_lines` returns `RecentLogs` ordered newest first by parsed time. `alarms.json` gains `recent_log_events` (all last-24h lines, cap 200), which `load_day` feeds to the risk engine; `recent_log_sample` stays the first 8 for display. Old JSON falls back to `recent_log_sample`. Fixes H3C (oldest-first logbuffer) keeping only the oldest 8 recent lines and events beyond line 8 being ignored.
- **Huawei Fan State (B4)**: S5720 `display fan` Status column is stored as `fans.items[].state`, so `env_fan_fault` can fire for Huawei. S12700E rows have no status column and keep `state: null`.
- **`inputs` Match Real Reads (review)**: H3C fan `inputs` stay `fan` only. `_parse_environment` does not fall back to `environment` when `fan` is empty (`environment` is the temperature table). Declaring `environment` there would suppress `command_failed` for a failed `display fan` whenever temperature collection succeeded. H3C power (`power` then `power_supply`), Huawei temperature (`temperature` then `health`), and DPtech power/fans (`environment` fallback) already match their parsers. `docs/reporting.md` states that `inputs` may list only commands the section actually reads.
- **Empty Success Does Not Cover a Failed Fallback (review round 2)**: `command_failed` suppression follows the command the parser reads, not any candidate `ok=true`. An ok command with `bytes == 0` falls through; if the fallback then failed, the section was not evaluated and the warning is emitted. A recorded environment `source` still suppresses it (`environment_unparsed` covers sourced-but-unparsed text). Successful empty output stays silent: empty logs, a "There is no … information" notice, and an empty command the parser actually selected. Old meta without `bytes` still treats `ok` as usable. No deduction, no command-table change.
- **Whitespace-Only Success Does Not Cover a Failed Fallback (review round 3)**: Command meta gains `nonblank` (`bool(text.strip())`). `bytes` stays the raw UTF-8 length, so `"  \\r\\n"` is `ok` with `bytes > 0` and `nonblank` false. `load_day` treats that like an empty success: the parser falls through, and a failed fallback emits `command_failed`. Missing `nonblank` keeps the round-2 `bytes` rule and does not reclassify historical meta. Empty logs, whitespace-only output on the command the parser actually reads, and a "There is no … information" notice stay silent. No deduction, no command-table change. `docs/reporting.md` updated.
- **Tests**: 32 tests in `tests/test_lan125_regression.py` (13 on the first commit, 7 in review round 1, 5 in review round 2, 7 in review round 3). Round 1 drives collect → `load_day` and asserts `command_failed`: H3C fan failure still warns when `environment` contains a parseable fan line; H3C power and DPtech fan fallbacks suppress the warning only when the fallback command succeeded and was parsed; both inputs failed still warns. Round 2 covers H3C `power` empty plus failed `power_supply`, the Huawei temperature and DPtech power/fan equivalents, and the silent cases (both commands empty, a no-info notice, a failed primary whose fallback succeeded empty, an empty log buffer). Round 3 covers H3C whitespace `power` plus failed `power_supply` (asserts `command_failed`, `bytes` unchanged, `nonblank` false), the same failure on Huawei temperature and DPtech power/fans, a whitespace primary whose fallback succeeded, whitespace-only selected output staying silent, and legacy meta without `nonblank`. 515 tests pass, pyright 0 errors.
- **Offline replay (2026-10-11)**: Re-parsed ok standard raw into a temp root and regenerated the report on `main` (`5563d8b`) and this branch, including review round 3. No SSH. Production `raw/` `data/` `reports/` `backups/` hashes unchanged. `main` replay matches the on-disk report (health 53, 8 risk rows, 14 `environment_unparsed`). This branch: health 41, 12 risk rows (extra or widened `alarm_port_down` on dev-08/12/20 and one `alarm_optical_rx_low` on dev-07; same severity and deduction per row), plus 5 visibility-only `command_failed` warnings for H3C `display alarm` (dev-14, dev-15, dev-17, dev-18, dev-19). Round 3 adds no further report delta: that day's meta has no `nonblank`, and none of the 229 ok standard commands was whitespace-only (7 were empty). No fan `command_failed`. Basic/standard statuses stay `ok` / source `summary`.
- **Huawei `trapbuffer` Is Its Own Input (review round 4)**: `_parse_alarms` already counts `trapbuffer` lines into `trap_count`, but `_ALARM_INPUTS` omitted that command, so `load_day` could not see a failure when `alarm_active` and `logbuffer` succeeded. `alarms.json` now declares `inputs.traps = ["trapbuffer"]`. It is not appended to `logs` or `alarms`. The warning label is `Trap 缓冲`. An ok empty or whitespace-only `trapbuffer` stays silent. Missing `nonblank` still uses the `bytes` rule. No deduction, no command-table change, no P0–P3 change. H3C has no `trapbuffer` command and does not declare one. `docs/reporting.md` updated.
- **Tests (review round 4)**: 36 tests in `tests/test_lan125_regression.py` (4 new, plus a completeness check on the existing declaration test). The declaration test still requires every declared name to exist in the vendor command table, and now also requires every `_text(outputs, ...)` name that is in that table — except stack, HA, and clock display — to be declared. New cases: `trapbuffer` failed while `alarm_active` and `logbuffer` succeeded; empty and whitespace-only `trapbuffer` success stays silent and does not hide a failed sibling; failed combinations do not mask each other; legacy meta without `nonblank` keeps the `bytes` rule. 519 tests pass, pyright 0 errors.
- **Offline replay (review round 4, 2026-10-11 and 2026-10-12)**: Re-parsed ok standard raw into a temp root and regenerated both reports with and without `inputs.traps`. No SSH. Production `raw/` `data/` `reports/` `backups/` SHA-256 unchanged (30805 files). Report diff is empty on both days. 2026-10-11 stays health 41, 12 risk rows, 14 `environment_unparsed`, 5 H3C `alarm` `command_failed`. 2026-10-12 is health 53, 8 risk rows, the same 14 + 5 warnings. All 11 Huawei `trapbuffer` commands on each day are `ok` with payload. Stored meta has no Huawei `trapbuffer` failure. A temp-only edit of dev-02 (`alarm_active` and `logbuffer` left `ok`, `trapbuffer` set `ok=false`) emits one `Trap 缓冲` `command_failed` for both the 2026-10-12 meta and the 2026-10-11 meta that has no `nonblank`.

### LAN-121 Phase 2 supplementary live-chain validation (2026-10-10)

- **Ops rerun, no code change**: After `27c8f92` (LAN-124 merged), one serial production pass used `scripts/run_basic_all.ps1`, `run_standard_all.ps1`, `run_report_daily.ps1`, and `run_registration_daily.ps1`. Basic and standard were 22/22, exit 0. Report, registration, `day_index`, cockpit API, and the dev-14 page agree. dev-14/dev-15 now emit `env_fan_fault` (P1/8). Huawei `error_in_sum` excludes Eth-Trunk rows (dev-02 morning 2847 = members 2397 + trunk 450; stored value is now 2397).
- **Verdict**: CONDITIONAL PASS. Missed-window Task Scheduler catch-up was not exercised and is not claimed fixed. LAN-121 was not closed. Report: `docs/archive/LAN-121-phase2-supplementary-2026-10-10.md`.

### LAN-124: Environment False-Healthy Fix & LAN-121 Phase 2 Follow-ups (2026-10-10)

- **H3C Multi-Line Fan/Power Parsing (F-0)**: `h3c_standard._parse_power`/`_parse_fans` keep the single-line regex path and fall back to a `Slot n` / `FAN|Power n` / `State : X` state machine covering S5120-EI and S5130S outputs. Previously `fans.count=0` on dev-14/dev-15 while `State : Fault` was real — and `environment.fans` had no consumer, so both devices reported `healthy` for 42 days. New fixtures copied verbatim from 2026-10-10 raw (`tests/fixtures/h3c_s5120ei_standard`, `tests/fixtures/h3c_s5130s_standard`).
- **Environment Fault Risks**: `load_day` now extracts `env_power_faults`/`env_fan_faults` from environment items whose `state` contains Fault/Fail/Abnormal/Error (Absent excluded). `risk_engine` emits `env_power_fault`/`env_fan_fault` rows at P1 with deduction 8; `env_power_fault` is deduplicated when the device already has `alarm_power_fault`. Risk table documented in `docs/reporting.md`.
- **`environment_unparsed` Parse Warnings (F-2)**: Standard parsers now set `environment.<power|fans|temperature>.source` to the outputs key actually used (`power`/`power_supply`/`fan`/`temperature`/`health`/`environment`), or `None` for empty output or a "There is no `<x>` information" notice. `load_day` emits a visibility-only `environment_unparsed` warning (no deduction) when a section has a source but `count == 0`.
- **CLI Reject Phrase (F-3)**: `too many parameters` added to `CLI_REJECT_PHRASES`; Huawei `Error:Too many parameters found at '^' position.` now marks the command not-ok instead of a false success.
- **Huawei Eth-Trunk Error Sums (F-1)**: `_parse_interface_brief` excludes `Eth-Trunk*` logical rows from `error_in_sum`/`error_out_sum` (previously double-counted trunk + member ports); trunk rows still count toward up/down totals and the sample.
- **Boundary Tests**: Exact-`TEMP_ABNORMAL_C` sensor counts as Abnormal in the DPtech parser; registration `temp_flag` boundary verified at `max_c == 70` / `69` under the shared default threshold; `temperature.abnormal > 0` produces the `temperature_abnormal` P2 risk row with deduction 5.
- **Parse-Pending Outcome (review fix A)**: `inspected[].outcome` is now `risk` when the device has risk rows, else `parse_warning` when it has device-level parse warnings, else `ok` (mutually exclusive). `counts` gains `parse_warning_devices`/`risk_devices`; `charts.outcome` gains a trailing `parse_warning` (解析待确认) slice; `ok_devices` no longer counts warning-only devices. The HTML roster shows 解析待确认 with the warning count and notes extra warnings on risk rows. Still no deduction; risks, health score, and risk level unchanged.
- **Scoped No-Info Notices (review fix B)**: `env_source` now takes a required `kind` (`power`/`fan`/`temperature`). A "There is no `<x>` information" notice suppresses the source only when its kind matches the section, or when every non-blank line is a notice; a notice for a different section no longer hides the section's real source — fixing suppressed DPtech `environment` fallback sources and the resulting lost `environment_unparsed` warnings.
- **Regression Coverage**: 26 new tests (`tests/test_lan124_regression.py` plus additions to vendor/parser/threshold suites) covering warning emission, risk dedup, Absent/state-less items, the `temperature_abnormal` risk row, the cockpit `parse_warning` display status, report outcome/counts/charts/HTML for warning-only devices, and per-section no-info notice scoping. Isolated 2026-10-10 replay verified dev-14/dev-15 gain `env_fan_fault` (day health 54 -> 38) with production `raw/`/`data/`/`reports/`/`backups/` untouched (pre/post SHA-256 identical).

### Agent Tooling Config Migration to Devin (2026-10-10)

- **`.devin/config.json`**: Ported the AI visibility boundary from `.cursorignore` into Devin permission `deny` rules — read/write blocked on `.env*`, `*.pem`, `*.key`, `id_*`, `nmclaw_*`, `config/settings.yaml`, `config/license.json`; allow-listed project Python/pytest invocations, `schtasks /query`, and workspace writes.
- **`.vscode/settings.json`**: Removed dead extension keys (`grok.*`, `cursor.*`, `cursorpyright.*`, `jules-extension.*`); switched default terminal profile to Git Bash for agent shell consistency; kept proxy, venv interpreter, and watcher/search excludes.
- **`.vscode/extensions.json`**: Dropped `anysphere.cursorpyright` recommendation (Cursor-marketplace only); kept pylance suppression since Devin ships a built-in Pyright.
- **Cleanup**: Deleted `.cursorignore` / `.cursorindexingignore` (semantics absorbed by `.devin/config.json` deny rules and `.vscode` excludes); removed untracked `.agents/mcp_config.json` which duplicated user-level MCP config with plaintext credentials (all servers now provided via OAuth at user scope).

### LAN-123: Cockpit SQLite Concurrency Hardening & Read Model Memory Optimization (2026-10-08)

- **Transient Lock Protection & Confirmed Corruption Isolation (P0)**: Differentiated transient lock contention (`database is locked`, `database is busy`, `SQLITE_BUSY`, `SQLITE_LOCKED`) and non-corruption operational errors (disk I/O, disk full) from confirmed SQLite corruption (`_is_confirmed_corruption`) in `connect_index()`. Destructive recovery (`_remove_db_files()`) is strictly reserved for confirmed corruption; all other errors propagate safely without deleting the database.
- **Strict Risk Severity & Parse Warnings Validation (P1)**: Enforced strict contract for `risks[].severity` in `is_valid_analysis()`, requiring a non-empty string in `{"P0", "P1", "P2", "P3"}`; missing keys, None, whitespace, numbers, containers, or unknown strings fail closed to prevent silent bypass during rollup. Aligned `parse_warnings` validation with producer contract: profile-level warnings (`device_id=""`) strictly require `profile` in actual producer profiles (`"basic"`, `"standard"`), rejecting bogus profiles and malformed empty-device warnings.
- **Fail-Closed Malformed Analysis Status (P1)**: Fixed false-positive `healthy` status in `read_model.py` (`display_status` and `assemble_day`) when collection succeeds (`summary_basic.json` / `summary_standard.json` succeeded) but `analysis.json` is malformed or invalid. When analysis is corrupted/untrusted, devices and day summary fail closed to `not_run` (preventing false `healthy`), matching `/api/day` and `/api/overview` fail-closed semantics while preserving original behavior for collection-only days without analysis files.
- **Non-Destructive V1->V2 Migration (P1)**: Replaced table drops in `_ensure_schema()` with non-destructive `ALTER TABLE ... ADD COLUMN` statements, ensuring regular `--date` rebuilds preserve all historical indexed days.
- **Projection Validation & Fallback (P1/P2)**: Rigorously validated JSON projection integrity in `assemble_day()` (handling non-list and non-dict risks). Fallback to filesystem Source of Truth (`analysis.json`) strips unverified index risk levels only when filesystem analysis is present, while preserving recorded index risk levels when filesystem analysis is absent, preventing P0/P1 degradation to healthy.
- **SQLite Concurrency & WAL Hardening**: Configured `PRAGMA journal_mode=WAL;` and `PRAGMA busy_timeout=5000;` on writable connections in `connect_index()`. Strictly prohibited modifying `journal_mode` on read-only connections in `open_index_readonly()` while setting `busy_timeout=5000` to prevent `attempt to write a readonly database` failures.
- **Connection Lifecycle & Leak Prevention**: Enforced explicit connection cleanup (`conn.close()`) across all SQLite error handling paths in `open_index_readonly()` and `connect_index()`, including schema creation failure on retry, eliminating file handle leaks under Windows.
- **Schema V2 & Compact Projection**: Bumped `SCHEMA_VERSION` to 2. Projected lightweight read-model fields (`inspected`, `risks`, `parse_warnings`) and precomputed summary counts (`high_risk_count`, `info_risk_count`, `risk_total`, `analysis_health_score`, `analysis_risk_level`) into SQLite index during `rebuild_day()`, avoiding raw CLI dumps in index.
- **Lazy Loading & API Contract Preservation**: Optimized `/api/day`, `/api/overview`, and `/api/history` (`assemble_day`) with `load_details=False` to serve completely from SQLite index without loading large `analysis.json` into memory. Retained full `risks` events in `/api/day` devices via index projection to preserve API contracts. Enabled on-demand full loading for device details (`/api/device/{id}`, `load_details=True`). Reused shared read-only connections across date spans in `assemble_history` and `assemble_device_history`.
- **Regression Suite**: Expanded to 39 comprehensive regression tests in `tests/test_lan123_regression.py` and API tests in `tests/test_cockpit_api.py` covering risk severity validation contract, fail-closed handling for malformed analysis with successful collection, strict parse warnings profile discriminator (basic/standard only), readonly mode, connection cleanup, transient locking, confirmed corruption recovery, non-corruption error propagation, v1->v2 migration preservation, malformed projection fallback, lazy loading, and risk semantics (all 457 tests pass, pyright 0 errors).

### Documentation Refactoring & Agent Protocol Hardening (2026-10-07)

- **Hot/Cold Decoupling**: Archived Phase 0-5 historical decisions and completed checklist into `docs/archive/progress-phase0-5.md`. Slashed `PROGRESS.md` overhead by ~80% while migrating it to concise technical English.
- **Deduplication**: Eliminated repetitive ticket lists across `AGENTS.md`, `PROJECT.md`, and `PROGRESS.md`.
- **Agent Lifecycle Protocol**: Enforced mandatory concise English documentation sync (`PROGRESS.md` & `CHANGELOG.md`) and testing verification in `AGENTS.md` before PR submission or task completion.
- **LAN-123 Guardrails**: Documented pitfalls and non-negotiable contract constraints for SQLite WAL mode and memory optimization in `PROGRESS.md`.

### LAN-121: Parser Fields, Dead Code & Doc Calibration (2026-09-28)

- **Huawei Alarm Severity**: Extract `max_severity` from structured alarm rows; keep null for DPtech (no standalone alarm command). Scoring continues based on raw alarm text without changing P0-P3 classifications.
- **Huawei Interface Brief**: Sum `inErrors` and `outErrors` only when columns exist in header; null otherwise.
- **DPtech Power Status**: Preserved `Abnormal` power status as faulty in registration sheet rather than empty slot.
- **Risk Engine Cleanup**: Score deductions strictly decrement `deduction`; removed unreachable score fallbacks and unused CPU/memory percentage aliases.
- **DPtech Temperature Unification**: Shared default threshold with `thresholds.temp_abnormal_c` (70°C). Parsers do not read `settings.yaml`.
- **Environment & Ignores**: Added `config/license.json` to `.cursorignore`. Retained `资料库/**/*.md` indexing. Documented sequential catch-up procedure for office network reconnections.

---

## [Phase 6: Hardening & Packaging] - 2026-09-18 to 2026-09-22

### LAN-109: Idle Timeout Partial Buffer Capture (2026-09-22)

- Saved partial buffer received before idle timeout to raw file alongside `[collect error]`.
- Enforced a hard truncation cap of 65536 UTF-8 bytes to prevent unbounded disk writes.
- Recorded truncated buffer length in `bytes` metadata. Failed commands never write to `backups/`.

### LAN-108: Daily Report Incomplete Batch Handling (2026-09-22)

- Marked profile batch as "incomplete" if `summary_<profile>.json` is missing but `meta_<profile>.json` files exist.
- Kept uncollected devices in the `data` column without fabricating successful collection stats.

### LAN-107: SSH Read Loop Pagination Echo Handling (2026-09-22)

- Prevented pagination echoes (CSI/ESC, C0 controls, padding spaces, backspaced bytes) from resetting the idle timer in `_read_until_prompt`.
- Guaranteed continuous configuration streams reset timeout on actual payload bytes without an arbitrary wall-clock ceiling.

### LAN-112: PowerShell Batch Wrapper Robustness (2026-09-22)

- Replaced `$ErrorActionPreference = Stop` combined with stderr redirection in `scripts/run_*.ps1` with Continue and `python -u`.
- Prevented benign Python stderr messages from aborting batch execution early. Preserved Python exit codes.
- Ensured index rebuild continues on registration exit code 1.

### LAN-74: Offline Licensing Hook (2026-09-18)

- Added offline licensing verification via `config/license.json` (gitignored) and `config/license.example.json`.
- Defaulted to `license.required=false`. Checked local expiration date without network calls or hardware lock-in.

### LAN-72: Program Root & Data Root Separation (2026-09-18)

- Introduced `aion.config.resolve_data_root()` to decouple runtime data (`raw/`, `data/`, `reports/`, `backups/`, `logs/`, `cockpit.sqlite`) from repository code.
- Supported `AION_DATA_ROOT` environment variable and `paths.data_root` in settings, falling back to repository root.

### LAN-73: Windows Machine Migration Documentation (2026-09-18)

- Added step-by-step procedures in `docs/ops-windows-migrate.md` for migrating to a new Windows machine.
- Emphasized git clone, Python venv setup, copying runtime data, and `--all-days` SQLite index rebuild without installing Node.js.

---

## [Phase 5: Cockpit V2 Local Workbench] - 2026-09-15 to 2026-09-18

### LAN-67: Full Cockpit Verification & Acceptance (2026-09-18)

- Verified all 6 acceptance criteria via `verify-cockpit` on `http://127.0.0.1:8766/`: overview counts, 14-day matrix, attention list, device detail trends with clock fallback, 6-level daily inspection filtering, and scheduled non-daemon services. All PASS.

### LAN-79: Track Pre-built Frontend in Git (2026-09-18)

- Bundled `frontend/dist/` into repository tracking, enabling target collection machines to run the cockpit without Node.js or npm dependencies.

### LAN-69 & LAN-71: Cockpit Behavior & Data Quality Contracts (2026-09-18)

- Added `tests/test_cockpit_behavior.py` to freeze API error handling, missing-day fallbacks, and export restrictions.
- Added data quality attributes (`clock_unreliable`, NTP details) to `DeviceDay` read models.

### LAN-70: Scheduled Index Rebuild (2026-09-18)

- Integrated `rebuild_cockpit_index.py` into the end of `scripts/run_registration_daily.ps1` at 04:15.

### LAN-48 to LAN-54: Cockpit V2 Read Model & UI Implementation (2026-09-17)

- Implemented read models (`DaySummary`, `DeviceDay`, `RiskEvent`) and stdlib HTTP server on `127.0.0.1:8766`.
- Built modern offline UI in `frontend/` (React + TypeScript + Vite + ECharts) covering Dashboard overview, Device detail drill-down, and Daily inspection views.
- Revoked obsolete LAN-45/LAN-46 prototype via LAN-47.

### LAN-40 & LAN-44: Architecture Lock & SQLite Derived Index (2026-09-15)

- Locked deployment to single Windows machine architecture.
- Added read-only SQLite derived index in `data/cockpit.sqlite` via `sqlite3`.

---

## [Phase 0 — Phase 4] - 2026-08-14 to 2026-09-15

- Initialized project scaffolding, device inventory (`docs/device-inventory.json`), and SSH engine.
- Implemented and froze `basic` profile; added `standard` profile for Huawei, H3C, and DPtech devices.
- Built analysis engine, risk evaluation, and automated daily reporting (HTML/JSON) and asset registration (Excel).
- Automated daily batch execution via Windows Task Scheduler.
- Complete historical details archived in [`docs/archive/progress-phase0-5.md`](docs/archive/progress-phase0-5.md).
