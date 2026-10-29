# Design decisions

The major choices, each with its reason and the alternative it rejected. Records are in `AGENTS.md`, `docs/*.md` and `docs/archive/progress-phase0-5.md`.

## Deployment and data

| Decision | Why | Rejected alternative |
| --- | --- | --- |
| One Windows host runs collection, file truth, index and cockpit | Fewest moving parts for a 22-device site; no second machine to secure or keep in sync | Collector pushing to a Linux/Kylin platform VM over an API (the original design) |
| The filesystem is the truth; SQLite is a rebuildable cache | Files survive any index bug; the cache can be deleted and rebuilt | A database of record |
| Date-first layout keyed by device id | One layout for every vendor; names survive IP or hostname changes | Directories per IP or hostname |
| `meta_<profile>.json` / `summary_<profile>.json` are the truth files | Two profiles on the same day cannot overwrite each other's status | A single `meta.json` (kept only as a last-run copy) |
| Program root and data root separate only by configuration | Code and data move independently; nothing moves data behind the operator's back | Automatic migration or symlinks |
| License is an offline expiry check, off by default | Delivery needs a hook, not a product: no activation, no hardware binding | Signed or online licensing |

## Runtime and dependencies

| Decision | Why | Rejected alternative |
| --- | --- | --- |
| No model calls at runtime | Repeatable output, offline operation, auditable rules | LLM-assisted daily analysis |
| Self-written Paramiko client | Full control of host-key policy, legacy KEX per connection, prompts and paging across three vendors | Netmiko |
| Hand-written parsers against real fixtures | Output on the installed models differs too much; a template library would still need mapping | ntc-templates |
| Paramiko `>=3.5,<4` | Paramiko 4 removed SHA-1 KEX that older Huawei access switches require | Upgrading before the devices do |
| Host keys always verified (TOFU, reject on change) | Read-only credentials are still credentials | Auto-accept |
| Four runtime dependencies; pandas, matplotlib, Playwright, WeasyPrint banned | Small install on an offline host | Heavier reporting stacks |

## Vendor and profile model

| Decision | Why | Rejected alternative |
| --- | --- | --- |
| Plugin registry (`supports` / `commands` / `plumbed_sections` / `parse`), tables in `profiles/` | Vendor differences in one place; collect only looks things up | `if vendor == …` in collect; hostname or IP dispatch |
| Parsers are leaves; command names arrive as arguments | Parsers stay testable from fixtures and cannot drift into collection logic | Parsers importing profiles |
| Series edits require model **and** verified software token | A release that rejects a command is selected only when proven, never guessed | Model-only or device-id selection |
| `basic` frozen; `standard` all optional | A stable daily floor; model differences cannot fail a whole device | Growing basic; required standard commands |
| Sections declare `inputs`; parse warnings never deduct | Collect passes only successful output, so a failed command must stay visible without distorting the score | Treating missing output as zero |
| Collection only for local today | A past `--date` would label today's device state with the wrong day | `--force-date` |
| Age comes from the report chain, not device clocks | Device NTP is unreliable | Trusting device timestamps |

## Orchestration and delivery

| Decision | Why | Rejected alternative |
| --- | --- | --- |
| PowerShell wrappers around every task, stderr decoupled, `python -u` | Windows PowerShell 5.1 turns native stderr into a terminating error; Task Scheduler needs stable exit codes and logs | Calling Python directly from the task |
| Kernel exclusive file lock shared by the four daily stages; busy → skip (exit 3) | Same-second starts once left report and index out of order. The OS releases the handle on crash; no PID file to steal | Queued catch-up; PID files |
| Recovery coordinator code-complete but not registered | No safe, approved office-network probe exists yet; a full collection rewrites the day | Enabling catch-up without an anchor |
| Cockpit: stdlib HTTP, `127.0.0.1` only, GET only | Offline, read-only, nothing to harden for remote access | A web framework or LAN exposure |
| `frontend/dist` committed | The collector never needs Node or npm | Building on the host |
| Missing data is `null` / `no_data` / `not_run`, never `0` or healthy | A false zero reads as a clean day | Defaulting counts to zero |

Mechanics: [Architecture](../overview/architecture.md). Consequences and traps: [Pitfalls](pitfalls.md).
