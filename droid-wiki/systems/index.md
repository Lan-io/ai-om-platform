# Systems

The internal building blocks, in data-flow order. The layering and the allowed imports between them are on [Architecture § 3](../overview/architecture.md#3-package-structure).

```mermaid
flowchart LR
    SSH["SSH session"] --> COL["Collection engine"]
    VR["Vendor registry<br/>+ profiles"] --> COL
    COL --> PAR["Parsers"]
    PAR --> FS[("data/")]
    FS --> AN["Analysis"]
    AN --> REP["Report<br/>analysis.json + HTML"]
    REP --> REG["Registration"]
    REP --> IDX["Cockpit index"]
    IDX --> API["Cockpit API"]
```

| Page | Package | Responsibility |
| --- | --- | --- |
| [SSH session](ssh-session.md) | `aion.ssh` | Paramiko client: host-key policy, auth, paging, idle timeout, output cleanup |
| [Collection engine](collection.md) | `aion.collect`, `aion.cli`, `aion.storage` | One device or the whole inventory: commands, raw files, parse, meta, summary, backups |
| [Vendor plugin registry](vendor-registry.md) | `aion.vendors`, `aion.profiles` | Vendor dispatch, command tables, series command selection |
| [Parsers](parsers/index.md) | `aion.parsers` | Raw text to section JSON, per vendor ([Huawei](parsers/huawei.md), [H3C](parsers/h3c.md), [DPtech](parsers/dptech.md)) |
| [Analysis](analysis/index.md) | `aion.analysis` | Day loading, P0–P3 rules, trends, risk age, backup continuity |
| [Report](report.md) | `aion.report` | `analysis.json` and `daily_inspection.html` |
| [Registration](registration.md) | `aion.registration` | `registration.xlsx` |
| [Cockpit](cockpit/index.md) | `aion.cockpit` | SQLite index, read model, loopback HTTP server |
| [Missed-window recovery](recovery.md) | `aion.recovery` | Pipeline lock and serial catch-up coordinator (not registered) |
| [Platform services](platform-services.md) | `config`, `inventory`, `license`, `paths`, `thresholds`, `cleanup` | Shared settings, data root, inventory, license, retention |

Foundations used by all of these: [Device inventory](../primitives/device-inventory.md), [Profiles](../primitives/profiles.md), [Data contract](../primitives/data-contract.md).
