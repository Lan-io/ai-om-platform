# Cleanup opportunities

Active contributors: LanPZ, Lan-io

## Purpose

This section lists leftover work, abandoned paths and growth hotspots in the repository. Every item was checked against the code, git history or `PROGRESS.md` before it was written down. Where a check was not possible, the page says so.

The main result is that this repo has almost no loose ends in code. `src/` has zero `TODO`, `FIXME` or `HACK` comments. The project writes leftovers into `PROGRESS.md` as ticket follow-ups instead.

## Pages

| Page | What it covers |
| --- | --- |
| [Dead ends](dead-ends.md) | A deprecated setting, probe scripts pending verification, and wrappers and placeholders that only look dead |
| [Open follow-ups](todos-and-fixmes.md) | The real open list from `PROGRESS.md` (F-4 to F-9 and the leftovers of the batch-eligibility work) |
| [Complexity hotspots](complexity-hotspots.md) | Large source and test files, with a view on whether to split them |
| [Dependency freshness](dependency-freshness.md) | Four runtime dependencies, one deliberate pin, and no update tooling |

## Summary of findings
- `ssh.private_key_path` in `config/settings.yaml` is deprecated and ignored by collectors.
- Seven source files are over 570 lines. Three test files are over 1,300 lines.
- No dependency update automation exists. `.github/` is absent.

See also [by the numbers](../by-the-numbers.md), [pitfalls](../background/pitfalls.md) and [testing](../how-to-contribute/testing.md).
