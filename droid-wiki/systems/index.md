# Systems

Active contributors: LanPZ, Lan-io

The `aion` package splits into subsystems that follow the data flow. A nightly run opens a read-only SSH session, runs a command table chosen through the vendor registry, writes raw text and parsed JSON, then feeds analysis, reports, the registration workbook and the local cockpit index. No step calls a model at runtime.

| Page | Covers |
| --- | --- |
| [SSH session](ssh-session.md) | The paramiko client in `src/aion/ssh/`: keys, host-key checks, paging, timeouts. |
| [Collection engine](collection.md) | `src/aion/collect.py` and the CLI: single-device lifecycle, batch runs, exit codes, meta and summary files. |
| [Vendor plugin registry](vendor-registry.md) | How Huawei, H3C and DPtech plug in through `supports` / `commands` / `parse`, and the standard support matrix. |
| [Parsers](parsers/index.md) | Vendor output parsers that turn raw text into section JSON. |
| [Analysis](analysis/index.md) | Risk and health calculation over stored data. |
| [Report](report.md) | Daily HTML and JSON report rendering. |
| [Registration](registration.md) | The device registration workbook (`registration.xlsx`). |
| [Missed-window recovery](recovery.md) | `src/aion/recovery/`: the pipeline lock, day-artifact classification, and the serial catch-up coordinator (code on main, not registered). |
| [Platform services](platform-services.md) | Shared config, paths, inventory, license and other support code. |
| [Cockpit](cockpit/index.md) | The read-only SQLite index and local web workbench. |

Command tables live with the profiles, see [Profiles](../primitives/profiles.md). The inventory schema is in [Device inventory](../primitives/device-inventory.md). The nightly sequence that ties these together is in [Daily inspection workflow](../features/daily-inspection-workflow.md).
