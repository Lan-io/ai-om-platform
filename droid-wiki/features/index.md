# Features

Active contributors: LanPZ, Lan-io

What the platform does for an operator, one page per capability. Each page links down to the system pages that implement it.

| Page | One-line map |
| --- | --- |
| [Daily inspection workflow](daily-inspection-workflow.md) | The nightly chain from collection to report, registration and cockpit index, and what to read in the morning. |
| [Scheduling and day batches](scheduling.md) | The four Task Scheduler tasks, the weekly cleanup task, wrapper behavior and the known catch-up caveat. |
| [Data retention and cleanup](data-retention.md) | Day-count retention for `raw/`, `data/`, `backups/`, `logs/` and `reports/`. |
| [Risk detection](risk-detection.md) | P0-P3 levels, health score and the rules that produce report rows. |
| [Config backup](config-backup.md) | Configuration file capture next to the structured data. |
| [Cockpit workbench](cockpit-workbench.md) | The local read-only web workbench on `127.0.0.1:8766`. |
| [Licensing and data root](licensing-and-data-root.md) | License checks and the separate data root for runtime artifacts. |

For the collection engine behind these features, see [Collection](../systems/collection.md). For installing and registering the tasks, see [Deployment](../deployment.md).
