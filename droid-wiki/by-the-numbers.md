# By the numbers

Data collected on 2026-10-21.

A quick quantitative picture of AI-OM-Platform (package `aion`): how big it is, how fast it has changed, and where the code is densest. Counts exclude `__pycache__`. For design context see [Architecture](overview/architecture.md).

## Size

| Area | Files | Lines |
| --- | ---: | ---: |
| `src/` (Python runtime) | 57 | 16,052 |
| `scripts/` (CLI entry points, tools) | 15 | 2,161 |
| `tests/` (Python) | 40 | 17,430 |
| `frontend/src/` (ts, tsx, css) | 43 | 3,245 |

Line counts include blank lines; `__pycache__` is excluded. Tests also carry 15 fixture directories of real device output under `tests/fixtures/`, which are not counted in the lines above.

```mermaid
xychart-beta horizontal
    title "Lines of code by area"
    x-axis ["src", "tests", "frontend", "scripts"]
    y-axis "Lines" 0 --> 18000
    bar [16052, 17430, 3245, 2161]
```

Tests are slightly larger than the runtime source: 17,430 test lines against 16,052 in `src/`. Against all Python runtime code (`src/` plus `scripts/`, 18,213 lines) the ratio is about 0.96. The frontend is committed as built `dist`, so nothing here needs Node at runtime.

The runtime has four dependencies: paramiko, PyYAML, jinja2 and openpyxl.

## The fleet

| Dimension | Breakdown |
| --- | --- |
| Devices | 22 |
| Vendor | Huawei 11, H3C 8, DPtech 3 |
| Type | 17 switches, 2 firewalls, 2 load balancers, 1 WLC |
| Role | 13 access, 4 aggregation, 3 border, 2 core |

## Activity

The first commit landed on 2026-08-06. There are 183 commits as of 2026-10-21.

| ISO week (2026) | Commits |
| --- | ---: |
| W32 | 5 |
| W33 | 58 |
| W34 | 25 |
| W35 | 8 |
| W36 | 5 |
| W37 | 0 |
| W38 | 42 |
| W39 | 8 |
| W40 | 6 |
| W41 | 8 |
| W42 | 13 |
| W43 | 5 |

```mermaid
xychart-beta
    title "Commits per ISO week, 2026"
    x-axis ["W32", "W33", "W34", "W35", "W36", "W37", "W38", "W39", "W40", "W41", "W42", "W43"]
    y-axis "Commits" 0 --> 60
    bar [5, 58, 25, 8, 5, 0, 42, 8, 6, 8, 13, 5]
```

Two bursts stand out: W33 in the project's second week, and W38's hardening push. Since then the pace is steady at a handful of commits a week, with W42 and W43 carrying the recovery and parser fixes.

### Churn hotspots

File touches since 2026-07-17, from `git log --name-only`:

| Touches | File |
| ---: | --- |
| 113 | `CHANGELOG.md` |
| 107 | `PROGRESS.md` |
| 56 | `docs/conventions.md` |
| 48 | `PROJECT.md` |
| 40 | `AGENTS.md` |
| 22 | `src/aion/collect.py` |
| 19 | `docs/profiles.md` |
| 18 | `docs/reporting.md` |
| 16 | `src/aion/ssh/client.py` |
| 12 | `src/aion/analysis/risk_engine.py` |
| 12 | `tests/test_daily_report.py` |
| 11 | `docs/ops-windows-basic-schedule.md` |
| 11 | `.gitignore` |
| 10 | `src/aion/cli.py` |
| 10 | `docs/ops-windows-registration-schedule.md` |
| 9 | `docs/device-inventory.json` |
| 9 | `src/aion/profiles/basic.py` |
| 9 | `src/aion/config.py` |

The top of the list is documentation. The repo rules require a `CHANGELOG.md` and `PROGRESS.md` entry with each change, so those two files move with almost every commit. In code, `collect.py`, the SSH client and the risk engine change most. By directory, `src/aion` has 279 touches, `tests/fixtures` 95 and `frontend/src` 82.

## Bot-attributed commits

27 of 183 commits (about 15%) carry a bot `Co-authored-by` trailer:

| Trailer | Commits |
| --- | ---: |
| Cursor (including Cursor Agent) | 17 |
| Copilot | 4 |
| factory-droid[bot] | 4 |
| Devin | 2 |

Treat 15% as a lower bound. Inline AI assistance in an editor leaves no trace in git. A separate bot account, Lan-io-bot, authored 9 commits and is left out of people statistics. Per-person statistics are intentionally not published here.

## Complexity

Average file size:

| Area | Lines per file |
| --- | ---: |
| `src/` | about 280 |
| `scripts/` | about 144 |
| `tests/` | about 436 |
| `frontend/src/` | about 75 |

Largest source files:

| Lines | File |
| ---: | --- |
| 1,217 | `src/aion/ssh/client.py` |
| 847 | `src/aion/cockpit/read_model.py` |
| 835 | `src/aion/collect.py` |
| 820 | `src/aion/analysis/load_day.py` |
| 741 | `src/aion/parsers/h3c_standard.py` |
| 696 | `src/aion/analysis/risk_engine.py` |
| 693 | `src/aion/cockpit/index.py` |
| 578 | `src/aion/registration/assemble.py` |
| 558 | `src/aion/analysis/alarm_text.py` |
| 508 | `src/aion/recovery/coordinator.py` |

The largest files in the repo are tests, not source. `tests/test_lan123_regression.py` runs to 1,678 lines, `tests/test_daily_report.py` to 1,652, `tests/test_lan130_recovery.py` to 1,474, and `tests/test_lan125_regression.py` to 1,353. Regression tests accumulate per ticket.

`src/` contains no TODO, FIXME or HACK comments.

See [Complexity hotspots](cleanup-opportunities/complexity-hotspots.md) for what to do about the large files, and [Testing](how-to-contribute/testing.md) for how the suite is organised.
