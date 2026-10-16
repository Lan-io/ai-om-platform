# How to contribute

Active contributors: LanPZ, Lan-io

## Purpose

This page explains how a change gets from idea to `main`, and what "done" means in this repository. For the code-level
rules (types, bytes at the SSH boundary, one source of truth per fact) see
[Patterns and conventions](patterns-and-conventions.md). For the first-run setup see
[Getting started](../overview/getting-started.md).

## How work is picked up

Every change starts from a Linear ticket (`LAN-XXX`). The ticket is the task spec. Notion is not. `AGENTS.md` says so
directly: "任务规格以 Linear 为准，不以 Notion 为准". The commit subject, the regression test file and the
`PROGRESS.md` entry all cite the same ticket number.

`AGENTS.md` names the tickets that are active at the moment (LAN-121 and LAN-125 at the time of writing). The current
phase is Phase 6: hardening, stability and delivery. Before you start, read `PROGRESS.md` for the phase and the
decision log, then only the domain doc that matches your task (`docs/profiles.md`, `docs/reporting.md`,
`docs/conventions.md`, `docs/ops-ssh-hostkeys.md`). `AGENTS.md` has a "Session start" table that maps task types to
documents. You do not need to read all docs or the 22-device inventory every time.

If code and docs disagree, report it. Do not pick a side and change the code on your own. Code is the implementation
truth, but a conflict is a finding for the ticket.

## The pull request process

Recent merged pull requests give the typical shape:

| PR | Branch | Ticket | Content |
| --- | --- | --- | --- |
| #53 | `fix/LAN-124` | LAN-124 | Environment false-healthy fix, plus review round 1 follow-up commit |
| #55 | (LAN-125 line) | LAN-125 | Close false-healthy paths in the daily report (merged as `8897656`) |
| #58 | (LAN-127 line) | LAN-127 | Reject non-today collection dates (`8d3f6b3`) |

Branches follow `fix/LAN-NNN` where a branch is used. Merges are normal GitHub pull request merges (`Merge pull request
#53 from Lan-io/fix/LAN-124`). Older history also has direct pushes to `main` and a few unticketed `chore:` commits for
tooling. Product changes carry a ticket.

Commit subjects look like `Fixes LAN-124: stop environment false-healthy and close LAN-121 Phase 2 gaps` or
`LAN-121: record Phase 3 natural-schedule validation`. Review follow-ups say so: `Fixes LAN-124: review round 1 -
parse-pending outcome and scoped no-info notices`. See [Development workflow](development-workflow.md) for the full
cycle.

## Review expectations

Review is multi-round and that is normal. LAN-125 went through four rounds. Each round got its own fix and its own
entry in `PROGRESS.md`, and the offline replay of production days was re-run after rounds 3 and 4. Expect reviewers to
ask:

- Does a regression test reproduce the bug without the fix? (`AGENTS.md`: for a bug, add the reproducing test first.)
- Did you change a test to match the implementation? That is not allowed. See [Testing](testing.md).
- Does the change alter P0-P3 meaning, deductions or the command tables? If yes, it needs an explicit decision, not a
  side effect. The risk rules live in `docs/reporting.md`.
- Did runtime data stay out of the commit? `raw/`, `data/`, `logs/`, `temp/`, `backups/` and `reports/` are never
  committed.
- Does the change keep the hard rules: read-only device access, device list from `docs/device-inventory.json`, no
  host key bypass, no new banned dependencies, no `--all` or wider concurrency unless the user asked?

## Definition of done

The closure protocol is a hard rule in `AGENTS.md` (sections "Hard Rules" and "Development Approach", "任务交接闭环").
A change is done when all of these are true:

1. The full or relevant test suite passes at 100%. (The suite is about 530 tests; pyright reports 0 errors.)
2. The Git commit is detailed and strict: it says what changed and which ticket it belongs to.
3. `PROGRESS.md` has a short technical-English entry: current state, core decisions, and pitfalls to avoid.
4. `CHANGELOG.md` has an entry in Keep a Changelog style, naming the ticket and the boundary of the change.
5. The Linear ticket status is updated where needed.

`AGENTS.md` is blunt about this: closing a task without updating the docs is not allowed. The reason is practical. The
next agent or person starts cold, and `PROGRESS.md` is where they find the context.

## Where to go next

- [Development workflow](development-workflow.md): the branch-to-merge cycle in practice.
- [Testing](testing.md): layout, per-module regression map, integrity rules.
- [Debugging](debugging.md): where the evidence lives when something fails.
- [Tooling](tooling.md): pyright, markdown lint, frontend build, probe scripts.
- [Architecture](../overview/architecture.md) and [Glossary](../overview/glossary.md) for the system picture and terms.
