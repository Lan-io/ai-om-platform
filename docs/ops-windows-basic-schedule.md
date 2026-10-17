# Windows 每日 basic `--all` 任务计划

采集机（本机 Windows）用任务计划程序每天跑一轮只读 basic 巡检。  
**只调度 basic**，不调度 standard。

等价命令：

```text
python scripts/collect.py --profile basic --all
```

这条命令不带 `--date`。采集日就是采集机当天。不要追加 `--date` 去写历史或未来目录：
过去或未来日期会在连设备之前以退出码 2 拒绝。
已有 `data/` 要重出日报，用 `generate_daily_report.py --date`，那不是再采集一次。

包装脚本优先用仓库 `.venv\Scripts\python.exe`（已验证的 3.11 全路径）。

## 文件

| 路径 | 作用 |
| --- | --- |
| `scripts/run_basic_all.ps1` | 包装脚本（禁止 bat）。按脚本位置切到仓库根，调用 Python，追加写日志，回传 collect 退出码 |
| 本文件 | 注册 / 立即跑 / 核验 / 卸载 / 排查 |

产物约定见 `docs/conventions.md`：`data/YYYY-MM-DD/summary_basic.json` 为当日 basic 批量真源。

## 前提

- 工作目录：程序根 / 仓库根
- Python 3.11+，依赖已装在仓库 `.venv`（含 paramiko 3.x）
- 只读账号 `nmclaw` 的私钥在当前用户 `~/.ssh/`，文件名写在 `docs/device-inventory.json` 的 `ssh_key`
- 产物与日志在数据根（`data/`、`logs/`）；未配置时数据根就是仓库根。不要把盘符写进脚本
- **禁止**把私钥写进脚本或任务参数
- 任务以**当前登录用户**运行（Interactive），以便读到该用户的 `~/.ssh`。若需“不论是否登录都跑”，须改 LogonType 并在本文件改写账户原则（本机未启用）

## 任务参数

| 项 | 值 |
| --- | --- |
| 名称 | `AI-OM-basic-daily` |
| 触发 | 每天 02:30；错过则开机后补跑（StartWhenAvailable） |
| 完整命令行 | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File <仓库根>\scripts\run_basic_all.ps1` |
| 起始于 | 仓库根 |
| 运行账户 | 当前采集用户 Interactive / Limited（须能读 `~/.ssh`） |
| 超时 | 3 小时 |
| 失败策略 | 采集默认 continue（不用 `--fail-fast`） |
| 日志 | 数据根 `logs/basic-all-YYYY-MM-DD.log`（未配置时即仓库根 `logs/`；已 gitignore） |

## 注册（管理员 PowerShell 通常不需要）

在仓库根执行：

```powershell
$repo = (Resolve-Path ".").Path
$ps1  = Join-Path $repo "scripts\run_basic_all.ps1"
$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$ps1`"" `
    -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -Daily -At 02:30
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 3)
$principal = New-ScheduledTaskPrincipal `
    -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive `
    -RunLevel Limited
Register-ScheduledTask `
    -TaskName "AI-OM-basic-daily" `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Principal $principal `
    -Description "AI-OM-Platform daily read-only basic --all" `
    -Force
```

## 立即运行（验收）

```powershell
Start-ScheduledTask -TaskName "AI-OM-basic-daily"
Get-ScheduledTask -TaskName "AI-OM-basic-daily" | Select-Object TaskName, State
Get-ScheduledTaskInfo -TaskName "AI-OM-basic-daily"
```

任务结束后检查：

```text
data/YYYY-MM-DD/summary_basic.json
```

至少确认：`profile=basic`、`mode=all`、`order=inventory-array`、eligible / attempted / succeeded / failed /
skipped。
同目录 `summary.json` 仅为最后一次 batch 兼容副本。  
运行日志：`logs/basic-all-YYYY-MM-DD.log`（不入库）。

也可在仓库根直接跑包装脚本（与任务同一入口）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_basic_all.ps1
```

## 查询 / 停用 / 删除

```powershell
Get-ScheduledTask -TaskName "AI-OM-basic-daily"
Disable-ScheduledTask -TaskName "AI-OM-basic-daily"
Enable-ScheduledTask -TaskName "AI-OM-basic-daily"
Unregister-ScheduledTask -TaskName "AI-OM-basic-daily" -Confirm:$false
```

## 常见失败排查

| 现象 | 先查 | 处置 |
| --- | --- | --- |
| 任务未出现 / `Get-ScheduledTask` 找不到 | 是否在本机注册、名称是否为 `AI-OM-basic-daily` | 按上文「注册」重跑；不要另起 standard 任务 |
| 到点没跑，LastRunTime 很旧 | 用户未登录（Interactive）；机器休眠/关机 | 登录采集账户；`StartWhenAvailable` 会在开机后补跑。若必须未登录运行，另改 LogonType 并更新本文件 |
| LastTaskResult ≠ 0，日志无 collect SUMMARY | 包装脚本是否把 Python stderr 当成终止错误 | Windows PowerShell 5.1 上 `$ErrorActionPreference = Stop` 与原生 stderr 的 `2>&1` 管道会在 SUMMARY 和 `exit=` 之前打断脚本。日志只有 start、没有正文和 `exit=` 时先看这个，不要先归因到策略、脚本路径或工作目录。动作仍须 `-ExecutionPolicy Bypass`，工作目录仍是仓库根，入口仍是 `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_basic_all.ps1` |
| 日志有 `[error] unexpected` / 找不到 python | `.venv` 被删或未装依赖 | 恢复 `.venv` 并 `pip install -r requirements.txt`；脚本回退的 `python` 须在该账户 PATH 上 |
| `summary_basic.json` 的 `failed>0` | 单台 SSH / 命令失败，不是调度器假成功 | 看 `devices[].status=fail` 的 id 与 `message`；看当日 `data/YYYY-MM-DD/<id>/meta_basic.json`。环境/账号问题记失败 id，禁止改 required 伪装成功 |
| 退出码 2 | 参数或清单错误（profile / inventory / `--date` 不是本机当天） | 确认动作未改成 `--profile standard`；`docs/device-inventory.json` 可读。`--date` 只能省略或等于本机当天。历史日报走 `generate_daily_report.py`，不要用采集命令补历史目录 |
| 认证失败、读不到私钥 | 任务账户与 `~/.ssh` 不一致；`ssh_key` 不是文件名 | 私钥只放用户 `~/.ssh/<ssh_key>`；禁止在任务参数里写密钥或口令 |
| 日志在但 `summary_basic.json` 没有 | 看日志是否写到别的盘符/旧工作目录 | 包装脚本用 `$PSScriptRoot` 定位仓库根；不要从别的目录复制一份脚本单独跑 |

collect 退出码：`0` 应采全部成功 / `1` 至少一台采集失败 / `2` 参数、清单或非当天 `--date`。  
调度器 `LastTaskResult` 与包装脚本 exit 一致。包装脚本不传 `--date`。

四个日批包装在写 `start` 之前共用程序根 `temp/recovery/pipeline.lock`。锁被占用则退出码 3，日志含
`skip=lock`，此时还不启动 Python。退出码 3 不是设备失败（1），也不是完成（0）。打不开锁是退出码 4。
漏窗补齐见 `docs/ops-windows-recovery.md`。该协调器尚未部署，不改 02:30，也不另开第五个日批任务。

## 离开办公网

采集机不在办公网时不要采集。四个日批都开了 StartWhenAvailable，
机器醒来会在同一秒把 basic、standard、日报、登记一起补跑。
日报会在当天 `data/` 出现之前以退出码 2 结束。
登记表会把这一天空索引写进去，采集写完后不会自动再重建。

回到办公网之后再补，不要四件套同一秒启动：

- 2026-09-25：失败记录已经在盘上。只补日报，再跑登记（登记会重建索引）。不要为这一天再登设备。
- 2026-09-26 至 2026-09-28：采集被中断，没有 summary。按 basic、standard、日报、登记的顺序各跑完一轮。

仍用现有包装脚本，不传 `--date`。采集写的是动手那一天的目录，不是上面列出的历史日期。
不要给 `collect.py` 加 `--date 2026-09-26` 这类参数去补造原始数据。
已落盘的日期要重出日报，用 `generate_daily_report.py --date`。不改触发时间，不提高并发。

## 禁止

- 禁止改 `src/aion/profiles/basic.py` 命令表
- 禁止改动本任务的时间、脚本或任务名；standard 日批见 `docs/ops-windows-standard-schedule.md`
- 禁止提交 `raw/`、`data/`、`logs/`、`backups/` 运行时数据
- 禁止把 SSH 私钥路径写进脚本或任务
- 禁止用 `.bat` 替代本包装脚本
