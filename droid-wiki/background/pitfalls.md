# Pitfalls

Traps that have caused real incidents or near misses. The short authoritative list is `PROGRESS.md` § 4; this page adds the why. Production prohibitions (`PROGRESS.md` § 3) are not repeated here in full.

## Scheduler and reruns

- **`StartWhenAvailable` is not catch-up.** Same-second starts after missed windows once ran stages together and left the report or index out of order; after a Windows Update reboot, later stages simply stayed missed. The pipeline lock now turns overlaps into skips (exit 3), and a skip is not a queue.
- **Do not "fix" missed runs with an `EndBoundary`** or by starting the four tasks together. The recovery coordinator is not registered; manual serial runs do not prove catch-up works.
- **A same-day rerun overwrites** that day's `raw/`, `data/`, `reports/`, `backups/`. Copy and hash first.
- **Never re-collect a past date** or backfill a missed day. Rebuild a report from disk with `generate_daily_report.py --date`.
- **Tests must not hold the real lock.** Executing source-tree `scripts/run_*.ps1` from a test makes a real stage exit 3. Copy the wrapper and `_pipeline_lock.ps1` into a temp repo.
- **Off the office network, do not collect.**

## Parsers and signals

- **Collect passes only ok outputs.** A section without declared `inputs` turns a failed command into silent "no data".
- **Declare exactly what the parser reads.** An undeclared input (Huawei `trapbuffer` once) fails silently; a declared one that is not read hides real failures.
- **Whitespace is not payload.** Use `nonblank`, not `bytes`, to decide coverage. Old meta without `nonblank` keeps the `bytes` rule.
- **A parsed field nobody reads is a dead signal.** Fan states were parsed for weeks while two devices with `State : Fault` showed healthy. Wire every new field into `load_day` or the risk engine in the same change.
- **`display health` on Huawei USG9560 is CPU/memory, not temperature.** It is a temperature fallback only when it contains temperature rows.
- **The planned table is not the execution result.** `plugin.parse(commands=...)` gets the plan. An H3C table with no `alarms` rows is an empty chain that stays unevaluated; it never falls back to the generic candidates.
- **Non-table text is not zero alarms.** H3C output without a recognised header is `foreign_commands`, not `active_count=0`.
- **Do not widen the SSH scan window to hide an erased pager;** judge the visible screen.

## Time and types

- The business day is local `date.today()` via `_local_today()`; UTC dates are wrong near midnight. Tests patch `aion.cli._local_today`.
- Socket and `paramiko.Channel` I/O is bytes; encode before sending.
- Paramiko internals need `cast(Any, ...)` or a commented `type: ignore[attr-defined]`; never relax pyright globally.

## Cockpit index

- Never set `journal_mode=WAL` on a read-only connection; it raises a write error.
- Delete the database only on confirmed corruption. Lock, busy, I/O and disk-full errors must propagate.
- Close connections on every error path; a leaked handle causes `WinError 32` on Windows.
- A malformed `analysis.json` yields null counts and `not_run`, never zero risks or healthy.
- `day_index.risk_total` counts **devices** with a P0–P3 rollup, not risk rows.
- Starting the cockpit wrapper rebuilds today's index, so it can change `data/cockpit.sqlite`.

## Docs and process

- `docs/reporting.md` lists an empty power slot as P3 INFO but also says an empty slot is not a fault; the code drops all `power_absent` findings. Report such conflicts; do not pick a side silently.
- The cockpit labels P1 as 中风险 while the report says HIGH (mapping review pending).
- Writing `@droid` in a PR, issue or comment starts a paid Droid run.
- `.factory/` must not be blanket-ignored; only its local/generated subpaths are.
- A `/wiki` regeneration may re-add ticket citations and dated incident logs to this wiki; re-curate afterwards.
