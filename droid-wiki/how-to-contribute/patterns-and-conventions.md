# Patterns and conventions

The patterns that recur across this codebase. Most are enforced by review and by tests rather than by tooling; `AGENTS.md` and `docs/conventions.md` are the authoritative statements, and this page summarizes them with pointers.

## Exit code contract

Every CLI entrypoint returns one of three codes, and callers (PowerShell wrappers, Task Scheduler) depend on them:

| Code | Meaning |
| --- | --- |
| `0` | Full success (or dry-run success) |
| `1` | Partial failure — at least one device failed in a batch; the batch continued |
| `2` | Argument, inventory, settings, license, or config error — nothing was collected or written |

Argument errors exit 2 before any side effect: for example, `scripts/collect.py --date` validation happens in `main()` right after `parse_args`, before settings, license, inventory, or SSH. When adding an entrypoint, keep this ordering: validate args, then config, then do work.

The four daily wrappers add two codes around this contract: `3` when the shared pipeline lock is busy (the stage is skipped before `start`) and `4` when the lock file cannot be opened. The recovery coordinator uses `0`, `2`, `3` and `4` with fail-closed reasons. See [Missed-window recovery](../systems/recovery.md).

## Layer responsibilities

Code is organized so that each layer only knows the one below it:

- `src/aion/ssh/` owns the session. Nobody else touches paramiko.
- `src/aion/vendors/` owns vendor differences via the plugin registry (`supports` / `commands` / `parse`). Collect never branches on vendor, hostname, or IP; it only queries the registry.
- `src/aion/profiles/` owns command tables. `src/aion/parsers/` owns output → JSON.
- `src/aion/analysis/` and `src/aion/report/` read only parsed JSON, never raw text, and never devices.
- `src/aion/cockpit/` reads the filesystem truth and its derived index; it never collects.

Two consequences: adding a vendor is one new module plus a one-line registration, and the analysis/report layers are testable from fixture JSON without any network.

## bytes/str at the I/O boundary

`socket` and `paramiko.Channel` I/O is bytes. Encode explicitly before sending and prefer `b"..."` literals:

```python
to_send = payload if isinstance(payload, (bytes, bytearray)) else payload.encode("utf-8")
channel.send(to_send)
channel.send(b" ")
```

This is a hard rule in `docs/conventions.md` because mixed types fail at runtime on real devices, not in tests.

## Accessing library internals (paramiko)

Type stubs do not export paramiko internals, so some accesses need `cast(Any, ...)` or `# type: ignore[attr-defined]` with a comment explaining why (current examples in `src/aion/ssh/client.py`: the two-step auth handler table and `client._transport`). Never leave a Pylance red line and never weaken `pyrightconfig.json`. `docs/conventions.md` keeps a canonical list of internal names that have needed this treatment, including `AuthHandler._client_handler_table` and `Transport._preferred_kex` from earlier revisions.

## Date-first storage layout

All runtime data follows `raw|data|reports|backups/YYYY-MM-DD/<device-id>/`. Device ids are inventory ids, never hostnames or management IPs. New code must not invent other layouts. Runtime data directories are gitignored; committing their contents is forbidden. Two ignore files have distinct jobs: `.gitignore` keeps runtime data, machine settings (`config/settings.yaml`, `config/license.json`, `config/recovery.yaml`), venv and caches out of Git, and `.markdownlintignore` excludes paths from markdown lint. Do not copy one into another.

## Read-only collection guarantees

- Only `display`/`show` commands may appear in profile tables. A command that changes device state is a review blocker.
- Host key verification is never bypassed: known hosts are matched, unknown hosts get TOFU append, mismatches are rejected (`src/aion/ssh/client.py`).
- Failed commands never write to `backups/`.
- The device inventory in `docs/device-inventory.json` is the only device source; `ssh_key` is a file name under `~/.ssh/`, mandatory per device.

## Deterministic runtime

No scheduled code path calls a model, hits the network beyond SSH to the devices, or reads `raw/` opportunistically. Report and registration read `data/YYYY-MM-DD/` and `docs/device-inventory.json` only. Thresholds come from `config/settings.yaml` via `aion.thresholds.get_thresholds` with code-level defaults; parsers do not read settings files (DPtech's temperature abnormal count uses the same default constant).

## "Today" is the collector's local day

`--date` on collection must equal `date.today()` on the collector (local calendar day, not UTC, not the device clock). Historical reports are rebuilt from data already on disk with `scripts/generate_daily_report.py --date`, never by re-collecting into a past directory. Tests patch `aion.cli._local_today` because `datetime.date.today` cannot be monkeypatched.

## Error handling style

- Modules raise typed errors for config problems (`ConfigError` in `src/aion/config.py`), surfaced as exit 2 by CLIs.
- Collection failures are recorded, not raised: per-command `ok=false` plus `error` in `meta_<profile>.json`, per-batch status in `summary_<profile>.json`, and the report derives risks from those files. An interrupted batch is visible as "incomplete" rather than crashing the report.
- The cockpit treats malformed inputs as invalid, falls back to filesystem truth, and returns structured JSON for missing days instead of 500s. SQLite lock contention is retried (`busy_timeout=5000`); only confirmed corruption triggers destructive index recovery.
- Cautious parsing: an empty-but-accepted CLI output ("no alarm information") is a successful `count=0`, never a failure. Unknown output shapes become parse warnings, visible in the report without deduction.

## Documentation sync

Every task that changes the repo must, before merge, record concise technical English entries in `PROGRESS.md` (current state, decisions, pitfalls) and `CHANGELOG.md` (Keep a Changelog format), citing the Linear ticket id. Tests must pass 100% before a task closes. Commits usually carry the ticket id in the subject (`Fixes LAN-NNN: ...`).

## Naming

- Device ids `dev-xx`; vendors exactly `Huawei` / `H3C` / `DPtech`; `device_type` lowercase (`switch`, `firewall`, `loadbalancer`, `wlc`); roles lowercase (`core`, `aggregation`, `border`, `access`); sites `JYFWZX` / `LT`; tags lowercase English.
- JSON files are snake_case section names; time format is `YYYY-MM-DD` or `YYYY-MM-DD HH:MM:SS`.
- Python follows the existing annotated style; type check with `pyright` at repo root.

## Markdown

Prose wraps at 120 columns (`MD013` config in `.markdownlint.json`, code blocks and tables exempt). Lint with `powershell -File scripts/lint_markdown.ps1`; helper scripts `scripts/check_markdown_line_length.py` and `scripts/wrap_markdown_lines.py` exist for fixing up pages.
