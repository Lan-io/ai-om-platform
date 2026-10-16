# Lore

This page tells how AI-OM-Platform got to where it is. It is a story, not a reference. For the current snapshot see [by-the-numbers](by-the-numbers.md). For the technical reasons behind choices see [design decisions](background/design-decisions.md). For trivia see [fun facts](fun-facts.md). For the present shape of the system see [architecture](overview/architecture.md).

The repository has 169 commits. The first is dated 2026-08-06 and the latest 2026-10-15. Most of the history after the first weeks is organized around Linear ticket IDs (`LAN-XX`), which appear in commit subjects, tests and docs. Where a reason is inferred rather than written down, the text says so.

## Eras

### Foundations (August 2026)

The first commit, on 2026-08-06, is titled "模板创建数据待完善" (a template, data still to be filled in). Over the next days the device inventory fields were filled in (2026-08-07), Markdown guidance files arrived (2026-08-09), and a `资料库/` folder of vendor manuals was created (2026-08-10).

The first real milestone came on 2026-08-10: the Phase 1 single-device validation. The method was deliberate. One device first, then a second device from the same vendor (2026-08-11), then a new vendor.

- 2026-08-11: SSH fixes for legacy key exchange and key types, and `paramiko` pinned in `requirements.txt`.
- 2026-08-12: H3C, then DPtech, each got a single-device minimal validation. The same day, SSH keys became per-device and the global private key path was dropped.
- 2026-08-13: a Huawei WLC was validated, and collection was unified into one entry point with sequential batch mode for the basic profile.
- 2026-08-14: the basic profile was frozen, and docs recorded a "no Netmiko" rule. Standard profile work started the same day, with command probes against real devices for Huawei, H3C, and later DPtech LSW (2026-08-16) and ADX (2026-08-17).
- 2026-08-17: Windows scheduled tasks for a daily basic run (02:30) and a daily standard run (03:30) were added.

### Reports, audits and hardening of the collector (mid to late August 2026)

Daily inspection report generation landed on 2026-08-17 and 2026-08-18, with HTML and JSON output and its own scheduled task. On 2026-08-19 an audit-style evaluation document was committed, followed by a batch of correctness fixes. These included SSH retry logic, host key verification with legacy algorithm support, data retention and cleanup, and a unified exit code 2 for inventory and config errors.

On 2026-08-21 the registration workbook (Excel) automation arrived, along with runtime thresholds shared by the report and the registration sheet. A shared parser layer was extracted the same day. Later commits on 2026-08-30 and 2026-08-31 add and then remove audit documents. They look like a review checkpoint, though the commit messages do not say why they were written.

Then the log goes quiet from 2026-09-04 to 2026-09-14, apart from small P4 commits (parse warnings first appeared on 2026-09-04). The history does not explain the gap.

### Analysis, trends and the architecture rewrite (September 2026, first half)

Activity resumed around 2026-09-14. On 2026-09-15 a dense run of tickets landed in one day:

- LAN-22: the vendor plugin registry (R1), so collection looks up a vendor instead of branching on it.
- LAN-35 and LAN-36: config backup continuity and four-state backup columns in the registration sheet.
- LAN-37: backup comparison ignores clock, banner and ciphertext noise.
- LAN-38: cross-day risk and resource trends.
- LAN-39: historical unresolved alarms become visible, without trusting unaligned NTP.
- LAN-40: the architecture was rewritten to a single Windows machine (see Major rewrites).

### Cockpit V1 and V2 (September 2026)

On 2026-09-16 LAN-44 added a read-only SQLite index, deliberately without a web layer. Later that day LAN-45 added a local web cockpit, and LAN-46 refactored its UI. On 2026-09-17 LAN-47 rolled the web part back and kept the LAN-44 index. The same day the V2 sequence ran:

- LAN-48: read model and API contract, read-only, no pages.
- LAN-49: frontend foundation (Vite build, static hosting).
- LAN-50: dashboard with today's state and a 14-day matrix.
- LAN-51: device detail.
- LAN-52: daily inspection view.
- LAN-53 and LAN-54: polish for date handling, layout density and filters.
- LAN-68: offline runtime delivery on `127.0.0.1`.

On 2026-09-18 came LAN-70 (index rebuild after the daily registration job), LAN-71 (data quality fields in the contract), LAN-69 (behavior tests), LAN-79 (the built `frontend/dist` committed to git, so the target machine needs no Node), and LAN-67 (real-machine acceptance, six checks all PASS). That closed Phase 5. Phase 5 went from the index commit to acceptance in about three days of commits.

### Phase 6 begins: delivery and SSH robustness (late September 2026)

Also on 2026-09-18 the first Phase 6 tickets landed: LAN-73 (machine migration notes), LAN-72 (program root separated from data root), and LAN-74 (an offline license check hook, off by default).

Then came a group of fixes between 2026-09-22 and 2026-09-27, apparently driven by problems seen in the scheduled runs:

- LAN-112 (2026-09-22): wrapper stderr no longer kills the whole batch.
- LAN-107 (2026-09-22): paging echoes no longer reset the SSH idle timer.
- LAN-108 (2026-09-23): a report with a missing summary but an existing meta file is marked "batch incomplete".
- LAN-109 (2026-09-27): on idle timeout, bytes already received are written to the raw file.

On 2026-09-27 the agent rule files were moved from `.cursor/rules` to `.agents/rules`. A later commit (2026-10-10) migrated more tooling config from Cursor to Devin. The `PROGRESS.md` decisions also record LAN-121 parser corrections dated 2026-09-28.

### Validation and false-healthy hunting (October 2026)

October was mostly about whether the output could be trusted. A large 2026-10-01 commit added parsers, the risk engine, ops docs and test suites. On 2026-10-04 a parser fix covered Huawei CPU and memory aggregation and an H3C clock bug. On 2026-10-07 the progress docs were streamlined and a doc sync protocol was added.

- LAN-123 (2026-10-08): cockpit SQLite concurrency and read-model hardening. It separated transient lock errors from real corruption, made index migration non-destructive, and fixed handle leaks on Windows.
- LAN-121 (opened around 2026-09-28): a series of read-only validation passes. The 2026-10-10 Phase 2 pass on the 02:30 artifacts returned FAIL. A same-evening supplementary rerun returned CONDITIONAL PASS. The Phase 3 pass on 2026-10-15 for the natural chain of 2026-10-14 also returned CONDITIONAL PASS. The ticket stayed open because missed-window scheduler catch-up was never shown to work.
- LAN-124 (2026-10-10): fixed a case where two H3C devices showed `healthy` for 42 days while their fans or power reported a fault, because nothing consumed those parsed fields. The fix added `env_fan_fault` and `env_power_fault` risks.
- LAN-125 (2026-10-12, PR #55): closed the remaining false-healthy paths. It went through four review rounds, with offline replays of production days 2026-10-11 and 2026-10-12. The replays checked that production `raw/`, `data/`, `reports/` and `backups/` hashes did not change.
- LAN-127 (2026-10-12): the collection CLI now rejects any `--date` that is not the collector's local today. The reason, as documented, is that recollecting a past date would label today's device state with a past date.

Phase 2 also found no valid daily report for roughly 2026-09-25 through 2026-10-08. The docs say the scheduler catch-up started all four jobs together and batches were interrupted or failed. Those dates were not backfilled.

## Longest-standing features

- **The basic command table.** It was frozen on 2026-08-14, only about eight days after the first commit, and the freeze still holds. New checks go into the standard profile instead.
- **`docs/device-inventory.json` as the only device source.** Phase 0 set this, and it is still a hard rule. The inventory fields were filled in on 2026-08-07.
- **Read-only SSH and strict host keys.** Present from the first conventions, restated in every later rule set.
- **Vendor registry (R1).** Decided in mid August (the docs date the R1 decision around 2026-08-14 to 2026-08-17) and implemented as LAN-22 on 2026-09-15.
- **Filesystem as truth.** The SQLite cockpit index was introduced on 2026-09-16 explicitly as a derived cache, and the later hardening in LAN-123 kept that rule.

## Deprecated and removed

- **Topology.** It was taken out of the project scope (the docs say "拓扑已移出当前范围"). An empty `topology/` directory remains.
- **First cockpit web attempt.** LAN-45 and LAN-46 (2026-09-16) were withdrawn by LAN-47 (2026-09-17). The `run_cockpit.py` entry point and port 8765 are gone. The SQLite index from LAN-44 survived.
- **Global `private_key_path`.** Replaced by a per-device `ssh_key` on 2026-08-12. It remains only as a deprecated setting.
- **Dual-machine design.** See below.
- **Notion as task source.** The 2026-09-02 spec layering named Linear as the single source of task truth.

## Major rewrites

**LAN-40, single-machine architecture (2026-09-15).** Earlier docs assumed a collector pushing results through an API to a separate Linux (Kylin) VM. LAN-40 replaced that with one Windows machine holding collection, raw data, reports and the cockpit index. The archive says only that it superseded the dual-machine model. Simplicity and the offline office environment were plausibly the drivers, but the sources do not state them.

**Cockpit V1 to V2 (2026-09-16 to 2026-09-17).** V1 was a Python-rendered web cockpit with four pages and export. It was merged and rolled back within about a day. V2 started from a data contract (LAN-48) before any page was built, then added a React and Vite frontend served by a Python standard-library server. The order, contract first and pages second, looks like a lesson from the rollback.

## Growth trajectory

The project covers 22 devices at 2 sites (JYFWZX and LT) across three vendors: Huawei, H3C and DPtech. It moved from Phase 0 to Phase 6 in about ten weeks, from 2026-08-06 to mid October 2026. Phase 7, a knowledge base with model assistance, is planned and not started.

The pace changed over time. August was vendor by vendor, one device at a time. September was one ticket per feature, sometimes several in a day. October slowed to a few large, heavily reviewed fixes, with long notes on validation and replay. Test counts in `PROGRESS.md` give a rough measure: 452 tests at the end of LAN-123, and 532 after LAN-127.
