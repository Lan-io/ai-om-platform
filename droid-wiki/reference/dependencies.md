# Dependencies

Active contributors: LanPZ, Lan-io

## Purpose

This page lists what the project depends on and what it refuses to depend on. The principle is simple: fewer dependencies is a goal. Every new one must be justified against `AGENTS.md`. See [Dependency freshness](../cleanup-opportunities/dependency-freshness.md) for aging pins and [Design decisions](../background/design-decisions.md) for the reasoning.

## Runtime (Python 3.11+)

Pins are in `requirements.txt`.

| Package | Pin | Why |
| --- | --- | --- |
| `paramiko` | `>=3.5,<4` | Custom SSH client in `src/aion/ssh/`. Paramiko 4.0 removed SHA-1 key exchange (`diffie-hellman-group14-sha1` and others). Many access switches, such as the Huawei S5720, only offer those algorithms. The pin stays at 3.x until device SSH stacks are upgraded. `ssh.allow_legacy_algorithms` depends on it. |
| `PyYAML` | `>=6.0` | Reads `config/settings.yaml` with `safe_load`. |
| `jinja2` | `>=3.1,<4` | Renders `daily_inspection.html`. |
| `openpyxl` | `>=3.1,<4` | Writes `registration.xlsx`. |

The cockpit server uses only the Python standard library for HTTP and `sqlite3`. No web framework.

## Banned by design

`AGENTS.md` forbids these. Do not add them without a documented decision from the owners.

| Library | Reason |
| --- | --- |
| Netmiko | The session layer is a self-built Paramiko client. It controls host-key checks, legacy algorithms and paging. |
| ntc-templates | Huawei, H3C and DPtech output differs a lot, and the library does not cover the models in use. All parsers are in-house. |
| pandas | Too heavy for the reporting needs. Plain Python and openpyxl are enough. |
| matplotlib | Charts are rendered by the frontend and HTML, not by a plotting library. |
| playwright | Heavy browser dependency. Cockpit checks use plain HTTP and CDP tooling instead. |
| weasyprint | PDF rendering is out of scope. The delivered report is HTML. |

Bypassing host-key verification is also forbidden. See [Security](../security.md).

## Frontend (dev machine only)

`frontend/package.json` is used only on a developer machine. `frontend/dist` is committed, so the Windows host needs no Node, no npm and no network. Rebuild with `npm run build` (runs `tsc --noEmit` then `vite build`) and commit `dist`.

| Package | Range | Kind |
| --- | --- | --- |
| `react` | `^18.3.1` | runtime |
| `react-dom` | `^18.3.1` | runtime |
| `react-router-dom` | `^6.30.1` | runtime |
| `echarts` | `^5.6.0` | runtime |
| `typescript` | `^5.7.3` | dev |
| `vite` | `^6.2.0` | dev |
| `@vitejs/plugin-react` | `^4.3.4` | dev |
| `@types/react`, `@types/react-dom` | `^18.3.18`, `^18.3.5` | dev |

The root `.gitignore` ignores `/dist/` only at the repository root so that `frontend/dist` stays tracked.

## Dev tools

| Tool | Config | Use |
| --- | --- | --- |
| pytest | tests under `tests/`, fixtures in `tests/fixtures/` | Unit and regression tests. See [Testing](../how-to-contribute/testing.md). |
| pyright | `pyrightconfig.json` (basic mode, Python 3.11, `src` and `scripts`) | Type checking. Use `cast(Any, ...)` or a commented `type: ignore` for paramiko internals. |
| markdownlint / pymarkdown | `.markdownlint.json`, `.pymarkdown.json` | Markdown style. Line length 120, ATX headings. |

pytest and pyright are not listed in `requirements.txt`. Install them in the local `.venv`. See [Tooling](../how-to-contribute/tooling.md).

## Adding a dependency

1. Check the banned list above and the hard rules in `AGENTS.md`.
2. Show that the standard library or an existing package cannot do the job.
3. Pin a range in `requirements.txt` and explain it in a comment if the reason is not obvious.
4. Record it in `PROGRESS.md` and `CHANGELOG.md`.
