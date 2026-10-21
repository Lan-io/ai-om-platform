# Tooling

Active contributors: LanPZ, Lan-io

## Purpose

The tools a contributor uses, and the ones that are deliberately missing. Most guidance comes from
`docs/conventions.md` section "类型、编码与第三方库". Process pages: [How to contribute](index.md),
[Development workflow](development-workflow.md), [Testing](testing.md).

## Key source files

| File | Role |
| --- | --- |
| `pyrightconfig.json` | Type checking config (basic mode, Python 3.11, `extraPaths: src`, includes `src` and `scripts`) |
| `.markdownlint.json` | Markdown rules: ATX headings, 120-column prose, code blocks and tables exempt from line length |
| `scripts/lint_markdown.ps1` | Runs `pymarkdown` then the line-length check over `AGENTS.md`, `CHANGELOG.md`, `PROJECT.md`, `PROGRESS.md`, `docs/`, skill docs |
| `.github/workflows/droid-review.yml` | Automatic review plus security review on non-draft pull requests (Droid) |
| `.github/workflows/droid.yml` | Runs Droid when an issue, PR or review comment mentions `@droid` |
| `scripts/_pipeline_lock.ps1` | PowerShell side of the shared pipeline lock used by the four daily wrappers |
| `scripts/check_markdown_line_length.py` | 120-column check that matches the MD013 rule |
| `scripts/wrap_markdown_lines.py` | Re-wraps long prose lines |
| `scripts/probe_*.py` | Development-time command verification on real devices |
| `frontend/` | React 18, TypeScript and Vite source; `frontend/dist` is committed |

## pyright

Config lives in `pyrightconfig.json` at the repo root. It is the only type-analysis configuration: both Pylance and the
pyright CLI read it. The repo keeps no shared editor settings (no `.vscode/` or `.devin/` directory exists), so there
is no settings file to keep in sync. The interpreter is the program-root `.venv`. The suite is expected to show 0 errors.
Rules from
`docs/conventions.md` and `AGENTS.md`:

- Paramiko internals (for example `Transport._preferred_kex`, `_send_message`, `AuthHandler._client_handler_table`) are
  missing from the stubs. Wrap the access in `cast(Any, ...)` or add `# type: ignore[attr-defined]`, and comment why.
- Overriding a parent `@property` makes `super()` look like `object`; use `cast(Any, super())`.
- Never leave a `reportAttributeAccessIssue` red line. Never switch off checking globally or change `typeCheckingMode`.
- Socket and `Channel` I/O is bytes. Encode `str` explicitly before sending.

See [SSH session](../systems/ssh-session.md) for where these casts appear and
[Patterns and conventions](patterns-and-conventions.md).

## Markdown lint

```powershell
powershell -File scripts/lint_markdown.ps1
```

It needs `pymarkdownlnt` in `.venv`. It scans the project docs, skill docs and any Markdown in `tests/`. The wiki
itself is not in that list. Skill files need YAML frontmatter (see `.agents/skills/verify-cockpit/MARKDOWN.md`). Use
`scripts/wrap_markdown_lines.py` when a paragraph runs past 120 columns.

## pytest

Plain `python -m pytest` from the repo root. Layout and rules are on [Testing](testing.md).

## Frontend build

The cockpit frontend is built on a development machine only:

```powershell
cd frontend
npm ci
npm run build
```

`frontend/dist` is committed, so the collection machine pulls code and does not need Node. If `dist` is
missing the cockpit serves a `frontend_missing` page. `node_modules/` stays out of Git. Offline policy: no Node, no
external network at runtime. See [Cockpit workbench](../features/cockpit-workbench.md).

## PowerShell wrappers

There are seven `scripts/run_*.ps1` wrappers: the four daily tasks, the weekly cleanup, the manual cockpit launcher, and
the recovery check wrapper (not registered with Task Scheduler). Windows PowerShell 5.1 turns native stderr inside a
`2>&1` pipeline into a terminating error when `$ErrorActionPreference = "Stop"`. The wrappers switch to `Continue` for
the Python call only, run `python -u`, write logs with `Add-Content -Encoding utf8` (5.1 `Tee-Object` has no
`-Encoding` and writes UTF-16), and return the Python exit code. The four daily wrappers first take the pipeline lock
from `scripts/_pipeline_lock.ps1`: busy exits 3, an open error exits 4, both before the `start` line. When you edit a
wrapper, test under 5.1 as well as PowerShell 7. Data root resolution is shared in `scripts/_data_root.ps1`. See
[Scheduling](../features/scheduling.md) and [Missed-window recovery](../systems/recovery.md).

## Probe scripts

`scripts/probe_huawei_standard.py`, `scripts/probe_h3c_standard.py`, `scripts/probe_dptech_standard.py` and
`scripts/probe_dptech_adx_standard.py` try candidate commands on a real device, read-only, so you can see the output
before writing a profile entry or parser. They are never called by the runtime path or the scheduler. See
[Profiles](../primitives/profiles.md).

## What is deliberately absent

- **Agent-driven CI, not test CI.** `.github/workflows/droid-review.yml` reviews every non-draft pull request (with a
  security review) and `.github/workflows/droid.yml` answers `@droid` mentions in issues, PRs and review comments.
  Neither runs pytest or pyright; the contributor runs the suite and the type check before commit.
- **No pre-commit hooks.** Nothing runs automatically on commit.
- **No linter besides markdownlint.** No flake8, ruff, black or isort config.
- **No banned dependencies.** No Netmiko, ntc-templates, pandas, matplotlib, Playwright or WeasyPrint
  (`AGENTS.md` Hard Rules).
- **No Node on the target machine.**

Setup for a new machine: [Getting started](../overview/getting-started.md).
