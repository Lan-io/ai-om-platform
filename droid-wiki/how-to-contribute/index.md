# How to contribute

How a change gets from a ticket to `main`, and what "done" means here. Code-level rules are on [Patterns and conventions](patterns-and-conventions.md); test layout on [Testing](testing.md); first-run setup on [Getting started](../overview/getting-started.md).

## Before you start

1. **Ticket.** Every product change has a Linear ticket (`LAN-NNN`). Linear is the spec, not Notion.
2. **Read only what the task needs.** `PROGRESS.md` for the current state, then the domain doc named in the `AGENTS.md` "Session Start" table (`docs/profiles.md`, `docs/reporting.md`, `docs/conventions.md`, `docs/ops-ssh-hostkeys.md`). Not the whole inventory, not `docs/archive/`.
3. **Check for other agents.** Grok, Factory Droid and Claude Code share the repo. Run `git status` and `git worktree list`; if the main checkout has someone else's work, use your own worktree and branch, and do not touch files another ticket is changing.
4. **Doc vs code conflict?** Report it. Code is the implementation truth, but do not silently pick a side.

## The cycle

```mermaid
flowchart LR
    T["Ticket"] --> B["Branch / worktree"]
    B --> R["Reproduce:<br/>failing test first"]
    R --> C["Smallest change"]
    C --> V["pytest + pyright"]
    V --> P["Replay real days offline<br/>if report output can move"]
    P --> D["PROGRESS.md + CHANGELOG.md"]
    D --> PR["PR, CI green"]
    PR --> M["Merge, update Linear"]
```

- **Minimal verifiable unit.** New capability goes one device end to end, then a second device of the same vendor, then the next vendor. No big multi-vendor script in one go.
- **New command?** Probe it read-only on one real device first (`scripts/probe_*_standard.py`), save the real output as a fixture with a `PROBE_RESULTS.md`, then add it to `src/aion/profiles/standard.py` as optional, then the parser. Never add to `basic`.
- **Offline replay.** Copy a data root, set `AION_DATA_ROOT` to the copy, re-parse `ok` raw files, regenerate the report, and compare with the original. Production hashes must not change. See [Debugging](debugging.md#offline-replay).
- **Never** run `--all`, widen concurrency, or send a configuration command to a device unless the owner asks.

## Commits and PRs

- Subject: `Fixes LAN-NNN: <what changed>` when the commit closes the problem, `LAN-NNN: <…>` for partial or record-keeping commits, `docs:` / `chore:` / `ci:` for unticketed housekeeping.
- Body: the cause and the boundary, including what did **not** change (for example "no P0–P3, deduction or command-table change").
- The only PR gate is CI (`.github/workflows/ci.yml`: pytest + pyright on `windows-latest`). Droid review is paid and on demand; do not write `@droid` in a title, body or comment unless the owner asks.

## Definition of done

From `AGENTS.md` ("任务交接闭环"):

1. Relevant and full tests pass; `pyright src tests` reports 0 errors.
2. A clear commit that names the ticket.
3. `PROGRESS.md` updated within its write budget (status board ≤ 150 lines: active ticket ≤ 5 lines while open; one row in "Recently Done" after merge; one line per new pitfall).
4. `CHANGELOG.md` entry at the top of `[Unreleased]`, ≤ 15 lines, technical English, ticket and boundary.
5. Linear status synced where needed.

A task is not closed until the docs are updated: the next agent starts cold and reads `PROGRESS.md` first.

## Review checklist

- Does a test reproduce the bug without the fix? Was any test changed to fit the implementation (not allowed) or deleted (not allowed)?
- Does the change move P0–P3 meaning, deductions or command tables? That needs an explicit decision.
- Are runtime trees (`raw/ data/ logs/ temp/ backups/ reports/`) out of the commit?
- Are the hard rules intact: read-only devices, inventory as the only device source, host keys verified, no banned dependency?

## Pages in this section

- [Testing](testing.md) — layout, regression map, CI, lint, integrity rules.
- [Debugging](debugging.md) — where the evidence is when something fails.
- [Patterns and conventions](patterns-and-conventions.md) — exit codes, layers, bytes at I/O, typing, naming.
