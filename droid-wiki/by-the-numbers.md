# By the numbers

Data collected on 2026-10-15.

A quick quantitative picture of AI-OM-Platform (package `aion`): how big it is, how fast it has changed, and where the code is densest. Counts exclude `__pycache__`. For design context see [Architecture](overview/architecture.md). For the story behind the numbers see [Lore](lore.md).

## Size

| Area | Files | Lines |
| --- | ---: | ---: |
| `src/` (Python runtime) | 51 | 13,995 |
| `scripts/` (CLI entry points, tools) | 14 | 2,076 |
| `tests/` (Python) | 34 | 14,383 |
| `frontend/src/` (ts, tsx, css) | 43 | 3,245 |

Line counts include blank lines; `__pycache__` is excluded. Tests also carry 13 fixture directories of real device output under `tests/fixtures/`, which are not counted in the lines above.

```mermaid
xychart-beta horizontal
    title "Lines of code by area"
    x-axis ["src", "tests", "frontend", "scripts"]
    y-axis "Lines" 0 --> 16000
    bar [13995, 14383, 3245, 2076]
```

Tests are slightly larger than the runtime source: 14,383 test lines against 13,995 in `src/`. Against all Python runtime code (`src/` plus `scripts/`, 16,071 lines) the ratio is about 0.90. The frontend is committed as built `dist`, so nothing here needs Node at runtime.

The runtime has four dependencies: paramiko, PyYAML, jinja2 and openpyxl.

## The fleet

| Dimension | Breakdown |
| --- | --- |
| Devices | 22 |
| Vendor | Huawei 11, H3C 8, DPtech 3 |
| Type | 17 switches, 2 firewalls, 2 load balancers, 1 WLC |
| Role | 13 access, 4 aggregation, 3 border, 2 core |

## Activity

The first commit landed on 2026-08-06. There are 169 commits as of 2026-10-15.

| Week (2026) | Commits |
| --- | ---: |
| W31 | 5 |
| W32 | 58 |
| W33 | 25 |
| W34 | 8 |
| W35 | 5 |
| W36 | 0 |
| W37 | 42 |
| W38 | 8 |
| W39 | 6 |
| W40 | 8 |
| W41 | 4 |

```mermaid
xychart-beta
    title "Commits per week, 2026"
    x-axis ["W31", "W32", "W33", "W34", "W35", "W36", "W37", "W38", "W39", "W40", "W41"]
    y-axis "Commits" 0 --> 60
    bar [5, 58, 25, 8, 5, 0, 42, 8, 6, 8, 4]
```

Two bursts stand out: W32 right after the template commit, and W37. Since then the pace is steady at a handful of commits a week.

### Churn hotspots

File touches since 2026-07-17, from `git log --name-only`:

| Touches | File |
| ---: | --- |
| 101 | `CHANGELOG.md` |
| 95 | `PROGRESS.md` |
| 53 | `docs/conventions.md` |
| 48 | `PROJECT.md` |
| 39 | `AGENTS.md` |
| 22 | `src/aion/collect.py` |
| 19 | `docs/profiles.md` |
| 17 | `docs/reporting.md` |
| 17 | `.vscode/settings.json` |
| 15 | `src/aion/ssh/client.py` |
| 12 | `tests/test_daily_report.py` |
| 11 | `src/aion/analysis/risk_engine.py` |
| 10 | `src/aion/cli.py` |
| 9 | `src/aion/config.py` |
| 9 | `docs/ops-windows-basic-schedule.md` |

The top of the list is documentation. The repo rules require a `CHANGELOG.md` and `PROGRESS.md` entry with each change, so those two files move with almost every commit. In code, `collect.py`, the SSH client and the risk engine change most. By directory, `src/aion` has 266 touches, `tests/fixtures` 89 and `frontend/src` 82.

## Bot-attributed commits

23 of 169 commits (about 14%) carry a bot `Co-authored-by` trailer:

| Trailer | Commits |
| --- | ---: |
| Cursor Agent | 15 |
| Copilot | 4 |
| Cursor | 2 |
| Devin | 2 |

Treat 14% as a lower bound. Inline AI assistance in an editor leaves no trace in git. A separate bot account, Lan-io-bot, authored 9 commits and is left out of people statistics. Per-person statistics are intentionally not published here.

## Complexity

Average file size:

| Area | Lines per file |
| --- | ---: |
| `src/` | about 275 |
| `scripts/` | about 148 |
| `tests/` | about 423 |
| `frontend/src/` | about 75 |

Largest source files:

| Lines | File |
| ---: | --- |
| 969 | `src/aion/ssh/client.py` |
| 847 | `src/aion/cockpit/read_model.py` |
| 835 | `src/aion/collect.py` |
| 820 | `src/aion/analysis/load_day.py` |
| 693 | `src/aion/cockpit/index.py` |
| 671 | `src/aion/analysis/risk_engine.py` |
| 578 | `src/aion/registration/assemble.py` |
| 494 | `src/aion/parsers/dptech_standard.py` |

The largest files in the repo are tests, not source. `tests/test_lan123_regression.py` runs to 1,678 lines, `tests/test_daily_report.py` to 1,652, and `tests/test_lan125_regression.py` to 1,353. Regression tests accumulate per ticket.

`src/` contains no TODO, FIXME or HACK comments.

See [Complexity hotspots](cleanup-opportunities/complexity-hotspots.md) for what to do about the large files, and [Testing](how-to-contribute/testing.md) for how the suite is organised.
