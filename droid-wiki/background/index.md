# Background

Active contributors: LanPZ, Lan-io

## Purpose

This section records why AI-OM-Platform is built the way it is, and where it has hurt people before. The other wiki pages describe what the code does. These pages describe the reasoning behind it and the traps around it. Both come from `PROGRESS.md`, `AGENTS.md`, `docs/conventions.md`, `docs/profiles.md` and `docs/archive/progress-phase0-5.md`. Where a claim is inferred rather than written down, the page says so.

## Pages

| Page | What it covers |
| --- | --- |
| [Design decisions](design-decisions.md) | The major choices (single Windows box, filesystem as truth, no models at runtime, no Netmiko, frozen basic profile, and others) with the ticket and date that recorded each one. |
| [Pitfalls](pitfalls.md) | Danger zones: scheduler concurrency, same-day overwrite, silent parser failures, dead signals, clock traps, SQLite rules, doc/code conflicts, and open items. |

## How to use this section

- Read [design decisions](design-decisions.md) before proposing a change to architecture, dependencies or the profile tables. Several of these choices are closed on purpose. `AGENTS.md` lists the dependency bans as hard rules.
- Read [pitfalls](pitfalls.md) before touching the scheduler, rerunning collection, or adding a parser section.
- For the system as built, start at [architecture](../overview/architecture.md). For the story of how the project got here, see [lore](../lore.md). For scheduled-job behavior, see [scheduling](../features/scheduling.md).

## Source of truth

Code is the implementation truth. When a doc and the code disagree, `AGENTS.md` says to report the conflict and not pick a side. Task specs live in Linear, not Notion. Dated decisions live in `PROGRESS.md`. Phase 0 to 5 history lives in `docs/archive/progress-phase0-5.md`.
