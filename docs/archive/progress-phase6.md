# Progress Archive — Phase 6 (to 2026-10-29)

Frozen snapshot of `PROGRESS.md` sections 1–5 as of main `ce14222` (2026-10-29),
moved here verbatim when `PROGRESS.md` was slimmed to a short status board.
Not loaded by default. Read only when a ticket below needs its full history.
The same tickets are also recorded in `CHANGELOG.md`.
Active work continues in [`PROGRESS.md`](../../PROGRESS.md).
Earlier phases: [`progress-phase0-5.md`](progress-phase0-5.md).

---

## 1. Current Status & Active Issues

- **LAN-154 (PR #100)**: Collect passes the planned command table into
  `plugin.parse(..., commands=...)`. `VendorPlugin.parse` takes keyword-only
  `commands: Sequence[CollectCommand] | None = None`. That argument is the
  table planned for this run, not the execution result. Huawei, DPtech, and
  H3C basic ignore it. H3C standard takes each `plumbed_sections()` section,
  keeps the planned rows for that section in table order, checks the map with
  `h3c_supplied_alarm_names`, and passes the tuple to `parse_h3c_standard`.
  `commands is None` falls back to `H3C_ALARM_CANDIDATES`. A table that is
  not `None` and has no `alarms` rows is an empty chain and stays
  unevaluated: it does not fall back to the candidate names (fail-closed).
  The chain is not filtered by `result.ok`, raw keys, or meta.
  `plumbed_rename_sections(vendor, declared)` checks that the plugin map is a
  dict of non-empty string keys and does not look up a plugin.
  `apply_series_commands(..., rename_sections=...)` defaults to an empty set,
  which accepts no renames. `get_standard_commands` passes
  `plumbed_rename_sections(vendor, plugin.plumbed_sections())`.
  `section_command_names`, `_vendor_standard_commands`, and `_rename_plumbed`
  are deleted, so `capabilities.py` no longer imports `aion.vendors`. The
  `capabilities → vendors` allowlist exception is removed. The root package
  `aion` must not import any `aion.*`. `{aion.profiles, aion.vendors}` stays
  because the basic and standard facades stay. Parser signatures, regexes,
  Huawei and DPtech parse logic, `SeriesProfile`, the USG9560 registration,
  meta/data/analysis fields, the basic command table, and P0–P3 are unchanged.
  No new dependency. No device SSH, no `--all`, and no write to production
  `raw/` `data/` `reports/` `backups/` `logs/` or SQLite. Does not close
  LAN-121. `pytest tests`: 701 passed, 51 subtests. `pyright src tests`:
  0 errors. Pitfall: a planned table with no `alarms` rows must still reach
  `load_day` as one `command_failed` 未评估 hint; the LAN-154 empty-chain
  test asserts this end to end. Merged on main as `ecf063f` (PR #100). A
  tests-only follow-up makes the LAN-149 empty-chain check go through
  `H3CPlugin.parse`; the old form filtered the rows itself and could not
  fail.
- **LAN-153 (PR #99)**: Zero-behavior import guard (GitHub
  issue #97). `tests/test_import_boundaries.py` scans every `import` under
  `src/aion/**/*.py` with stdlib `ast`, including function bodies and
  `if TYPE_CHECKING` blocks. This branch has no `TYPE_CHECKING` import of
  `aion`. `aion.parsers.*` must not import `aion.profiles`, `aion.vendors`,
  `aion.collect`, or `aion.ssh`. Allowlisted edges are removed and that
  package graph must have no cycle. On the full graph the only strong
  components with more than one package are `{aion.config, aion.thresholds}`
  and `{aion.profiles, aion.vendors}`. LAN-154 deletes only the capabilities
  edge. The basic and standard facades stay, so the profiles/vendors
  component stays. An extra or larger component fails and names its packages.
  On an allowlisted edge the functions
  that import the target must equal the listed set. A missing name fails as
  a stale exception. Any other function, and any module-level import, fails
  as `unlisted site <source> -> <target>: <function or <module>>:<line>`:
  - `aion.profiles.capabilities` → `aion.vendors` (removed by LAN-154;
    `_rename_plumbed` and `_vendor_standard_commands`).
  - `aion.profiles.basic` → `aion.vendors` (long-term registry facade since
    R1; `get_basic_commands`, `supports_basic_profile`).
  - `aion.profiles.standard` → `aion.vendors` (long-term, same reason;
    `get_standard_commands`, `supports_standard_profile`).
  - `aion.config` → `aion.thresholds` (long-term; `_validate_settings` reuses
    threshold parsing; this ticket does not break that cycle).
  `VendorPlugin.plumbed_sections() -> dict[str, tuple[str, ...]]` is the
  rename allowlist. Huawei and DPtech return `{}`. H3C's method is unchanged.
  `capabilities._rename_plumbed` calls that method; the `getattr` probe is
  gone. The dict and non-empty-string key checks stay. The local
  `from aion.vendors import get_plugin` stays for PR2. No parser, command
  table, SeriesProfile, collect, Basic, P0–P3, risk-rule, or stored JSON
  change. `section_command_names` and `_vendor_standard_commands` are
  unchanged. No new dependency. No device SSH, no `--all`, and no write to
  production `raw/` `data/` `reports/` `backups/` `logs/` or SQLite. Does not
  close LAN-121. `pytest tests`: 694 passed, 40 subtests. `pyright src tests`:
  0 errors.
- **LAN-151 (Done)**: Merged on main as `8ac01d4` (PR #94). CI venv alignment, follow-up to LAN-150. The
  GitHub runner had no `.venv`, so pyright (repo `pyrightconfig.json` sets
  `venvPath: "."` / `venv: ".venv"`) resolved imports from the setup-python
  site-packages and logged `venv .venv subdirectory not found`; the check still
  passed with 0 errors. `.github/workflows/ci.yml` now creates `.venv` in the
  workspace, installs `requirements.txt` plus `pytest==9.1.1` and
  `pyright==1.1.411` into it, and runs `pytest tests` and `pyright src tests`
  from `./.venv/Scripts/python.exe`, so runner dependency resolution matches the
  local machine and the warning is gone. No source, test, or runtime dependency
  change. No model call, no device SSH, no `--all`, and no write to production
  `raw/` `data/` `reports/` `backups/` `logs/` or SQLite. Does not close
  LAN-121.
- **LAN-150 (Done)**: Merged on main as `db79593` (PR #92). Repository CI. GitHub Actions was enabled, but no workflow
  ran on push or on `pull_request` `synchronize`, so PR head commits had no check runs at all:
  PR #90 head `5561c33` reported 0 check runs and an empty status rollup, and API-based reviewers
  correctly reported that the GitHub API returned no CI status. `.github/workflows/ci.yml` now runs
  `pytest tests` and `pyright src tests` on every push to `main` and on every `pull_request` event
  (including `synchronize`), on `windows-latest`: the LAN-130 recovery lock is kernel32-based
  (`src/aion/recovery/lock.py`), so its 33 lock tests fail on Linux with `LockError(0)`. The
  first CI run on `ubuntu-latest` failed exactly those while 601 passed, and `pyrightconfig.json`
  sets `pythonPlatform: Windows`. The job also pins `TEMP`/`TMP` to the long form
  `C:\Users\runneradmin\AppData\Local\Temp`: the runner default is the 8.3 short form
  (`C:\Users\RUNNER~1\...`), whose `tempfile` paths differ from their `Path.resolve()`
  expansion, and the second CI run failed only
  `test_data_root.py::test_settings_override_absolute_and_relative` for that reason
  (631 passed). The merged head `f55ff47` then passed CI: `tests` green in 1m32s on
  `windows-latest`. `pytest` / `pyright` are pinned to the versions used locally
  (the repo `pyrightconfig.json` still governs the type check).
  `docs/conventions.md` no longer defers CI pyright as a future enhancement. No source, parser,
  profile, report, registration, or wrapper change. No runtime dependency added; `pytest` and
  `pyright` are dev tools already used locally. No model call, no device SSH, no `--all`, and no
  write to production `raw/` `data/` `reports/` `backups/` `logs/` or SQLite. Does not close
  LAN-121.
- **LAN-149 (Done)**: Squash-merged on main as `0f6a474` (PR #90). Standard command selection can replace
  or append a logical command from a registered vendor and model-series profile
  (`src/aion/profiles/capabilities.py`). A profile applies only when the same-day
  basic `identity.json` `software_version` contains that profile's verified
  software token. Missing identity and any other release keep the generic
  command. Collect passes the inventory `model` and that software string into
  `get_standard_commands` and `plugin.parse`. Basic accepts both and ignores
  them. A `replaces` edit applies only when the existing command's `section`
  is the profile's section. A missing target, a target in another section,
  or a new logical name that already belongs to another command leaves the
  table unchanged and does not append, so that other command and its
  unevaluated warning stay. A rename applies only where the parser recomputes
  names through `section_command_names` (H3C alarms). Other sections may
  change the CLI string and must keep the logical name. A blank
  `verified_software` matches nothing.
  The H3C plugin asks `section_command_names` for the alarm candidates and
  passes that tuple into the parser. The parser does not import profiles.
  Those names and the collected commands both come from `_apply_one`.
  Huawei USG9560 collects `display temperature` instead of
  `display temperature all` only for token `V500R001C60SPC500` (the recorded
  identity string is `5.160 (USG9560 V500R001C60SPC500)`). The parser reads the SlotID sensor table:
  current °C is the Temp column, `upper_c` stores Fatal, and a status other
  than NORMAL still uses the existing `temperature_abnormal` deduction of 5.
  `display health` on this series stays a CPU/memory table and is not a
  temperature source. H3C active alarms stay the single `display alarm`
  candidate. S5120-EI Comware 5.20 Release 2202P06, S5120-SI Release 1513P62,
  and S5130S-HI Release 6113 reject that command. Release 2210 `display alarm`
  is a current-alarm command and does not apply to Release 2202. Release 2208
  `display trapbuffer` is a historical trap buffer, not a current-alarm
  fallback, and is not in the H3C command table. Those five P3 warnings stay
  unevaluated. A test-only series covers the alarm candidate walker: a table
  with rows, or `NO alarm` / a header with no rows, stops the chain. Ordinary
  logs are omitted from `inputs.alarms`. When no candidate is an alarm table,
  those foreign names are `foreign_commands` and stay unevaluated; they are not
  a valid source. A rejected or blank candidate stays declared in `inputs`.
  A successful non-table stays in `foreign_commands` and out of `inputs`.
  When the chain accepts no alarm table, those outcomes share one
  `command_failed` hint: execution failures and successful invalid output
  are both named, a chain that did run a command is not called "all failed",
  and a second warning is not added.
  The generic alarm chain is `H3C_ALARM_CANDIDATES`. `_ALARM_INPUTS` keeps
  only `logs`. `section_command_names` takes the caller's names and only
  applies series edits, so a new vendor or section needs no registry entry.
  Every H3C alarm candidate, including the single production `alarm`, is
  read against its own table header: the header's column list places the
  level word, so `Slot Level Info` (3 columns), `Slot CPU Level Info` (4),
  and `Chassis Slot CPU Level Info` (5) all parse and set `max_severity`. The
  `Info` token must be exact. `Info:` / `Info.` stay non-table text: the
  alarm section stays unevaluated and the standard parse does not raise. A
  row counts only when it fills every column, the fields before `Level` are
  a chassis id (digits) or a slot/CPU index (digits or `-`), and the level
  is a known severity word. A header with no fitting row, but other text, is
  `unparsed`: treated like foreign text, never a valid zero. `No alarm
  information.` is a valid zero. Wrapped Info lines are not extra alarms,
  even when they contain `ERROR`, `WARNING`, or `CRITICAL`.
  No device id, hostname, or address branch. No Basic, P0–P3, threshold,
  deduction, planned-shutdown, or alarm-classification change. No `--all`,
  no Task Scheduler edit, and no write to production `raw/` `data/` `reports/`
  `backups/` `logs/` or SQLite. Does not close LAN-121. Merged after review (PR #90).
  - Offline replay of stored 2026-10-22 under `temp/lan149-replay` kept all
    six `command_failed` rows. The five H3C alarm warnings are confirmed
    unevaluable. The USG warning remains because the stored command is the
    rejected `display temperature all`. A temp-only simulation of the verified
    `display temperature` text parses 61 NORMAL sensors, `abnormal` 0, and
    drops the temperature warning. That clear happens on the next natural
    standard run, which this change does not trigger. Production hashes were
    unchanged. Review round 2 (PR #90, head `88bd7bf`, changes requested):
    software token gates the USG replacement; foreign alarm text cannot cover
    the section; header and `NO alarm` predicates are shared; section names use
    `_apply_one`; the unused Huawei temperature default is gone; the temperature
    fixture lives in `tests/fixtures/huawei_usg9560_standard/`.
  - Review round 3 (PR #90, head `24a9c87`, changes requested): the single
    `alarm` path no longer bypasses candidate validation (non-table text on an
    ordinary model is `foreign_commands` and stays unevaluated); header-driven
    columns parse 3-column rows and fix multi-chassis `max_severity` (F-5
    closed); `model_has_series` and `software_has_token` share
    `_has_whole_token`. Read-only re-parse of stored 2026-10-22 H3C
    `display alarm` text: S10506, SecPath, and the five rejecting S5120/S5130S
    are unchanged; S9810 drops the header row it used to count (2 → 1) and
    `max_severity` goes from null to `ERROR`. `parse_alarm_samples` gives the
    same single `power_fault` before and after, so scoring is unchanged.
    `pytest tests`: 668 passed, 0 failed, 0 skipped, 29 subtests. pyright
    `src tests`: 0 errors.
  - Round 3 follow-up (inline finding 4345735082, still open after round 2):
    `_SECTION_DEFAULTS` in `capabilities.py` repeated the H3C generic alarm
    chain already owned by the parser and the command table. It is removed;
    `section_command_names(vendor, section, generic_names, model, software)`
    takes the parser's declared names. `tests/test_lan125_regression.py`
    now records the names a parser actually reads at runtime, so a chain that
    reads `_text(outputs, name)` with a variable name is still checked
    against the command table. `pytest tests`: 668 passed, 29 subtests.
    pyright `src tests`: 0 errors.
  - Review round 4 (PR #90): merged `origin/main` `8ac01d4` (LAN-150 `db79593`
    / PR #92, and LAN-151) into `fix/LAN-149`. Merge commit `a16cd28` has
    parents `5561c33` and `8ac01d4`. Conflicts were only `CHANGELOG.md` and
    `PROGRESS.md`. `.github/workflows/ci.yml`
    and the conventions CI bullet match main. A rejected `alarm` candidate
    plus a fallback that succeeds with non-table text used to emit
    "all commands failed (alarm)" and omit the fallback. That chain now
    emits one `command_failed` hint naming the execution failure and the
    successful invalid output. The fallback stays out of `inputs.alarms`.
    All-failed, all-invalid, a valid fallback table, and a valid zero keep
    their previous messages. No Basic command, P0–P3, threshold, deduction,
    Task Scheduler, or production data change. `pytest tests`: 668 passed,
    0 failed, 0 skipped, 29 subtests. pyright `src tests`: 0 errors.
  - Review round 5 (PR #90, head `c566988`, changes requested): a header such
    as `Info:` matched the table regex and `tokens.index("info")` raised
    `ValueError`, failing the device's whole standard parse. Header tokens
    that are not the exact column words now return no header, so the alarm
    text stays unevaluated (`foreign_commands`, not a valid zero) and stack,
    environment, and clock still parse. `_alarm_row_level` required only a
    severity word at the level index, so `port link error on board 3` (four
    columns) and `link error detected at 08:00` (three columns) counted as
    alarms and could raise `max_severity`. Those fields must now be the
    chassis/slot/CPU indexes for that header. Real three-column, four-column,
    and multi-chassis rows, including the saved S10506 fixtures and a dashed
    slot/CPU row, keep their levels. The five rejecting H3C devices stay
    unevaluated. No Basic command, P0–P3, threshold, deduction, Task
    Scheduler, workflow, or production data change. `pytest tests`: 671
    passed, 0 failed, 0 skipped, 36 subtests. pyright `src tests`: 0 errors.
  - Review round 6 (PR #90): the synthetic multi-chassis sample
    `tests/fixtures/h3c_s10506_standard/alarm_chassis.txt` is removed. The
    fixture is the sanitized 2026-10-22 S9810 `display alarm` capture at
    `tests/fixtures/h3c_s9810_standard/alarm.txt`. The file is the stored
    command text: header `Chassis Slot   CPU   Level   Info`, then one data
    row `2 - - ERROR` / `Chassis 2 power 4 is faulty.` The header is not an
    alarm row. `active_count` is 1 and `max_severity` is `ERROR`. No second
    alarm row was added. `_split_failed_empty` classifies failed commands
    and successful empty commands for both `_uncovered_section_message` and
    `_alarm_section_warning`. `_error_detail` clips the error text. Names in
    `tried` are already in `results`, so those membership checks are gone.
    Warning wording is unchanged, and a mixed chain still emits one
    `command_failed` hint. The USG9560 `V500R001C60SPC500` gate and the
    round 5 header and continuation checks stay. The five rejecting H3C
    devices stay unevaluated. No Basic command, P0–P3, threshold, deduction,
    Task Scheduler, or production data change. `pytest tests`: 671 passed,
    0 failed, 0 skipped, 36 subtests. pyright `src tests`: 0 errors.
  - Review round 7 (PR #90): a series `replaces` edit applies only when the
    existing command's `section` is the profile's section. A missing target,
    or a target in another section, leaves the table unchanged and does not
    append. An alarms profile cannot drop `logbuffer`, and the logs
    unevaluated warning still fires. A blank `verified_software`, missing
    identity, or any other release keeps `display temperature all` and does
    not clear a failed temperature warning. `_warn_foreign_alarm_text` is
    removed; the one foreign-alarm `command_failed` hint still comes from
    `_alarm_section_warning`. `parse_h3c_standard` no longer imports
    `aion.profiles`. The H3C plugin passes the series-edited alarm names.
    The five rejecting H3C devices stay unevaluated. No Basic command,
    P0–P3, threshold, deduction, Task Scheduler, or production data change.
    `pytest tests`: 677 passed, 0 failed, 0 skipped, 36 subtests. pyright
    `src tests`: 0 errors. Do not merge until review.
  - Review round 8 (PR #90): a `replaces` edit whose new logical name already
    belongs to another command leaves the table unchanged, so collect cannot
    record two rows with the same name. `section_command_names` applies the
    same profiles collect applies, so a name another section already took is
    rejected on the parser chain too. A rename
    applies only for H3C alarms, the section whose parser recomputes names.
    Other sections may change the CLI string and must keep the logical name,
    so a logs rename cannot drop `logbuffer` without a `command_failed`
    warning. A command the parser declares for exactly one section carries
    that section tag. A command declared for several sections (DPtech
    `environment`) stays untagged. `docs/reporting.md` keeps the
    `foreign_commands` and single merged `command_failed` warning and points
    at `docs/profiles.md` for series selection and H3C alarm layout.
    H3C `_ALARM_INPUTS` no longer repeats the alarm chain: the only reader
    was `logs`, and `H3C_ALARM_CANDIDATES` owns the generic alarm names.
    `tests/fixtures/huawei_usg9560_standard/temperature.txt` is the stored
    2026-10-22 `display temperature` capture: 61 NORMAL sensors, `abnormal`
    0, max 61 °C. The previous file was a trimmed excerpt whose E3MB row
    mixed two stored rows (I2C addr 73 with temp 31; the stored addr 73 row
    is temp 36). Wide Slot1 headers, narrow SlotID18/19 headers, and empty
    SlotID16/17 are in that capture. The USG9560 `V500R001C60SPC500` gate
    and the five rejecting H3C devices stay unevaluated.
    `_foreign_alarm_message` still takes `label`. Its only caller passes the
    alarms label. The warning text is unchanged, so the parameter stays.
    No Basic command,
    P0–P3, threshold, deduction, Task Scheduler, or production data change.
    `pytest tests`: 682 passed, 0 failed, 0 skipped, 40 subtests. pyright
    `src tests`: 0 errors. Do not merge until review.
  - Review round 9 (PR #90): an H3C alarm chain records `alarm_outcome`.
    `rows` and `empty` (explicit `NO alarm` / `No alarm information.`, or a
    recognized header with no data rows) are a valid result and do not warn.
    `unevaluated` is blank, rejected, or non-table text. A blank `ok` primary,
    and a rejected primary followed by a blank fallback, keep one merged
    `command_failed` hint. Huawei and DPtech payloads have no
    `alarm_outcome`, so a blank Huawei `alarm_active` success stays silent.
    The rename allow-list is `h3c_plumbed_inputs()` (alarms only). Collect
    reads it from the H3C plugin. `RENAME_PLUMBED_SECTIONS` is gone. A section
    the parser does not read raises at command selection, before a rename can
    drop the generic command. Missing, cross-section, and duplicate-name
    `replaces` edits still leave the table unchanged. `verified_software`
    remains the USG9560 gate: the verified token selects `display temperature`;
    another release, a missing identity, and an unreadable identity keep
    `display temperature all`. Other vendors and unregistered models keep
    their generic tables.
    `tests/fixtures/huawei_usg9560_standard/temperature.txt` is the
    2026-10-22 14:11:27 `display temperature` probe. The git blob is 120 LF
    lines and 61 NORMAL sensors. Nothing was omitted. Wide headers with a 63-dash rule,
    narrow SlotID18/19 headers with a 65-dash rule, and bare SlotID16/17 are
    in that capture. The day's scheduled file is only the rejected
    `display temperature all`. Later saved copies of the same command keep
    the layout and differ in the timestamp and a few Temp values.
    The five rejecting H3C devices stay unevaluated: no verified current-alarm
    source was added. No Basic command, P0–P3, threshold, deduction, Task
    Scheduler, or production data change. `pytest tests`: 686 passed,
    0 failed, 0 skipped, 40 subtests. pyright `src tests`: 0 errors.
    Do not merge until review.
  - Final verification (PR #90): the temperature provenance test compares
    newline-normalized text. The git blob is LF; checkout may rewrite it
    as CRLF, so the test does not require raw CRLF bytes. `docs/profiles.md`
    matches that. Command selection and parsers are unchanged.
    `pytest tests`: 686 passed, 0 failed, 0 skipped, 40 subtests.
    pyright `src tests`: 0 errors. Do not merge until review.
- **LAN-148 (Done)**: Merged on main as `38208d9`. Huawei standard environment parsing now
  reads the USG `No Present mode State Num` power row and the `Slotid` /
  `Present` / `FanSpeed` fan block, and the AC sensor-name temperature row,
  `PWRI` power row, and `Slot N: Fan N is normal.` fan sentence. The USG
  composite column stays in `composite` and is not copied into `state`, so
  `Abnormal(0)/Normal(2)` is not `env_power_fault` and is not rewritten as a
  blanket Normal. A CPU/memory `display health` table is not a temperature
  `source` and is omitted from `inputs.temperature`, so a failed `temperature`
  command still emits `command_failed` (unevaluated, not silent, not a new
  deduction). `health` remains the temperature fallback when it contains
  temperature rows. S12700 / S5720 temperature, power, and fan fixtures are
  unchanged. No command table, P0–P3, threshold, deduction, inventory,
  wrapper, or Task Scheduler change. No device SSH, no `--all`, and no write
  to production `raw/` `data/` `reports/` `backups/` `logs/` or SQLite. Does
  not close LAN-121.
  - Review round 1 (docs only): `droid-wiki/systems/parsers/index.md` (mermaid
    graph, declared-inputs table, fallback paragraph) now states that
    `temperature` is preferred whenever it is non-blank and that `health` is a
    fallback only when it holds temperature rows. `droid-wiki/primitives/profiles.md`
    and `docs/profiles.md` say the parser prefers the primary, not "whichever
    returned usable text". No code change. 632 tests pass, pyright 0 errors.
- **LAN-147 (Done)**: Merged on main as `d007dd5` (PR #87). H3C standard environment parsing now
  reads six layouts that previously stayed at count 0. S9810 `PowerID` rows keep
  chassis and PowerID (`2/PWR4` state `Fault`). S9810 `Fan-tray N` / `Status`
  and the speed rows under it stay `Normal` when the text has no Fault.
  S9810 temperature rows keep chassis, slot, sensor, and the warning limit in
  `upper_c`. S5120-EI `SlotNo` / `Temperature` / `Lower limit` / `Upper limit`
  keeps the current value and both limits. A current value strictly above that
  upper limit is `AboveUpper`, not `Normal`, and is not counted in `abnormal`,
  so it does not open a new P2. S5120-SI `hotspot` rows take the slot from the
  preceding `Slot N` header. S5130S `PowerID State Mode` keeps state `Normal`
  and mode `AC`. Existing S10506 rows, S5120-EI `State : Fault`
  (`env_fan_fault` P1), and `alarm_power_fault` dedup are unchanged. No command
  table, P0–P3, threshold, deduction, or `display alarm` change. No device SSH,
  no `--all`, and no write to production `raw/` `data/` `reports/` `backups/`
  `logs/` or SQLite. Does not close LAN-121. Offline replay of stored
  2026-10-20 text was under `temp/lan147-replay` only. Those production hashes
  were unchanged. `pytest tests`: 620 passed, 0 failed, 0 skipped, 21 subtests.
  pyright `src tests`: 0 errors.
- **LAN-146 (Done)**: Merged on main as `5396e60` (PR #86). Port-down group text no
  longer uses the first port's
  count as the whole group's count. A multi-port `alarm_port_down` row states the
  port count and the summed event count, then up to four `name×count` labels.
  `port_repeats` stores each port's own count. `repeat_count` stays the group max,
  `sample_count` stays the sum, and the row is still one P2 deduction. A trend row
  names only its own port and that port's count. A stored multi-port sentence with
  no per-port counts becomes 「次数见明细」 instead of being copied. No P0–P3,
  threshold, deduction, planned-shutdown, or port-identification change. No environment
  parser change. No device SSH, no `--all`, no Task Scheduler edit, and no write to
  production `raw/` `data/` `reports/` `backups/` `logs/` or `data/cockpit.sqlite`.
  Does not close LAN-121. Offline replay of the stored 2026-10-20 dev-08 and dev-20
  logs was under `temp/lan146-replay` only. Those two production risk rows stay
  deduction 3. dev-20 reads 5 ports, 30 events (was 「当日 6 次」 plus five names).
  dev-08 reads 6 ports, 36 events (was 「当日 2 次」 plus six names).
  `pytest tests`: 602 passed, 0 failed, 0 skipped, 21 subtests. pyright `src tests`: 0 errors.
- **LAN-144 (Done)**: Merged on main as `d9f8610` (PR #80). Health review of main `9b87cbb`.
  DPtech `%@%@` ciphertext is masked as one token before timestamp stripping
  and before the `$digit$` rule. The `Building configuration...` /
  `Current configuration:` preamble is dropped. A one-space indent difference
  already stored in the 2026-10-18 versus 2026-10-19 `.cfg` bytes stays
  `changed`. H3C `parse_h3c_basic`
  skips the second brief section's legend, so `Link: ADM` is not an extra
  `admin_down`. No P0–P3 or deduction change. No `--all`, no device SSH, no
  Task Scheduler edit, no recovery deploy, and no 2026-10-15 backfill.
  Does not close LAN-121. Open PR #59 is untouched.
  Report: `docs/archive/bug-report-2026-10-19.md`.
- **LAN-143**: Documentation only. The Windows daily schedule notes no longer say that
  `StartWhenAvailable` catches the four tasks up in order after a wake. Recovery status is:
  LAN-130 code is on main and is not registered; the 2026-10-19 LAN-142 preflight is
  `READY_FOR_OPERATOR_DECISION` with no approved office-network anchor; `config/recovery.yaml`
  is not created; LAN-121 is not finally accepted. No runtime change. Not a deploy approval.
  Not authorization to register a recovery task, edit Task Scheduler, recollect, or backfill
  2026-10-15.
- **LAN-142 (Done)**: Read-only preflight before any recovery deployment. Accepted 2026-10-19 as
  `READY_FOR_OPERATOR_DECISION`. The report is the collector desktop file
  `LAN-130-deployment-preflight.md` (not in git). No recovery task. `config/recovery.yaml` was
  absent. Settings, `config/recovery.example.yaml`, and the inventory gave no safe anchor.
  Not a production deploy approval. Does not close LAN-121. Does not backfill 2026-10-15.
- **LAN-132 (Done)**: Merged on main as `ad25ff4` (PR #66). The SSH read loop judges an active pager and the
  prompt on one visible screen. `_terminal_visible` applies backspace, DEL, CR, and CSI cursor
  motion before either check. The 512-character window still limits only that active-pager scan.
  A More token about 595 raw bytes before the buffer end, followed by 24 backspaces, 24 spaces,
  24 backspaces, and a prompt padded to the 200-column PTY, is not active: no page-continue space
  is sent, and the redrawn prompt ends the read inside the idle limit. A marker that is still
  visible at the tail still gets one space. Bytes already queued are read before that decision.
  When the pager was only erased, `_read_until_prompt` still returns the raw buffer; `_clean_output`
  renders the same screen and then drops the trailing prompt. No hostname, address, or device
  branch. `config_command_timeout`, `max_more_pages`, command tables, inventory, daily wrappers,
  and Task Scheduler are unchanged. No production `--all`, no device SSH, and no production
  artifact change. Does not close LAN-121. Synthetic tests do not prove the live device.
  - Review round 1 (PR #66, REQUEST_CHANGES): the ready-chunk drain re-checks the idle
    deadline before every chunk and again before the prompt decision. A channel that stays
    ready with control-only echoes cannot run past the idle timeout or hold the pipeline lock
    on that account. The visible screen is incremental: each new chunk is applied once, a quiet
    poll reuses the cached tail, and a full render happens when an active pager is removed.
  - `pytest tests`: 596 passed, 0 failed, 0 skipped, 21 subtests passed
    (14 passed, 6 subtests in `tests/test_lan132_pager.py`). pyright `src tests`: 0 errors.
- **LAN-131 (Done)**: Merged on main as `727fc05` (PR #64). The wrapper lock regression copies `run_basic_all.ps1` and
  `_pipeline_lock.ps1` into a temp repo and launches that copy. It holds `<temp>/temp/recovery/pipeline.lock`
  and leaves `AION_DATA_ROOT` unset. Exit 3, `pipeline_busy`, and the absence of a `start` marker are
  still required, and the collector canary stays uncalled. Skip and stage logs must resolve inside the
  temp root and outside the source tree. Production wrappers are unchanged: repo root is still the parent
  of `$PSScriptRoot`, the lock path is still `temp/recovery/pipeline.lock`, exit 3 / 4 are unchanged,
  and there is no new path parameter. No Task Scheduler edit. `config/recovery.yaml` was not created.
  LAN-121 stays open. The coordinator stays undeployed. dev-05 is untouched.
  - `pytest tests`: 582 passed, 0 failed, 0 deselected, 15 subtests passed
    (43 passed, 7 subtests in `tests/test_lan130_recovery.py`). pyright `src tests`: 0 errors.
  - Source `temp/recovery/pipeline-skips.log` SHA-256 stayed
    `306f64ad36b997cf5996cca69b85a2cd8904312de8fe818638a68912a53b3b10` through those runs.
- **LAN-130 (Done)**: Merged on main as `78b48d7` (PR #62). Serial recovery coordinator is code and tests on main.
  Not deployed and not registered. No Task Scheduler task was registered or edited. The four daily names,
  02:30 / 03:30 / 04:00 / 04:15, time limits, and `StartWhenAvailable` are unchanged.
  Probe rules are unapproved. `config/recovery.example.yaml` has `approved: false` and empty targets.
  `config/recovery.yaml` does not exist and is not approved.
  LAN-142 (2026-10-19) was accepted as `READY_FOR_OPERATOR_DECISION`. Host, port, timeout, and
  fallback are not approved. That preflight is not a deploy approval.
  2026-10-15 was not backfilled. Not `READY_FOR_PRODUCTION`. Does not close LAN-121.
  The reader fix on main does not prove the live dev-05 pager miss is gone.
  - Shared OS lock: program-root `temp/recovery/pipeline.lock` is an inheritable `CreateFileW` exclusive handle.
    The four wrappers and the coordinator (only while it runs one stage, in-process) use that file.
    `temp/recovery/coordinator.lock` is a separate singleton so two coordinators cannot both orchestrate.
    A lock conflict exits 3 before the normal `start` line and before stage Python. Exit 4 is fail-closed
    (lock error, local date change, probe, ambiguous artifacts, or still incomplete after a run).
    Exit 1 with a consistent full summary stays a complete batch and is not collected again.
    The PID note is diagnostic only. There is no 4-hour lock steal.
  - An open collection start, a second collection start, or meta without summary does not auto-run `--all`.
    Report and registration may be repaired once when the log has no open start and fewer than two prior starts.
    Stage commands do not pass a historical date or an all-days switch. `--watch` is bounded (300 seconds, 72 checks).
  - Review round 1 (PR #62, REQUEST_CHANGES) — P1: `run_watch` never returns exit 0 when the check
    budget runs out with stages pending. The default 72 x 300 s covers a 00:00 start through the 04:15
    registration with lock-retry margin. The last budget check never sleeps toward a target and then
    exits; every sleep is followed by a state check. Lock-exhaustion stays exit 3 `retries_exhausted`;
    any other pending work at exhaustion is exit 4 `checks_exhausted` with `pending_until` logged.
    Midnight still stops immediately (`date_changed`).
  - Review round 1 — P2: recovery stage runs persist stdout/stderr per stage in
    `logs/recovery-{stage}-{day}.log` (recovery begin/end lines plus the stage output), kept separate
    from the wrapper marker log the state machine parses; the coordinator log links them with
    `stage_output stage=... file=...`. An unopenable output log stops before the run
    (`stage_log_open_error`, no `start` marker, stage stays not_started); post-run log write failures
    record `stage_log_error` and stage completion still comes from artifact classification, so a log
    problem never marks an unfinished stage complete. Exit codes and exceptions pass through untouched.
  - Review round 2 (PR #62, REQUEST_CHANGES on head 1ff8063) — three blockers fixed. (1) An open
    `start` is no longer an unconditional permanent ambiguity: when another process holds the
    pipeline lock the stage is live, so the coordinator returns retryable exit 3 `stage_running`
    (a `skip=lock` line before any marker, watch sleeps an interval and re-reads); with the lock
    free the same open start is an orphaned crash and still stops exit 4 `start_without_exit`.
    (2) A stage log that exists but cannot be read (exclusive handle, bad encoding) is ambiguous
    `log_unreadable` for collection/report/registration, never an empty log, so a self-consistent
    stale summary can no longer make a stage look complete. (3) After taking the pipeline lock and
    before the `start` line or runner, the frozen business day is re-validated; a probe or lock
    window crossing local midnight stops `date_changed` without invoking the runner.
  - 582 tests pass (43 in `tests/test_lan130_recovery.py`). pyright `src tests`: 0 errors.
    Ops notes: `docs/ops-windows-recovery.md`.
- **LAN-127 (Done)**: Merged on main as `8d3f6b3` (PR #58). Collection CLI `--date` must be the collector's local today (`date.today()`).
  Omitted `--date` still passes `day=None`. A past or future date exits 2 in `main()` right after `parse_args`,
  before settings, license, inventory, SSH, and collect. No `--force-date` and no environment bypass.
  `collect_one` / `collect_batch` still accept a deterministic `day` for temp-root tests.
  Historical reports use `generate_daily_report.py` and do not re-collect devices.
  532 tests pass (13 in `tests/test_lan127_regression.py`), pyright 0 errors.
- **LAN-125 (Done)**: Merged on main as `8897656` (PR #55). No P0–P3, deduction, or command-table change.
  - B1 incomplete batch: a profile without summary backfills device status from `meta_<profile>.json` (core device with failed standard meta was `ok`/`healthy`, now `collect_fail` P0 / `collect_failed`).
  - B2 `command_failed` when the command the parser reads failed, including an ok command with no payload that falls through to a failed fallback. `inputs` lists only commands the parser actually reads.
  - B3 risk engine reads `recent_log_events` (all last-24h lines, newest first) instead of the 8-line display sample.
  - B4 Huawei S5720 fan Status kept as `state`, so `env_fan_fault` can fire for Huawei.
  - Review round 1: H3C `fans` stays `("fan",)`. `_parse_environment` does not read `environment` for fans (that output is the temperature table; 2026-10-11 `display environment` raw has no fan lines). Listing `environment` would hide a failed `display fan` whenever temperature collection succeeded. DPtech fan/power already fall back to `environment` and already declare it. H3C power falls back to `power_supply`. Huawei temperature falls back to `health`. Warning-level tests cover those paths.
  - Review round 2 (PR #55 `CHANGES_REQUESTED`): an ok command with empty output (`bytes == 0`) no longer suppresses `command_failed` when the parser falls through to a failed fallback (H3C `power` then `power_supply`, Huawei `temperature` then `health`, DPtech power/fans then `environment`). Suppression follows the command the parser reads, or a recorded environment `source`. Successful empty output (logs, no-info notices, an empty command the parser actually read) stays silent. 508 tests pass (25 in `tests/test_lan125_regression.py`), pyright 0 errors.
  - Review round 3: whitespace-only success (`bytes > 0`, `text.strip()` empty) is the same fall-through. New command meta field `nonblank` is `bool(text.strip())`. `bytes` stays the raw UTF-8 length. Missing `nonblank` keeps the round-2 `bytes` rule so historical meta is not reclassified.
  - Isolated offline replay of production day 2026-10-11, re-run after review round 3 (re-parse ok raw only, then report; no SSH; production `raw/` `data/` `reports/` `backups/` SHA-256 unchanged). `main` @ `5563d8b` replay matches the on-disk report (health 53, 8 risks, 14 `environment_unparsed`). This branch: health 41, 12 risks (extra `alarm_port_down` on dev-08/12/20, one `alarm_optical_rx_low` on dev-07), same 14 unparsed warnings plus 5 `command_failed` on H3C `alarm` (dev-14/15/17/18/19). Round 3 adds no further report delta: stored meta has no `nonblank`, and 0 of 229 ok standard commands were whitespace-only. 515 tests pass (32 in `tests/test_lan125_regression.py`), pyright 0 errors.
  - Review round 4: Huawei `_parse_alarms` reads `trapbuffer` into `trap_count`, but `_ALARM_INPUTS` did not declare it, so a failed `trapbuffer` stayed silent when `alarm_active` and `logbuffer` succeeded. `alarms.json` `inputs.traps` is now `["trapbuffer"]` alone (not a `logbuffer` fallback). `load_day` labels that section `Trap 缓冲`. Empty or whitespace-only success stays silent. Missing `nonblank` still uses the `bytes` rule. No command-table change, no P0–P3 or deduction change. H3C does not collect `trapbuffer` and does not declare it. 519 tests pass (36 in `tests/test_lan125_regression.py`), pyright 0 errors.
  - Round 4 offline replay (no SSH; production `raw/` `data/` `reports/` `backups/` SHA-256 unchanged, 30805 files). Re-parsed ok standard raw for 2026-10-11 and 2026-10-12, then generated the report with and without `inputs.traps`. Both days are identical across that cut: 2026-10-11 stays health 41, 12 risks, 14 `environment_unparsed`, 5 H3C `alarm` `command_failed`; 2026-10-12 is health 53, 8 risks, the same 14 + 5 warnings. All 11 Huawei `trapbuffer` commands on each day are `ok` with payload, so this round adds no production warning. Stored meta has no Huawei `trapbuffer` failure on any collected day. A temp-only edit of dev-02 (siblings left `ok`; `trapbuffer` set `ok=false`) emits one `Trap 缓冲` `command_failed` on both the 2026-10-12 meta (`nonblank` present) and the 2026-10-11 meta (`nonblank` absent).
- **LAN-123 (Done)**: Merged on main as `e6ab7b8` (PR #51). Cockpit SQLite concurrency and read-model hardening. Do not treat PR #51 as an open merge.
- **LAN-124 (Done)**: Merged on main as `27c8f92` (PR #53). Environment false-healthy fix and the LAN-121 Phase 2 follow-ups that landed in code. Open leftovers (F-4–F-9) are next-step notes, not an open ticket.
- **LAN-121 (Done in Linear 2026-10-20 00:13 +08:00; closed by the owner as stale after a long block)**: The "ticket left open" / "stays open" notes in this entry are history from before that close. Parser field corrections and doc alignment completed. The 2026-10-10 read-only Phase 2 pass on the 02:30 artifacts returned FAIL; follow-ups landed in LAN-124 (`27c8f92`). The same-evening supplementary serial rerun returned CONDITIONAL PASS (22/22 basic and standard, report/registration/index/API agree, dev-14/dev-15 `env_fan_fault`, Eth-Trunk excluded from Huawei error sums). Missed-window scheduler catch-up was not exercised and is not claimed fixed. At that point (2026-10-10) the ticket was left open. Report: `docs/archive/LAN-121-phase2-supplementary-2026-10-10.md`.
  - Phase 2 found no valid daily report for 2026-09-25 ~ 2026-10-08 (scheduler catch-up started all four jobs together; batches interrupted or failed; 10-08 report ran before data existed). Do NOT re-collect past dates (it would label today's device state with a past date). Optional report-only regeneration for 2026-10-08 awaits authorization.
  - Scheduled jobs (basic 02:30 -> standard 03:30 -> report 04:00 -> registration 04:15).
  - Phase 3 (2026-10-15, read-only, no rerun) on main `8897656`: **CONDITIONAL PASS** for the 2026-10-14 natural chain. Order held with no overlap (Basic 02:30:01–02:39:05 exit 1, Standard 03:30:01–03:33:22 exit 0, report 04:00:01–04:00:03 exit 0, registration 04:15:01–04:15:02 exit 0). Basic 21/22 because dev-05 `show running-config` idle-timed out at 300s; the device is tag `critical`, so the report has P0 `collect_fail` plus P1 `backup_missing` and the read model status is `collect_failed`. Standard 22/22. Health 18, 13 risk rows, `risk_total` 10 devices. dev-14/dev-15 `env_fan_fault` and Huawei Eth-Trunk exclusion still hold. Registration, `day_index`, and `assemble_day` match `analysis.json`. Cockpit HTTP was not opened in that pass (`127.0.0.1:8766` was down; the API wrapper rebuilds the index, so it was not started). The 2026-10-15 Basic run finished 22/22 at 02:34:06, then Windows Update rebooted at 02:59 and 03:01; Standard, report, and registration did not run and `StartWhenAvailable` did not catch them up by 13:55. That gap was not backfilled. Ticket stays open. Report: `docs/archive/LAN-121-phase3-2026-10-14.md`.
  - Follow-up the same day, still no code, task, or production-data change (`docs/archive/LAN-121-phase3-followup-2026-10-15.md`). Cockpit API and rendered pages for 2026-10-14 were checked on an isolated copy (`AION_DATA_ROOT` under `temp/`, not `run_cockpit_api.ps1`). Overview, day, history, device detail, risk rows, and html/xlsx export match `analysis.json`. dev-05 stays `collect_failed` / P0. Production `data/cockpit.sqlite` hash unchanged. At 16:46 the three missed tasks still had `NumberOfMissedRuns=1` after the 08:59 logon; their daily triggers have no end boundary and no repetition. Do not enable catch-up on all four tasks. dev-05's 2026-10-13 and 2026-10-14 idle timeouts are kept; the success on 2026-10-15 does not identify the cause.
  - Phase 4 (2026-10-16, diagnosis only; no code, task, or production-data change). Report: `docs/archive/LAN-121-phase4-followup-2026-10-16.md`. Overall **CONDITIONAL PASS**. Isolated HTTP on `127.0.0.1:8767` (`--root` under `temp/`, copied sqlite, no index rebuild) and a headless Chrome render of 2026-10-14 match `analysis.json`: health 18, `risk_total` 10 devices, 13 risk rows, dev-05 `collect_failed` / P0 `collect_fail` plus P1 `backup_missing`, dev-14/dev-15 `env_fan_fault`. Production sqlite SHA-256 unchanged (`a454747ee3f6f7faa70ab476a8c23e026785e57ca7997c9402521a7b350ca5be`). 2026-10-15 stays Basic-only. Standard, report, and registration still have `NumberOfMissedRuns=1` at 2026-10-16 00:23, after the 08:59 logon. A temporary one-shot task (`AI-OM-LAN121-TEST-20261016`) did not start and was removed; that test is not the reboot-then-later-logon case. That pass left the dev-05 cause unresolved. Serial recovery was not run. Ticket stays open.
  - Same-day addendum, still no code or task change (`docs/archive/LAN-121-phase4-followup-2026-10-16.md` section 10). The 2026-10-16 natural chain ran after that check: basic 02:30:01–02:39:09 exit 1 (21/22, dev-05 only), standard 03:30:01–03:33:22 exit 0 (22/22, including dev-05), report 04:00:01–04:00:03 exit 0, registration 04:15:01–04:15:02 exit 0. Report health 18, `CRITICAL`, 13 risk rows, `risk_devices` 10; dev-05 is again P0 `collect_fail` plus P1 `backup_missing`. The basic log also printed one ed25519 signature exception on dev-03; that device's commands then completed, and the batch failure list contains only dev-05. Stored `show running-config` partials for 2026-10-13, 2026-10-14, and 2026-10-16 share one 595-byte trailer after `--More(CTRL+C break)--`. The trailer is 24 backspaces, 24 spaces, 24 backspaces, then the angle-bracket prompt padded to the 200-column PTY width. `_paging_more_span` only inspects the last 512 bytes, and this token ends 595 bytes before the buffer end, so no page-continue space is sent. `_looks_like_prompt` rejects the line while the More text is still present, because backspaces are not applied before the check. Applying those backspaces makes the prompt check true. Earlier pages did advance: each failure buffer has 48 backspace runs of length 24 whose More tokens were already stripped. The 2026-10-15 success file is cleaned output and does not keep this trailer. No new SSH session. The idle timeout is this recognition miss. The bug is not patched. Do not re-collect past dates.

---

## 2. Core Invariants (Non-Negotiable Rules)

1. **Zero-Model Runtime**: Daily inspection, reporting, registration, and cockpit execute via deterministic Python scripts. Zero LLM calls in production runtime.
2. **Offline Single-Windows Deployment**: Collector, filesystem data store (`raw/`, `data/`, `reports/`, `backups/`, `logs/`), and cockpit API run on a single Windows machine. No external network or SaaS dependencies.
3. **Read-Only SSH Credentials**: Only read-only commands (`display`, `show`) allowed. Configuration modifications or `save` commands strictly forbidden.
4. **Strict Host Key Policy**: Strict verification via TOFU (Trust On First Use) or reject on mismatch. Host key checks must never be bypassed.
5. **Basic Profile Frozen**: Basic command table is locked (`docs/profiles.md`). No additions permitted.
6. **Paramiko Client**: Pinned to `>=3.5,<4`. No Netmiko, no ntc-templates.
7. **Derived SQLite Cockpit Index**: `data/cockpit.sqlite` is strictly a derived read cache. Filesystem is the single source of truth.

---

## 3. Active Decisions (Phase 6)

### Decisions (2026-10-27, ticket status registration — no Linear ticket)

- User-requested registration correction. No code, test, profile, command-table, threshold, or
  scheduling change. No collection, no device SSH, no Task Scheduler edit.
- LAN-151 was still recorded as "this branch, not merged" although it is on main as `8ac01d4`
  (PR #94, merged 2026-10-23). LAN-149 was recorded the same way although its squash merge is
  `0f6a474` (PR #90, merged 2026-10-26). The status lines here and both `CHANGELOG.md` entries
  now say merged.
- LAN-121 is Done in Linear since 2026-10-20 00:13 +08:00 (moved from In Review). The owner
  confirmed on 2026-10-27 that it was closed on purpose: it stayed blocked for a long time and
  became stale. Its open acceptance items are not carried forward by this note. Earlier entries that say "LAN-121 stays open" are history and were not
  rewritten. `AGENTS.md` named LAN-121 as the active ticket; it now names LAN-152
  (architecture research), which the owner confirmed is the work in flight and which is now
  In Progress in Linear. LAN-110 is still Todo.
- The Linear project AI-OM-Platform was set to Completed on 2026-10-18 while LAN-152 and
  LAN-110 were open. It is back to In Progress, and its summary no longer says that
  LAN-123 / PR #50 is unmerged (LAN-123 is Done as `e6ab7b8`, PR #51).

### Decisions (2026-10-21, wiki refresh and video removal — no Linear ticket)

- User-requested housekeeping. `droid-wiki/` was updated incrementally to the merged state of
  main (`d007dd5`): new `systems/recovery.md` page, refreshed statistics, current CI /
  pipeline-lock / recovery wording, stale `.cursorignore`/`.vscode` references removed, and the
  two remaining ticket citations stripped from pages. `.wiki-meta.json` page order updated
  (59 pages). No code, profile, command-table, threshold, or scheduling change. No collection,
  no device SSH, no Task Scheduler edit.
- The committed `droid-wiki/video/` files (`overview.mp4`, poster, two caption tracks) and the
  local gitignored `.factory/video/` build workspace were deleted. The overview video is
  postponed to project wrap-up. This supersedes the 2026-10-16 curation note that kept the
  video snapshot.
- Registration correction: LAN-147 was still recorded as "this branch, not merged" while its
  squash merge is on origin/main as `d007dd5` (PR #87). The `PROGRESS.md` status line and the
  `CHANGELOG.md` entry now say merged. LAN-121 stays open.

### Decisions (2026-10-19, LAN-143)

- LAN-130 is on main at `78b48d7` (PR #62). LAN-131 is `727fc05` (PR #64). LAN-132 is `ad25ff4`
  (PR #66). Those three are merged. LAN-121 stays open. The LAN-132 reader tests do not prove
  the live dev-05 pager miss is gone.
- `StartWhenAvailable` on the four daily triggers is not safe serial recovery and does not promise
  an ordered catch-up. The 2026-10-15 standard, report, and registration stages stayed missed.
  The Task Scheduler operational log was disabled, so no event states an engine reason.
  Do not write the empty `EndBoundary` as a proven skip cause.
  Same-second starts on 2026-09-25, 2026-09-26, and 2026-10-08 are the overlap record.
  Those starts predate the pipeline lock.
- A lock conflict exits 3 and skips that stage. It does not queue the stage to run next.
- The coordinator is not registered. `config/recovery.yaml` is not created and not approved.
  LAN-142 found no safe office anchor. This documentation change does not authorize registration,
  a Task Scheduler edit, a manual recollection, or a 2026-10-15 backfill.

### Decisions (2026-10-18, LAN-132)
- Pager and prompt checks share one visible screen from `_terminal_visible`. Do not widen
  `_SCAN_WINDOW` to hide a marker the device has already erased. Deleting backspace characters
  leaves the More text on the line, so the prompt check still fails; the cells have to be overwritten.
- The read loop applies each new chunk to the existing screen. A quiet 20ms poll reuses the
  cached tail and does not walk the buffer again. Removing an active pager is the read-loop
  path that materializes the whole screen.
- The idle deadline is checked inside the ready-chunk drain. Control-only echoes do not refresh
  the timer and must not keep the drain running past it.
- No hostname, address, or device branch. Do not change `config_command_timeout` or `max_more_pages`.
  Passing the synthetic reader tests does not close LAN-121 and does not prove the live device.

### Decisions (2026-10-16, LAN-130)
- The pipeline mutex is a kernel exclusive file handle at program-root `temp/recovery/pipeline.lock`,
  shared by the four daily wrappers and by the recovery runner. The coordinator singleton is a different file,
  `temp/recovery/coordinator.lock`. This replaces the LAN-129 idea of stealing a PID file after 4 hours.
  The handle is inheritable, so a live Python child keeps the lock after the PowerShell parent exits.
- The coordinator does not spawn the wrappers. That would try to take the same lock and deadlock.
  It holds the pipeline lock, re-reads the day, and runs the stage scripts in-process. If the artifacts
  are already complete it skips. If they are ambiguous it stops.
- A second collection `start` is always ambiguous, because `--all` would overwrite that day's `raw/` and `data/`.
  Report and registration only rewrite derived files, so one repair is allowed when every earlier start
  already has an exit and there has not already been a second start. After that run, reclassify and stop
  if the stage is still not complete.
- `config/recovery.yaml` is gitignored. The committed example is unapproved and has no targets.
  Missing or unapproved rules fail closed and do not call the probe function. No office address is stored in Git.
  A waiting check and an already-complete check do not probe.
- Not registered with Task Scheduler. Do not enable catch-up on the four daily tasks. Do not add `EndBoundary`.
  Do not backfill 2026-10-15. Not `READY_FOR_PRODUCTION`. LAN-121 stays open.
- Pitfall: a wrapper lock test must copy `run_basic_all.ps1` and `_pipeline_lock.ps1` into a temp
  repo and hold that repo's `temp/recovery/pipeline.lock`. Leave `AION_DATA_ROOT` unset for the child.
  Executing source-tree `scripts/run_*.ps1`, or holding source-tree `temp/recovery/pipeline.lock`,
  can make a real daily stage exit 3 and append source-tree `temp/recovery/pipeline-skips.log`.

### Decisions (2026-10-16, repo cleanup & wiki curation — no Linear ticket)
- Removed: empty `dashboard/` and `topology/` placeholder dirs (`.gitkeep` only, zero references;
  `docs/conventions.md` never listed them) and `scripts/cloud-agent-install.sh` (zero references,
  Linux `.venv/bin/` paths, abandoned platform-server design). No `aion` code changed.
- `droid-wiki/` is hand-curated to be architecture-focused: `lore.md` deleted (ticket chronicle);
  every specific `LAN-NNN` / `PR #NN` citation stripped from the remaining pages with the behavior
  statements kept; `background/design-decisions.md` Record cells cite durable docs only; stale
  rows for deleted files removed. `.wiki-meta.json` consistent at 58 pages. Commit-subject
  examples use a generic `LAN-NNN` placeholder.
- Pitfall: a future `/wiki` regeneration may re-introduce the lore section and ticket citations;
  re-apply this curation afterwards. The committed `droid-wiki/video/` files stay a snapshot of
  the pre-curation wiki.

### Decisions (2026-10-16, agent tooling cleanup — no Linear ticket)
- Primary tool is Factory Droid. `.devin/config.json` and `.vscode/` are deleted from the repo and
  fully gitignored; the repo keeps no shared IDE config. Type analysis stays on root
  `pyrightconfig.json`; the interpreter is the program-root `.venv`.
- `docs/conventions.md` section 4 rewritten for the Factory era: the ignore table now covers
  `.gitignore` and `.markdownlintignore` only. `.cursorignore` / `.cursorindexingignore` were
  deleted 2026-10-10; the AI-visibility guardrails are `.gitignore` + read-only account discipline
  + Droid Shield.
- Kept: `.agents/skills/verify-cockpit/` (Droid compatibility path, active in sessions) and the
  markdownlint configs (`.markdownlint.json`, `.pymarkdown.json`, `.markdownlintignore`).
- Pitfall: generated `droid-wiki/` pages still mention `.vscode`/`.devin` as a snapshot; regenerate
  the wiki instead of hand-editing those pages.

### Decisions (2026-10-16, scripts housekeeping — no Linear ticket)
- `scripts/check_markdown_line_length.py`: YAML frontmatter must open with `---` on line 1 and close
  with a matching `---`; any other `---` is a horizontal rule and body lines around it are checked.
  Previously a leading `---` rule opened a fake frontmatter block and hid every line up to the next
  `---` (section separators in `CHANGELOG.md` / `PROGRESS.md`).
- Effect at fix time: 308 over-limit lines over the lint paths, was 225; 83 hidden violations
  surfaced (`CHANGELOG.md` 67, `PROGRESS.md` 60, `AGENTS.md` 3, `PROJECT.md` 2, `docs` 176).
  Re-wrapping is an optional follow-up; the lint stays a non-blocking gate.
- Regression: 7 tests in `tests/test_lint_markdown_line_length.py`; pyright 0 errors.

### Decisions (2026-10-16, repo housekeeping — no Linear ticket)
- `.gitignore` now excludes `.factory/settings.local.json`, `.factory/artifacts/`, and `.factory/video/`
  only. `.factory/` itself is NOT blanket-ignored: per Factory docs it is the project-level Droid
  config home, and team-shared `.factory/skills/*/SKILL.md`, `.factory/settings.json`, and
  `.factory/output-styles/` remain committable for future use.
- The ignored paths cover the 2026-10-15 wiki-video build workspace
  (`.factory/video/wiki/ai-om-platform/`: Kokoro TTS models ~160 MB, `node_modules/`, `.tts-venv/`,
  wav/mp4 intermediates) plus machine-local settings overrides. Nothing under `.factory/` was ever
  committed.
- Pitfall: do not add `.factory/` as a whole to `.gitignore`; a future `.factory/skills/` or
  `.factory/settings.json` would silently stay untracked.
- The final rendered overview stays at `.factory/video/wiki/ai-om-platform/out/overview.mp4`; archive
  it outside Git if needed. Wiki markdown pages remain committed under `droid-wiki/`.

### Decisions (2026-10-12, LAN-127)
- Production collection (`scripts/collect.py` and `collect_basic.py`) accepts `--date` only when it equals local today.
  The check is `date.today()` through `_local_today()`: local calendar day, not UTC, not the device clock.
  Omitted `--date` still passes `day=None` into collect, which applies that same default.
  Past and future dates exit 2 in `main()` immediately after `parse_args`,
  before settings, license, inventory, SSH, and collect.
  No `--force-date` and no environment bypass.
- `collect_one` / `collect_batch` still accept an explicit `day` for a deterministic date under a temp root.
  Do not backfill historical raw through the production CLI.
  Rebuild a historical report with `generate_daily_report.py` from data already on disk.
- Pitfall: `datetime.now(timezone.utc).date()` is the wrong clock near local midnight.
  `datetime.date.today` is immutable on Python 3.11 and cannot be patched; tests replace `_local_today`.

### Decisions (2026-10-11, LAN-125)
- No summary for a profile → device row status comes from a readable `meta_<profile>.json`: `success is True` → `ok`, anything else → `fail` (existing `collect_fail` rule: core/critical P0, else P1). Summary rows still win when the summary exists, even if the meta is newer (single-device rerun not reflected; audit B7, open). Meta stating another `profile` or unreadable JSON is not used. `inspected[].basic_status_source` / `standard_status_source` = `summary` / `meta` / null. Replaces the LAN-108 "do not backfill device rows from meta" rule (user decision).
- Standard parsers write `inputs` into `environment.json` (`power`/`fans`/`temperature`), `alarms.json` (`alarms`/`logs`, and Huawei `traps`) and `clock.json` (`ntp`): the logical command names (`meta.commands[].name`) each section reads, including a fallback only when the parser actually uses it. H3C fans read `fan` only (`environment` is temperature). H3C power reads `power`, then `power_supply`. Huawei temperature reads `temperature`, then `health` (LAN-148 refined this: `health` is read only when it holds temperature rows; a CPU/memory-only `health` leaves `inputs.temperature` as `temperature` alone). Huawei `trapbuffer` is its own `traps` input, not a fallback of `logbuffer` or `alarm_active`. DPtech power and fans read their own command, then `environment`. A test asserts every declared input exists in that vendor's command table and that every parser read which is also a command-table name (except stack/HA/clock display) is declared. Warning tests assert `command_failed` itself (fallback success emits none; every real input failed emits the warning). Only `meta_standard.success is True` devices are checked; old JSON without `inputs` emits nothing.
- `command_failed` (file `meta_standard.json`) fires when the command the parser reads failed: every attempted input is `ok=false`, or an earlier input is ok with no payload and the fallback the parser selects failed. Payload is `nonblank` (`bool(text.strip())`) when that field is present; whitespace-only output is not payload even if `bytes > 0`. `bytes` remains the raw UTF-8 length. Old meta without `nonblank` keeps the `bytes` rule (`bytes == 0` falls through; missing `bytes` still treats `ok` as usable) and is not re-read as whitespace. An ok command with payload, a recorded environment `source`, or a successful empty read (the parser stopped on an ok command, including empty or whitespace-only logs and "There is no … information") does not fire. Visibility only, same outcome rules as other parse warnings. Mutually exclusive with `environment_unparsed` (that one needs a source).
- `filter_recent_lines` returns `RecentLogs` (newest first by parsed time). `recent_log_sample` = first 8 for display; new `recent_log_events` (cap 200) feeds `load_day` → `risk_engine`; `load_day` falls back to `recent_log_sample` for old JSON. Expect more `alarm_port_down` / optical rows on devices with more than 8 recent lines (especially H3C, whose logbuffer is oldest first).
- Huawei S5720 `display fan` Status → `fans.items[].state`; S12700E rows have no status column and keep `state: null` (no guessing from Register/speed).
- Pitfall: collect passes only ok outputs to parsers, so a failed optional command looks like empty output. Any new section must declare its `inputs`, or its command failures stay silent.
### Decisions (2026-10-10, LAN-121 supplementary validation)
- A same-day production rerun overwrites that date under `raw/`, `data/`, `reports/`, and `backups/`. Copy and hash the morning artifacts first (`temp/lan121-phase2-supp/morning-20261010/`, 694 files). Do not recollect past dates.
- `day_index.risk_total` counts devices with a P0–P3 rollup, not risk rows. On this run: 9 risk rows, 6 devices, health 50.
- Manual serial wrappers do not prove `StartWhenAvailable` catch-up. On this date the four tasks had no lock.
  Do not start them together, and do not mark that risk fixed without a separate ops decision.
  The pipeline lock landed later (`78b48d7`); a conflict skips the stage (exit 3) and is not ordered recovery.
  See the 2026-10-19 note.

### Decisions (2026-10-10, LAN-124)
- Environment power/fan items with state Fault/Fail/Abnormal/Error emit `env_power_fault` / `env_fan_fault` risk rows (P1, deduction 8). `Absent` state/online is excluded; `env_power_fault` is suppressed when the same device already has `alarm_power_fault`. This consumes `environment.power`/`environment.fans`, which previously had no downstream consumer (dev-14/15 showed `healthy` for 42 days with `State : Fault`).
- `environment.<section>.source` now names the outputs key that carried output (`power`/`power_supply`/`fan`/`temperature`/`health`/`environment`); it is `None` for empty output, a "There is no <x> information" notice matching the section kind, or text where every non-blank line is such a notice — a notice for a different section does not suppress this one (`env_source(kind=)`). `environment_unparsed` parse warnings fire when source is set but `count == 0` — visibility only, not scored.
- `inspected[].outcome` is `risk` when the device has risk rows, else `parse_warning` when it has device-level parse warnings, else `ok` — the three are mutually exclusive (risk wins). `counts` gains `parse_warning_devices`/`risk_devices` and `charts.outcome` a trailing `parse_warning` slice; `ok_devices` excludes warning-only devices. No deduction change.
- `too many parameters` added to shared `CLI_REJECT_PHRASES` (Huawei `Error:Too many parameters found at '^' position.` now marks the command not-ok).
- Huawei `error_in_sum`/`error_out_sum` exclude `Eth-Trunk*` logical rows only; trunk rows still count in up/down totals and the interface sample.
- Pitfalls: `environment.fans` was parsed but never consumed before this change — always wire new parsed fields into load_day/risk or they are dead signal. Remaining unparsed formats (F-4: S9810, S5120 `SlotNo`/PowerID tables, S5120-SI hotspot without slot, AC6005, USG9560, S5130S `PowerID`) intentionally still emit `environment_unparsed` — the warning is the guardrail, not a parsing regression.

### Decisions (2026-09-28, LAN-121)
- Huawei active alarms `max_severity` extracted from structured rows; DPtech lacks alarm command (kept as null). Scoring adheres to raw alarm text without altering P0-P3 definitions.
- Huawei `interface brief` sums `inErrors`/`outErrors` only when columns exist in header; null otherwise.
- DPtech power status `Abnormal` preserved and recorded as faulty in registration sheet (not treated as empty slot).
- Risk engine deductions strictly decrement `deduction`; unused CPU/memory percentage aliases removed.
- DPtech temperature anomaly default unified with `thresholds.temp_abnormal_c` (70°C). Parsers do not read `settings.yaml`.
- Do not collect when disconnected from office network. Catch-up procedure must run sequentially (basic -> standard -> report -> registration) rather than concurrent startup.
- `.cursorignore` excludes `config/license.json`.

### Decisions (2026-09-22, LAN-109)
- On command idle timeout, `SSHError.partial` retains buffer received by `_read_until_prompt`.
- Buffer truncated to 65536 UTF-8 bytes and written to raw file with `[collect error]`. `bytes` records truncated length. Failed commands never write to `backups/`.

### Decisions (2026-09-22, LAN-108)
- When `summary_<profile>.json` is missing but `meta_<profile>.json` exists for the day, profile batch status is marked as "incomplete".
- When both are absent, marked as "not collected". Uncollected devices remain in `data` column.

### Decisions (2026-09-22, LAN-107)
- `_read_until_prompt` pagination echoes (CSI/ESC, C0 controls, padding spaces, backspaced bytes) do not refresh the idle timer. True payload bytes refresh `config_command_timeout` (default 300s). Accommodates slow continuous config streams without wall-clock limit.

### Decisions (2026-09-22, LAN-112)
- Six `scripts/run_*.ps1` wrappers decouple Windows PowerShell 5.1 `$ErrorActionPreference = Stop` from stderr `2>&1`. Batch execution continues on non-fatal stderr, using `python -u`. Exit code equals Python exit code.
- `run_registration_daily.ps1` still rebuilds index if generation logged stderr but exited with code 1.

### Decisions (2026-09-18, LAN-74)
- Offline license check hook: `config/license.json` (gitignored) + `config/license.example.json`. Default `license.required=false`. Offline date check only (`expires >= today`). No online activation, no hardware binding.

### Decisions (2026-09-18, LAN-72)
- Program root and data root separation via `aion.config.resolve_data_root()`. Default fallback: `AION_DATA_ROOT` -> `paths.data_root` -> repo root.

### Decisions (2026-09-18, LAN-73)
- Machine migration documented in `docs/ops-windows-migrate.md`. Requires only git clone, Python venv, and copying runtime data directories.

---

## 4. Completed: LAN-123 Cockpit Concurrency & Memory Optimization

### Summary & Core Decisions (2026-10-08, LAN-123 Follow-up Hardening)
1. **Transient Lock vs Confirmed Corruption Isolation (P0)**: Differentiated transient lock contention (`database is locked`, `database is busy`, `SQLITE_BUSY`, `SQLITE_LOCKED`) and non-corruption operational errors (disk I/O, disk full) from confirmed SQLite corruption (`_is_confirmed_corruption`) in `connect_index()`. Destructive recovery (`_remove_db_files()`) is strictly reserved for confirmed corruption; all other errors propagate safely without deleting the database.
2. **Analysis Syntax vs Structural Validity & Parse Warnings Contract (P1)**: Implemented strict structural validation in `is_valid_analysis()`. Aligned validator with the real `collect_parse_warnings()` producer contract: legitimate profile/summary-file parse warnings (`device_id=""`) require a non-empty string `profile` discriminator (e.g. `"basic"` / `"standard"`), rejecting malformed empty-device warnings lacking a profile field to prevent silent drops during projection. Device-level warnings strictly enforce non-empty string IDs, and malformed entries (None, non-string, missing `device_id`, whitespace-only) fail closed. Malformed payloads such as `{}`, `{"inspected": "bad"}`, `{"risks": 123}`, and `{"parse_warnings": "invalid"}` are rejected, setting all summary risk counts and health scores to `null` to prevent false `0-risk` or false `healthy` statuses.
3. **Non-Destructive V1 -> V2 Migration (P1)**: Refactored `_ensure_schema()` to perform in-place column additions via `ALTER TABLE ... ADD COLUMN` instead of dropping tables. Normal single-day `--date` rebuilds preserve all historical indexed days without data loss.
4. **Derived Index Projection Validation & SOT Fallback (P1/P2)**: `assemble_day()` rigorously validates device projection integrity (query success, required columns, valid JSON dict/list structures). Any malformed projection triggers immediate fallback to filesystem Source of Truth (`analysis.json`), stripping unverified index risk levels only when filesystem analysis is present while preserving recorded index risk levels when filesystem analysis is absent, preventing P0/P1 degradation to healthy.
5. **SQLite Concurrency & WAL Boundary**: `PRAGMA journal_mode=WAL;` and `PRAGMA busy_timeout=5000;` on writable connections in `connect_index()`. Strictly prohibited setting `journal_mode=WAL` on read-only connections (`open_index_readonly()`) which triggers readonly database write errors. Read-only connections configure `busy_timeout=5000`.
6. **Handle Leak Elimination**: Ensured explicit `conn.close()` on all SQLite error handling paths in `open_index_readonly()` and `connect_index()`, including retry schema creation failures, eliminating Windows file locking (`PermissionError: WinError 32`).
7. **Lazy Loading without Contract Loss**: `/api/day`, `/api/overview`, and `/api/history` (`assemble_day`) default to `load_details=False`, serving completely from SQLite index when valid. Retained full `risks` events in `/api/day` devices via index projection to preserve API contracts. Enabled on-demand full loading for device details (`/api/device/{id}`, `load_details=True`). Reused shared read-only connections across date spans in `assemble_history` and `assemble_device_history`.
8. **Regression Suite**: Expanded to 35 focused tests in `tests/test_lan123_regression.py` covering parse warnings producer/consumer contract (Cases A-K including discriminator verification, mixed fail-closed, and projection bleed checks), readonly mode, connection cleanup, transient locking, confirmed corruption recovery, non-corruption error propagation, malformed analysis, v1->v2 migration preservation, malformed projection fallback, lazy loading, shared connections, and risk semantics (all 452 tests pass, pyright 0 errors).

---

## 5. Next Steps

1. LAN-121 is closed (stale, 2026-10-20). Its last state, kept for the operational rules below:
   Phase 4 is CONDITIONAL PASS
   (`docs/archive/LAN-121-phase4-followup-2026-10-16.md`). Isolated cockpit HTTP and
   the rendered pages for 2026-10-14 pass. Section 10 identifies the dev-05
   idle timeout: the pager erase was not treated as a finished prompt.
   LAN-132 is on main and renders the visible screen before that decision. Synthetic tests
   do not prove the live device. Do not backfill
   2026-10-15. Do not treat missed-window catch-up as fixed.
   `StartWhenAvailable` is already set on the four daily tasks and is not ordered recovery.
   Do not add `EndBoundary` to force a release. The recovery coordinator is on main and is
   not registered. Serial recovery was not run.
   Do not re-collect past dates.
2. Decide on report-only regeneration for 2026-10-08 (LAN-121 Phase 2 plan); no historical re-collection.
3. **LAN-124 leftovers (ticket Done, not reopened)**:
   - F-4 parser coverage: H3C S9810 `Fan-tray`/`PowerID`/chassis temperature,
     S5120 `SlotNo` temperature, S5120-SI `hotspot` without a slot column, and
     S5130S `PowerID` are parsed on main. Huawei AC6005 `Slot 0: Fan 0 is normal.` /
     `PWRI` / sensor-name temperature, and USG9560 `Slotid` / `No Present mode State`,
     are parsed on main (LAN-148, `38208d9`). A CPU/memory `display health`
     table is not a temperature source. Other unrecognized environment text still
     emits `environment_unparsed`.
   - F-5 (closed on this branch, LAN-149): the H3C multi-chassis `display alarm` header (`Chassis Slot CPU Level Info`) is not counted as an active alarm, and rows are read with the header's own columns, so `max_severity` is set. The fixture is the sanitized 2026-10-22 S9810 capture `tests/fixtures/h3c_s9810_standard/alarm.txt` (one data row, `ERROR`). Risk scoring is unaffected (alarm_text still classifies the row).
   - F-6 `alarm_max_severity` is loaded but still unused by scoring.
   - F-8: `StartWhenAvailable=True` is set. Same-second starts on 2026-09-25, 2026-09-26, and 2026-10-08
     overlapped, and those starts predate the pipeline lock. The four wrappers now take
     `temp/recovery/pipeline.lock` and exit 3 on conflict. That skip is not ordered recovery.
     The coordinator is not deployed. Do not add `EndBoundary`. This note is not approval to catch up.
   - F-9 cockpit shows P1 as 中风险 while the report says HIGH — copy/mapping review pending.
   - Ops: physically inspect the dev-14/dev-15 FAN1 fault found by this fix.
4. **LAN-125 follow-ups (not in this fix)**: devices an interrupted batch never reached have no `meta_<profile>.json` and still get no row status (needs inventory-based eligibility in analysis); single-device rerun vs summary (audit B7); trend `resolved` when today's source failed (B6); `alarm_text` power/fan "failed" keywords (B5, P-level decision); S12700E fan fault semantics and Huawei `NotSupply` meaning (need live raw / ops decision). The 2026-10-11 replay is done and is not a merge.

## 6. Done-index rows moved from PROGRESS.md (2026-10-31)

| Ticket | Main commit | PR | Summary |
| --- | --- | --- | --- |
| LAN-123 | `e6ab7b8` | #51 | Cockpit SQLite concurrency, read-model memory |
| LAN-121 | — | — | Closed in Linear 2026-10-20 as stale; operational rules kept in §3 |

## 7. Done-index rows moved from PROGRESS.md (2026-11-01)

| Ticket | Main commit | PR | Summary |
| --- | --- | --- | --- |
| LAN-127 | `8d3f6b3` | #58 | Collection `--date` must equal local today |
| LAN-125 | `8897656` | #55 | False-healthy / fail-open paths closed |
| LAN-124 | `27c8f92` | #53 | Environment false-healthy fix |
| LAN-131 | `727fc05` | #64 | Wrapper lock regression isolated from the source tree |
| LAN-130 | `78b48d7` | #62 | Serial recovery coordinator (code only; not registered) |

F-9 (cockpit P1 label vs report HIGH) was resolved by LAN-155: `frontend/src/lib/status.ts` labels name the P level directly.
