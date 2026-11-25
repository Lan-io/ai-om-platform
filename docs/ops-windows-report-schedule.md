# Windows 每日巡检日报任务计划

采集机在 basic / standard 日批之后，用任务计划程序生成当日正式日报。  
**只调度日报**，不采集。不改动 `AI-OM-basic-daily` / `AI-OM-standard-daily`。

等价命令：

```text
python scripts/generate_daily_report.py --no-markdown
```

`--no-markdown`：正式只写 `analysis.json` + `daily_inspection.html`，不写调试用 `daily_inspection.md`。  
包装脚本优先用仓库 `.venv\Scripts\python.exe`。

## 文件

| 路径 | 作用 |
| --- | --- |
| `scripts/run_report_daily.ps1` | 包装脚本（禁止 bat）。按脚本位置切到仓库根，调用日报入口，追加写日志，回传退出码 |
| 本文件 | 注册 / 立即跑 / 核验 / 卸载 / 排查 |

正式产物见 `docs/conventions.md` / `docs/reporting.md`：`reports/YYYY-MM-DD/analysis.json` 与
`daily_inspection.html`。

## 与采集日批的差异

| 项 | basic | standard | report |
| --- | --- | --- | --- |
| 任务名 | `AI-OM-basic-daily` | `AI-OM-standard-daily` | `AI-OM-report-daily` |
| 触发 | 每天 02:30 | 每天 03:30 | 每天 04:00（standard 之后留缓冲） |
| 脚本 | `scripts/run_basic_all.ps1` | `scripts/run_standard_all.ps1` | `scripts/run_report_daily.ps1` |
| 日志 | `logs/basic-all-YYYY-MM-DD.log` | `logs/standard-all-YYYY-MM-DD.log` | `logs/report-daily-YYYY-MM-DD.log` |
| 真源 / 产物 | `summary_basic.json` | `summary_standard.json` | `analysis.json` + `daily_inspection.html` |
| 超时 | 3 小时 | 4 小时 | 30 分钟 |

日报只读当日 `data/YYYY-MM-DD/` 与 `docs/device-inventory.json`，不登录设备、不调用模型。

## 前提

- 工作目录：程序根 / 仓库根。`reports/` 与日志在数据根（未配置时即仓库根）。不要把盘符写进脚本
- Python 3.11+，依赖已装在仓库 `.venv`（含 jinja2；日报不另装依赖）
- 当日 `data/YYYY-MM-DD/` 已存在（通常由 02:30 basic、03:30 standard 写出）
- **不需要** SSH 私钥；本任务不采集
- 任务以**当前登录用户**运行（Interactive），与采集日批同一账户即可。若需“不论是否登录都跑”，须改 LogonType 并在本文件改写账户原则（本机未启用）
- aiom（2026-11-20 起，owner 决定）：运行账户为本机非管理员 `aiomsvc`，登录类型 Password（不论是否登录都运行），用 `deploy/aiom/register_aiom_tasks.ps1` 注册。本页的 Interactive 片段只适用于 gw，gw 下线后改写。见 `docs/ops-migrate-gw-to-vm.md`

## 任务参数

| 项 | 值 |
| --- | --- |
| 名称 | `AI-OM-report-daily` |
| 触发 | 每天 04:00。注册片段带 StartWhenAvailable。该标志不是漏窗后的按序自动补跑 |
| 完整命令行 | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File <仓库根>\scripts\run_report_daily.ps1` |
| 起始于 | 仓库根 |
| 运行账户 | 当前采集用户 Interactive / Limited |
| 超时 | 30 分钟 |
| 失败策略 | 当日 `data/` 不存在则日报 exit 2（见下） |
| 日志 | `logs/report-daily-YYYY-MM-DD.log`（按日 append；`logs/` 已 gitignore） |
| 正式产物 | `reports/YYYY-MM-DD/analysis.json`、`daily_inspection.html` |

## 注册（管理员 PowerShell 通常不需要）

在仓库根执行（不要用 basic / standard 的任务名或脚本路径）：

```powershell
$repo = (Resolve-Path ".").Path
$ps1  = Join-Path $repo "scripts\run_report_daily.ps1"
$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$ps1`"" `
    -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -Daily -At 04:00
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
$principal = New-ScheduledTaskPrincipal `
    -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive `
    -RunLevel Limited
Register-ScheduledTask `
    -TaskName "AI-OM-report-daily" `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Principal $principal `
    -Description "AI-OM-Platform daily inspection report (HTML + analysis.json, no markdown)" `
    -Force
```

## 立即运行（验收）

```powershell
Start-ScheduledTask -TaskName "AI-OM-report-daily"
Get-ScheduledTask -TaskName "AI-OM-report-daily" | Select-Object TaskName, State
Get-ScheduledTaskInfo -TaskName "AI-OM-report-daily"
```

任务结束后检查：

```text
reports/YYYY-MM-DD/analysis.json
reports/YYYY-MM-DD/daily_inspection.html
```

不应新写 `reports/YYYY-MM-DD/daily_inspection.md`（包装脚本固定 `--no-markdown`）。  
运行日志：`logs/report-daily-YYYY-MM-DD.log`（不入库）。

也可在仓库根直接跑包装脚本（与任务同一入口）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_report_daily.ps1
```

## 查询 / 停用 / 删除

```powershell
Get-ScheduledTask -TaskName "AI-OM-report-daily"
Disable-ScheduledTask -TaskName "AI-OM-report-daily"
Enable-ScheduledTask -TaskName "AI-OM-report-daily"
Unregister-ScheduledTask -TaskName "AI-OM-report-daily" -Confirm:$false
```

不要对 `AI-OM-basic-daily` / `AI-OM-standard-daily` 执行删除、改触发或改脚本路径。

## 常见失败排查

| 现象 | 先查 | 处置 |
| --- | --- | --- |
| 任务未出现 / `Get-ScheduledTask` 找不到 | 是否在本机注册、名称是否为 `AI-OM-report-daily` | 按上文「注册」重跑；不要改 basic / standard 任务名 |
| `Register-ScheduledTask` 报账户无 SID / 映射 | `$env:USERDOMAIN\$env:USERNAME` 与采集账户不一致（如 WORKGROUP vs 计算机名） | 改用已有日批同一 `UserId`（本机为 `11295`），其余参数不变 |
| 到点没跑，LastRunTime 很旧 | 用户未登录（Interactive）；机器休眠/关机 | 登录采集账户。`StartWhenAvailable` 不保证开机后补跑 |
| LastTaskResult ≠ 0，日志无 start/exit | 包装脚本是否把 Python stderr 当成终止错误 | 有 start 但没有正文和 `exit=` 时，先看是不是 Windows PowerShell 5.1 把 stderr 当成终止错误，不要先归因到策略、脚本路径或工作目录。动作仍须 `-ExecutionPolicy Bypass`，工作目录仍是仓库根，入口仍是 `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_report_daily.ps1` |
| 日志有 `[error] unexpected` / 找不到 python | `.venv` 被删或未装依赖 | 恢复 `.venv` 并 `pip install -r requirements.txt`；脚本回退的 `python` 须在该账户 PATH 上 |
| 退出码 2，日志含 `data/` 不存在 | 当日尚未采集，或任务在 basic/standard 之前跑 | 确认 `data/YYYY-MM-DD/` 存在；04:00 排在 03:30 standard 之后。补跑采集后再手动跑本脚本 |
| 退出码 2，参数错误 | 动作被改成带了非法参数 | 包装脚本只传 `--no-markdown`；不要改成其它 profile 或采集入口 |
| 有 HTML 但多了 `daily_inspection.md` | 有人没用包装脚本、或去掉了 `--no-markdown` | 日批必须走 `run_report_daily.ps1`；调试 MD 可手工生成，非正式交付 |
| 日志在但 `reports/` 没有正式文件 | 看日志是否写到别的盘符/旧工作目录 | 包装脚本用 `$PSScriptRoot` 定位仓库根；不要从别的目录复制一份脚本单独跑 |
| 写到 basic/standard 日志或采集任务被改 | 注册时复制错任务名/脚本 | 本任务只用 `run_report_daily.ps1` 与 `report-daily-*.log`；禁止改 02:30 / 03:30 任务 |

日报退出码：`0` 已写出正式文件（缺摘要/单机 JSON 则该段降级）/ `2` 参数错误或当日 `data/` 不存在。  
调度器 `LastTaskResult` 与包装脚本 exit 一致。包装脚本若拿不到 `$LASTEXITCODE` 则按 `1` 退出。

四个日批包装在写 `start` 之前共用程序根 `temp/recovery/pipeline.lock`。锁被占用则退出码 3，日志含
`skip=lock`，此时还不启动 Python。退出码 3 不是日报失败，也不是完成（0）。打不开锁是退出码 4。
漏窗协调器代码已合入 main，尚未注册。说明见 `docs/ops-windows-recovery.md`。
不改 04:00，也不另开第五个日批任务。本文件不是注册、改任务或回填的授权。

## 离开办公网

采集机不在办公网时不要采集。

四个日批的注册片段都带 `StartWhenAvailable`。该属性不是安全串行恢复，
也不表示四个独立任务会按 basic、standard、日报、登记的依赖顺序自动补跑。

已经记下的现场事实：

- 2026-10-15：basic 在 02:34 完成。02:59 与 03:01 有 Windows Update 重启。
  standard、日报、登记没有当日包装日志。13:55 这三个任务是 Ready 且没有在跑。
  16:46，以及 2026-10-16 00:23，它们的 `NumberOfMissedRuns` 仍是 1。
  任务计划程序操作日志当时是关闭的，没有事件写明引擎因何没有启动。
  不要把空的 `EndBoundary` 写成已经证实的跳过原因。
- 2026-09-25、2026-09-26、2026-10-08：多个日批在同一秒启动。日报在当天
  `data/` 出现之前以退出码 2 结束，登记在数据还没有时重建了索引。
  这些启动发生在四个包装取得 `temp/recovery/pipeline.lock` 之前。

现在的四个包装在写 `start` 之前抢这把锁。抢不到则退出码 3，日志是 `skip=lock`，
该阶段的 Python 不启动。跳过不是排队等待，也不是按依赖顺序补跑。

正常夜里仍是 02:30、03:30、04:00、04:15 的时钟触发。漏窗协调器的代码已在 main
（`78b48d7`，PR #62），没有注册恢复任务。`config/recovery.yaml` 不存在，也未获批准。
2026-10-19 的只读预检结论是 `READY_FOR_OPERATOR_DECISION`。现有配置和设备清单里
没有可安全推荐的办公网探测锚点。负责人尚未批准 host、port、timeout，以及是否允许备用。
LAN-121 仍未完成最终验收。

记录在案的约束，不是施工单：

- 不要四个任务同一秒启动。
- 包装脚本不传 `--date`。采集写入动手那一天，不是历史日期。
- 不要用 `collect.py --date` 补造原始数据。
- 已落盘的日期要重出日报，用 `generate_daily_report.py --date`。
- 2026-09-25 的失败记录已经在盘上。当时写的是只补日报再跑登记，不要为这一天再登设备。
- 2026-09-26 至 2026-09-28 的采集被中断，没有 summary。当时写的是按顺序各跑完一轮。
- 2026-10-15 不回补。

上述记录不是授权。不得据此注册恢复任务、修改任务计划程序、手动补采，或回填 2026-10-15。
不改触发时间，不提高并发。

## 禁止

- 禁止改 `src/aion/profiles/` 命令表、parsers、`risk_engine`、报告模板
- 禁止改动 `AI-OM-basic-daily` / `AI-OM-standard-daily` 的触发时间或脚本路径
- 禁止提交 `raw/`、`data/`、`logs/`、`reports/`、`backups/` 运行时数据
- 禁止把 SSH 私钥路径写进脚本或任务
- 禁止用 `.bat` 替代本包装脚本
- 禁止在本任务中调用模型或引入新依赖
