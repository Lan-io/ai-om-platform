# Registration

Active contributors: LanPZ, Lan-io

## Purpose

The registration package builds `reports/YYYY-MM-DD/registration.xlsx`. It lists every device in the inventory, then overlays that day's inspection results where they exist. A missing day still produces a full workbook, with the inspection columns set to `无`. It uses openpyxl only, reads files from disk, never touches devices, and never calls a model.

It is the companion of [Report rendering](report.md): it reuses the day's `analysis.json` rather than keeping a second rule set. See [Analysis pipeline](analysis/index.md) for how that file is produced.

## Key abstractions

| Name | Where | Role |
| --- | --- | --- |
| `COLUMNS` | `src/aion/registration/assemble.py` | The 20 workbook columns, from 设备ID to 备注. |
| `RegistrationRow` | `src/aion/registration/assemble.py` | Frozen dataclass. Holds the cell text plus flags (`cpu_flag`, `mem_flag`, `temp_flag`, `power_flag`, `risk_flag`, `parse_flag`) used for styling. |
| `assemble_rows` | `src/aion/registration/assemble.py` | One row per inventory device, in inventory order. |
| `write_registration_xlsx` | `src/aion/registration/xlsx.py` | Paints a single sheet, `设备登记`, and saves it. |
| `generate_registration` | `src/aion/registration/cli.py` | Resolves paths, assembles, writes. |

## How it works

### Row assembly

`assemble_rows` loads devices with `load_inventory` and takes thresholds from `get_thresholds` (see [Platform services](platform-services.md)). Per device it reads, from `data/YYYY-MM-DD/<device-id>/`: `identity.json`, `meta_basic.json`, `meta_standard.json`, `resources.json`, `environment.json`. It also reads `summary_basic.json` and `summary_standard.json` from the day directory.

| Column group | Source and rule |
| --- | --- |
| Hostname, model | `identity.json` value wins over inventory when non-empty. The 备注 column then says the value came from the day's identity. |
| 当日basic, 当日standard | Summary status (`ok`, `fail`, `skipped`), else meta `success`, else `无`. |
| 配置备份 | Prefers `inspected[].backup_status` in the day's `analysis.json`, shown with the continuity label. A changed backup appends a short change summary, clipped to 80 characters. Without analysis data it falls back to `有` or `无`, based on `config_backup.json` or a non-empty backup file. |
| CPU%, 内存%, 温度℃, 电源 | From `resources.json` and `environment.json`. Cells flag yellow at the P3 threshold and red at the P2 threshold. Temperature flags at the abnormal threshold. Power flags faulty supplies and ignores absent ones. |
| 风险, 异常摘要 | Worst severity for the device, with a count when there are several, plus problem titles. Uninspected devices show `—`; inspected devices with no risk show `无`. |
| 解析提示 | Read only from `parse_warnings` in the day's `analysis.json`. Does not change scoring. |
| 备注 | Disabled flag, identity overrides, basic and standard failure messages, inventory notes. |

### Risk source

`_load_analysis_risks` reads `risks` from the day's `analysis.json`. If that file is missing and the day's data directory exists, `_fallback_risks` runs `load_day` and `analyze_day` in memory. It does not write anything.

### Workbook styling

`src/aion/registration/xlsx.py` writes a navy and cyan sheet with a title block, a header at row 4, and data from row 5. It sets landscape A4, fit to one page wide, repeated title rows, a footer with page numbers, frozen panes and an autofilter.

- Backup cells: `无` or `缺当日` render red. `有`, `有备份` and `与上次相同` render green. `有变更` renders bold without a fill.
- Rows with a P0 or P1 risk get a light red row fill, and the 风险 cell is red.
- A device with parse warnings gets a yellow 解析提示 cell.
- Failed status cells are red, `ok` cells green.

## Integration points

- Inputs: `docs/device-inventory.json` (or `--inventory`), `data/YYYY-MM-DD/`, `reports/YYYY-MM-DD/analysis.json`, `backups/YYYY-MM-DD/`.
- Output: `reports/YYYY-MM-DD/registration.xlsx`, path from `registration_xlsx_file` in `src/aion/paths.py`.
- Exit codes: `0` workbook written; `2` for `InventoryError` or `ConfigError` (including license failure); `1` for `OSError` such as an unwritable file.
- Scheduled wrapper: `scripts/run_registration_daily.ps1` runs `scripts/generate_registration.py`, then `scripts/rebuild_cockpit_index.py`. Exit `2` from registration skips the rebuild. Exit `1` still rebuilds. The wrapper exits with the larger of the two codes. See [Daily inspection workflow](../features/daily-inspection-workflow.md).

```text
python scripts/generate_registration.py [--date YYYY-MM-DD] [--inventory PATH] [--config PATH] [--root PATH]
```

## Entry points for modification

- Add or reorder a column: update `COLUMNS` and `RegistrationRow.as_tuple` in `src/aion/registration/assemble.py`, then `_COL_WIDTHS` and `_paint_row` in `src/aion/registration/xlsx.py`. The column index is looked up by name.
- Change a flag threshold: do it through settings, not in this package. See [Configuration reference](../reference/configuration.md).
- Change risk grading: use the analysis package. Registration must not hold its own rules.
- Do not add pandas.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/registration/assemble.py` | Row assembly and day overlay. |
| `src/aion/registration/xlsx.py` | Workbook layout and styling. |
| `src/aion/registration/cli.py` | Arguments, path resolution, exit codes. |
| `src/aion/registration/__init__.py` | Re-exports `main`. |
| `scripts/generate_registration.py` | Command-line wrapper. |
| `scripts/run_registration_daily.ps1` | Scheduled wrapper with trailing cockpit index rebuild. |
