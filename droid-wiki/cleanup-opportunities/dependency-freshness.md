# Dependency freshness

Active contributors: LanPZ, Lan-io

## Purpose

The project keeps its dependency list small on purpose. This page records what is pinned, why, and what is not covered by tooling. Related: [SSH session](../systems/ssh-session.md), [pitfalls](../background/pitfalls.md), [security](../security.md).

## Runtime (`requirements.txt`)

| Package | Constraint | Note |
| --- | --- | --- |
| paramiko | `>=3.5,<4` | Pinned on purpose. The file comment says Paramiko 4.0 removed SHA-1 KEX (such as `diffie-hellman-group14-sha1`), and access switches like Huawei S5720 only offer those. |
| PyYAML | `>=6.0` | No upper bound. |
| jinja2 | `>=3.1,<4` | Report templates. |
| openpyxl | `>=3.1,<4` | Registration workbook. |

Unpin condition: device SSH stacks are upgraded. Until then, do not raise the paramiko cap.

Only four runtime dependencies. This is a hygiene goal.

## Banned dependencies

From `AGENTS.md` and `docs/conventions.md`:

| Package | Reason |
| --- | --- |
| Netmiko | The SSH layer stays a custom Paramiko client. |
| ntc-templates | Output differs too much across the three vendors, including DPtech. Parsers are written in-house. |
| pandas, matplotlib | Not needed for reports. Keeps the install small. |
| playwright, weasyprint | Avoid heavy browser and rendering stacks on the collector. |

## Frontend (`frontend/package.json`)

| Package | Range |
| --- | --- |
| react, react-dom | `^18.3.1` |
| react-router-dom | `^6.30.1` |
| echarts | `^5.6.0` |
| vite | `^6.2.0` |
| typescript | `^5.7.3` |
| @vitejs/plugin-react | `^4.3.4` |

These matter only on a development machine. `frontend/dist` is committed, and the collector runs no Node.

## Gaps

- `.github/workflows/` holds two Droid agent workflows (pull-request review, `@droid` mentions). There is no Dependabot or similar dependency-update config; the four runtime pins are reviewed by hand.
- PyYAML has no upper bound, unlike the others.
- Frontend uses caret ranges, with `frontend/package-lock.json` committed.

Back to [index](index.md).
