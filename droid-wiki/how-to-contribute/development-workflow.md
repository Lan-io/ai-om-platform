# Development workflow

Active contributors: LanPZ, Lan-io

## Purpose

This page describes the cycle a change goes through: ticket, branch, code, test, pull request, merge, doc sync. It
records what the history shows, not an ideal. The rules behind it are in `AGENTS.md` ("Development Approach") and
`docs/conventions.md` ("开发顺序"). The definition of done is on the [How to contribute](index.md) page.

## The cycle

1. **Ticket first.** Find or create the Linear ticket. Read `PROGRESS.md` and the domain doc for the task
   (see the table in `AGENTS.md` "Session Start").
2. **Branch.** Use a branch such as `fix/LAN-124` for anything non-trivial. Tooling-only `chore:` commits have gone
   straight to `main` in the past.
3. **Reproduce.** For a bug, write the test that fails first. `AGENTS.md`: "修 bug 优先补能复现问题的测试".
4. **Code.** Smallest change that fixes it. Keep vendor differences in the vendor registry and parsers, not in
   `if hostname ==` branches. See [Patterns and conventions](patterns-and-conventions.md).
5. **Test.** Run the module's regression set, then the full suite. See [Testing](testing.md).
6. **Replay if behavior changed.** For anything that changes what the report says, replay real days offline (below).
7. **Commit.** Subject names the ticket.
8. **Doc sync.** Update `PROGRESS.md` and `CHANGELOG.md` before the pull request is merged.
9. **Pull request and review.** Expect several rounds. Each round gets its own commit and a `PROGRESS.md` line.
10. **Merge, then sync Linear.**

## Minimal verifiable unit first

The development order in `docs/conventions.md` is:

1. Pick one device and get the whole common path working: connect, collect, save, basic parse.
2. Verify the framework on a second device of the same vendor.
3. Finish that vendor's parser.
4. Bring in the next vendor.
5. After basic froze, advance standard per `docs/profiles.md`: verify commands on a real device first, then write the
   profile and parser.

`AGENTS.md` forbids writing a full multi-vendor script in one go. The Phase 1 approach is still the default for any new
capability: make one device work end to end, then widen. Also do not run `--all` or raise concurrency unless the user
asks for it.

## Parser work: fixtures first

Parsers read real device output. Fixtures live under `tests/fixtures/` (13 directories such as `huawei_s5720_standard`,
`h3c_s5130s_standard`, `dptech_adx3000_standard`). The order is:

1. Capture real output from the device (read-only account, read-only commands).
2. Save it as a fixture. Do not invent or edit device output to make a parser pass.
3. Write or change the parser against it.
4. Add the assertion to the vendor test (`tests/test_huawei_standard.py`, `tests/test_h3c_standard.py`,
   `tests/test_dptech_standard.py` and the basic variants).

When a parser changes, check the matching vendor fixtures and regression tests (`AGENTS.md`, "Testing & QA"). See
[Parsers](../systems/parsers/index.md) and the per-vendor pages for [Huawei](../systems/parsers/huawei.md),
[H3C](../systems/parsers/h3c.md) and [DPtech](../systems/parsers/dptech.md).

## Verify commands on real hardware before profile entries

A new command does not go into a profile because the manual says it exists. The profile table in
`src/aion/profiles/` changes only after the command has been tried on a real device. The probe scripts do this:

- `scripts/probe_huawei_standard.py`
- `scripts/probe_h3c_standard.py`
- `scripts/probe_dptech_standard.py`
- `scripts/probe_dptech_adx_standard.py` (ADX; does not touch collect)

They are development-time tools. They are never in the runtime path. The basic profile is frozen (`docs/profiles.md`):
do not add alarm, stack or environment commands to it. Standard commands go to `src/aion/profiles/standard.py` after
verification. Details: [Profiles](../primitives/profiles.md) and [Collection](../systems/collection.md).

All probing is read-only. Never send a configuration command to a device, not even for a test. Never bypass host key
checks. See [SSH session](../systems/ssh-session.md).

## Commit messages

Observed subjects:

- `Fixes LAN-125: close remaining false-healthy paths`
- `Fixes LAN-127: reject non-today collection dates`
- `Fixes LAN-124: review round 1 - parse-pending outcome and scoped no-info notices`
- `LAN-121: record Phase 3 natural-schedule validation` (docs-only validation record)
- Earlier style: `LAN-109: ...` with a Chinese description of the behavior

Use `Fixes LAN-NNN:` when the commit closes the ticket's problem and `LAN-NNN:` for partial or record-keeping commits.
Put the cause and the boundary in the body: what changed, what did not (for example "No P0-P3, deduction, or
command-table change", as LAN-125 states in `PROGRESS.md`). Prefix `chore:` and `docs:` are used for non-ticket
housekeeping.

## Offline replay validation

For a behavior change in analysis or reporting, run it against real production days without touching a device.
LAN-125 is the model case:

1. Copy the data root to an isolated location and point `AION_DATA_ROOT` at the copy.
2. Re-parse the `ok` raw files only. No SSH.
3. Generate the report and compare with the one on disk and with `main`.
4. Confirm the production `raw/`, `data/`, `reports/` and `backups/` hashes did not change.

For 2026-10-11 the replay showed health 53 with 8 risks on `main` and health 41 with 12 risks on the branch, with the
extra risks explained. That comparison is recorded in `PROGRESS.md`. Re-run the replay after each review round that
could move the report. More in [Debugging](debugging.md) and
[Daily inspection workflow](../features/daily-inspection-workflow.md).

## Doc sync step

Before merge, add to `PROGRESS.md` (state, decisions, pitfalls) and `CHANGELOG.md` (Keep a Changelog entry). Use short
technical English. Cite the ticket and say where the change stops. If you touched behavior that `docs/*.md` describes
(CLI flags, exit codes, directory layout), update that doc too. Run the markdown lint if you edited Markdown
([Tooling](tooling.md)).

Related: [Getting started](../overview/getting-started.md), [Architecture](../overview/architecture.md).
