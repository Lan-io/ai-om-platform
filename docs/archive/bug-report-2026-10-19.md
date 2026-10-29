# Bug report — 2026-10-19 health review (LAN-144)

Reviewed `origin/main` `9b87cbb68154edb047f252b49025a7516198d1cc` after a
fast-forward. No commit was made on `main`. Open PR #59 (`fix/LAN-121-pager`)
was left in place. This branch does not merge and does not close LAN-121.

Baseline on that tree, before these fixes:

- `pytest tests`: 596 passed, 21 subtests passed in 9.40s, exit 0
- `pyright src tests`: 0 errors, 0 warnings, 0 informations, exit 0

Device checks were offline. Stored `raw/`, `data/`, `reports/`, `backups/`,
and `logs/` for 2026-10-19 were read. No SSH session, no `--all`, no collector,
and no cockpit server was started.

## On-disk daily artifacts (read only)

2026-10-19 natural chain, all exit 0:

- basic 02:30:01–02:34:14, 22/22
- standard 03:30:01–03:33:20, 22/22
- report 04:00:01–04:00:03, health 53 / HIGH, 8 risk rows, 19 parse warnings
- registration 04:15:01–04:15:02, then `days=1 2026-10-19`

Optional `FAIL` lines in the collector logs are the alternate command of a
dual probe (`display brief interface`, `display irf`, `display stack`, and
the same pattern). The batch summary is still 22/22. Not a collect failure.

`days=1` is the daily wrapper calling `rebuild_cockpit_index.py` without
`--all-days`. `rebuild_index` upserts that one day and does not delete other
days. Not a wiped history.

`environment_unparsed` on S9810 / USG9560 / AC6005 / S5120 / S5130S, and
H3C `display alarm` `command_failed` on S5120 and S5130S, match the existing
F-4 note and the LAN-125 warning rules. They are not treated as healthy.

2026-10-15 still has no standard/report/registration products. That is the
recorded missed window. It was not backfilled.

## Findings

### B1 — DPtech ciphertext re-encode looks like a config change — fixed

Evidence: `src/aion/analysis/backup_continuity.py` masks Huawei `%^%#...%^%#`,
`$c$` / `$h$` / `$digit$`, `cipher`, and `password N`. It does not mask a
DPtech `%@%@` token. That token is one whitespace-delimited blob and often
contains `$1$` or `$8$`. The dollar rule then replaces only the inner slice,
so two encodings of the same command do not compare equal.
`docs/reporting.md` already says `unchanged` means the business text matches
after timestamps, lone `!` lines, banners, and ciphertext re-encoding, and
that a change must not open a risk row or move the health score.

On-disk proof, read-only, 2026-10-18 versus 2026-10-19 `.cfg` for dev-03,
dev-04, and dev-05. A weekday inside `%@%@...` (`Mon`–`Sun`) was deleted by
the timestamp pass before the token was masked, so the dollar rule then saw
a split blob. `analysis.json` marks all three `backup_status=changed`
(`backup_changed` 3). Health stays 53 because a change does not deduct.

Fix: mask `%@%@\S+` before the dollar rule and before timestamp stripping,
and drop the `Building configuration...` / `Current configuration:` preamble.
Lone `!` lines were already dropped. A real added command still counts as
`changed`. No P0–P3 or deduction change.

After that fix the cipher lines match. The same three files still differ by
exactly one leading space on some stored lines (dev-03: 181, dev-04: 176,
dev-05: 1). That residue is deferred below. An offline replay on a temp copy
therefore still reports `backup_changed` 3 and health 53. Production
`analysis.json` was not rewritten.

### B2 — H3C interface brief counts the second section's legend — fixed

Evidence: `parse_h3c_basic` in `src/aion/parsers/h3c_basic.py` sets `started`
on the first `Interface` header and then appends every later non-empty line.
A Comware brief prints route mode, then bridge mode. The second
`Brief information...`, `Link: ADM - administratively down...`, and the
Speed/Duplex/Type legend lines are therefore rows. `Link:` is classified
`admin_down` because the second token is `ADM`.

On-disk proof, re-parse of `raw/2026-10-19/dev-01/display_interface_brief.txt`
with the shipped function before this fix: `admin_down` 3, `other` 4, and the
sample contains `Brief information on interfaces in bridge mode:` and
`Link: ADM - administratively down; Stby - standby`. The same legend pattern
is in the stored `interfaces.json` sample for dev-01, dev-06, dev-17, dev-18,
and dev-19. `load_day` does not score these counts, so the health score does
not move. The structured totals are still wrong.

Fix: skip those legend and section banner lines. A real `Vlan15 ADM DOWN` row
stays `admin_down`.

### Deferred

- One leading space on some lines of the 2026-10-18 versus 2026-10-19
  DPtech `.cfg` files (dev-03, dev-04, dev-05) after cipher normalization.
  The space is in the stored backup bytes. Stripping indent would also hide
  a real block move, so the comparator still reports `changed` for that
  pair. Not folded into B1.
- DPtech pager recognition that is still the subject of open PR #59
  (`fix/LAN-121-pager`, `4a98843`). Main already has the LAN-132 visible-screen
  reader (`ad25ff4`). This review does not open a second pager fix and does
  not claim the live device. No SSH was used.
- `environment_unparsed` for the models named in the F-4 note, and H3C
  `display alarm` failures on S5120/S5130S. The warning is the intended
  "do not treat as healthy" path. Adding parsers or basic-profile commands
  is out of scope.
- 2026-10-15 missed standard/report/registration window. Not backfilled.
  Not a code defect in this tree.

### Not a bug

- `src/aion/ssh/client.py` on this main: LAN-132 already judges the pager and
  the prompt on the visible screen, re-checks the idle deadline in the drain,
  and feeds each chunk once. No further defect was proved here.
- `src/aion/vendors/`, `src/aion/profiles/`: command tables dispatch through
  the plugin registry. Optional unrecognized commands are the documented
  dual probes. basic stays frozen.
- `src/aion/parsers/` other than B2: Huawei Eth-Trunk error sums stay
  excluded. Huawei CPU on dev-02 is the current `CPU Usage : 5%`, not the
  historical max. H3C fan `State: Fault` on dev-14/dev-15 is a real
  `env_fan_fault`, not the old false-healthy path.
- `src/aion/analysis/` other than B1: P0–P3 and deductions match
  `docs/reporting.md`. `active_count > 0` is not promoted to P1. Planned
  shutdown, empty optics, and access half-duplex stay filtered. Huawei
  trapbuffer stays `inputs.traps`.
- `src/aion/report/`, `src/aion/registration/`: they render the analysis
  fields. No separate defect.
- `src/aion/cockpit/`: single-day rebuild does not delete other days.
  Export and static paths still reject `..`.
- `src/aion/recovery/`, `scripts/run_*.ps1`, `scripts/_pipeline_lock.ps1`:
  no new logic defect. Coordinator stays unregistered. No scheduler edit.
- `src/aion/cli.py`, `collect.py`, `storage.py`, `paths.py`, `config.py`,
  `inventory.py`, `license.py`, `cleanup.py`: date guard, atomic replace,
  inventory id checks, and retention tests still match the code.
- `tests/`: no test was weakened. New cases call `parse_h3c_basic` and
  `analyze_day(load_day(...))`.
- `AGENTS.md`, `PROJECT.md`: no line that is simply false against this tree.
- `PROGRESS.md` Phase 4 text that says the pager bug was not patched is the
  2026-10-16 record. The current LAN-132 section says the reader fix is on
  main. Left as history.
- `CHANGELOG.md`, `docs/profiles.md`, `docs/conventions.md`,
  `docs/ops-ssh-hostkeys.md`, `docs/ops-windows-*.md`: no additional false
  line found. `docs/reporting.md` ciphertext rule is the contract B1 now
  implements for `%@%@`. It was not rewritten.
