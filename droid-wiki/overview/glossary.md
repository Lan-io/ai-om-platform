# Glossary

Code and commits are in English; project docs are in Chinese. Chinese UI terms are given where they appear in outputs.

## Collection

| Term | Meaning |
| --- | --- |
| Profile | A named command set with a success rule: `basic` (frozen: identity, CPU/memory, interfaces, config), `standard` (stack/HA, environment, alarms, logs, clock/NTP), `deep` (placeholder). See [Profiles](../primitives/profiles.md). |
| `CollectCommand` | One table row: logical `name`, CLI `command`, `required`, `is_config`, and an optional parser `section`. |
| Planned table | The command list chosen for a run, before execution. Passed to `plugin.parse(commands=...)`. Not filtered by success. |
| Series profile | A verified model + software token that edits one section of the standard table (`profiles/capabilities.py`). Only Huawei USG9560 temperature today. |
| Plumbed section | A parser section that reads caller-supplied command names and may therefore accept a renamed command. Declared by `VendorPlugin.plumbed_sections()`; only H3C `alarms`. |
| Vendor plugin | Implementation of `VendorPlugin` (`supports`, `commands`, `plumbed_sections`, `parse`, `skip_reason`, `not_implemented_message`). One each for Huawei, H3C, DPtech. |
| Inventory | `docs/device-inventory.json`, the only device list. |
| Device id | Stable `dev-xx` id; the directory name under every date tree. |
| `nmclaw` | The read-only SSH account. |
| TOFU | Trust on first use: an unknown host key is appended to `known_hosts`; a changed key is refused. |
| CLI reject phrase | Device error text (`unrecognized command`, `too many parameters`, …) that marks a short output as a failed command (`aion/cli_reject.py`). |
| Idle timeout | The read timer restarts only when real body bytes arrive, not on paging echo or control bytes. The partial buffer is kept. |

## Data

| Term | Meaning |
| --- | --- |
| `meta_<profile>.json` | Per-device truth for one profile run: every command's `ok`, `bytes`, `nonblank`, `error`. `meta.json` is a last-run copy. |
| `summary_<profile>.json` | Per-day batch truth from a `--all` run. `summary.json` is a last-run copy. |
| `inputs` | Map in a section JSON from sub-section (`power`, `fans`, `temperature`, `alarms`, `traps`, `logs`, `ntp`) to the commands the parser actually read. |
| `nonblank` | `bool(text.strip())` for a command's output. A whitespace-only success has `bytes > 0` and `nonblank = false`. |
| `alarm_outcome` | H3C alarm chain result: `rows`, `empty` (valid zero), or `unevaluated` (no alarm table accepted). |
| `foreign_commands` | H3C alarm candidates that succeeded but were not an alarm table. |
| Parse warning | A visibility-only data-quality hint: `command_failed`, `environment_unparsed`, `log_timestamps_unparsed`, `missing_file`, `json_invalid`, `json_unexpected_type`. Never deducts. Shown as 解析提示. |
| `analysis.json` | `reports/YYYY-MM-DD/analysis.json`, the day's analysis truth. |
| Program root / data root | The git checkout vs the tree holding `raw/ data/ reports/ backups/ logs/`. Same directory unless `AION_DATA_ROOT` or `paths.data_root` is set. |

## Risk and scoring

| Term | Meaning |
| --- | --- |
| P0–P3 | Risk severities. P0 = collection failure on a core/critical device. Full table in [Risk detection](../features/risk-detection.md). |
| Deduction | Points one risk row removes from 100. |
| Health score | `100 − Σ deductions`, clamped to 0–100. |
| `risk_level` | `CRITICAL` (any P0), `HIGH` (any P1), `MEDIUM` (any P2), else `LOW`. |
| Core or critical | `role = core` or `critical` in `tags`. |
| `outcome` | Per device: `risk`, else `parse_warning` (解析待确认), else `ok`. |
| Trend | 新增 (new), 历史未恢复 / 连续 N 天 (continuing), 今日消失 (resolved). Age comes from the report chain, never the device clock. |
| `backup_status` | `present` 有备份, `missing_today` 缺当日, `unchanged` 与上次相同, `changed` 有变更, `not_applicable`. Visible only; does not score. |

## Operations

| Term | Meaning |
| --- | --- |
| Day batch | The four daily tasks: basic 02:30, standard 03:30, report 04:00, registration 04:15 (ends with an index rebuild). |
| Pipeline lock | `temp/recovery/pipeline.lock`, a kernel exclusive file handle held by one daily stage at a time. Busy → exit 3, stage skipped. |
| Recovery coordinator | `aion.recovery`, a serial catch-up for missed stages. On `main`, not registered. |
| Cockpit | The offline read-only workbench at `127.0.0.1:8766`. |
| Cockpit index | `data/cockpit.sqlite`, a derived, rebuildable cache. |

## Vendor terms

| Term | Meaning |
| --- | --- |
| VRP / Comware / Conplat | Huawei / H3C / DPtech network OS. |
| CSS / iStack | Huawei chassis cluster (S12700E) / access-switch stacking. |
| IRF | H3C stacking. |
| VSM | DPtech LSW stacking. |
| hotbackup | DPtech ADX active/standby HA. |
| LSW / ADX | DPtech switch / load-balancer lines. |
| WLC | Wireless LAN controller (Huawei AC6005). |
