# Windows 每日 standard `--all` 任务计划

采集机每日跑一轮只读 standard 巡检。  
独立于 `AI-OM-basic-daily`（02:30 / `run_basic_all.ps1` / `summary_basic.json`）。

等价命令：

```text
python scripts/collect.py --profile standard --all
```

这条命令不带 `--date`。采集日就是采集机当天。不要追加 `--date` 去写历史或未来目录：
过去或未来日期会在连设备之前以退出码 2 拒绝。
已有 `data/` 要重出日报，用 `generate_daily_report.py --date`，那不是再采集一次。

包装脚本优先用仓库 `.venv\Scripts\python.exe`。

## 文件

| 路径 | 作用 |
| --- | --- |
| `scripts/run_standard_all.ps1` | 切到仓库根，跑 standard `--all`，写日志，回传退出码 |
| 本文件 | 注册 / 立即跑 / 核验 / 卸载 / 排查 |

真源：`data/YYYY-MM-DD/summary_standard.json`。

## 与 basic 日批的差异

| 项 | basic | standard |
| --- | --- | --- |
| 任务名 | `AI-OM-basic-daily` | `AI-OM-standard-daily` |
| 触发 | 每天 02:30 | 每天 03:30 |
| 脚本 | `scripts/run_basic_all.ps1` | `scripts/run_standard_all.ps1` |
| 日志 | `logs/basic-all-YYYY-MM-DD.log` | `logs/standard-all-YYYY-MM-DD.log` |
| 真源 | `summary_basic.json` | `summary_standard.json` |
| 超时 | 3 小时 | 4 小时 |

## 前提

- 工作目录：程序根 / 仓库根。产物与日志在数据根（未配置时即仓库根）。不要把盘符写进脚本
- `.venv` 已装 paramiko 3.x
- 私钥在当前用户 `~/.ssh/`，文件名见 inventory `ssh_key`
- 与 basic 同一采集账户（Interactive）
- aiom（2026-11-20 起，owner 决定）：运行账户为本机非管理员 `aiomsvc`，登录类型 Password（不论是否登录都运行），用 `deploy/aiom/register_aiom_tasks.ps1` 注册。本页的 Interactive 片段只适用于 gw，gw 下线后改写。见 `docs/ops-migrate-gw-to-vm.md`

## 任务参数

| 项 | 值 |
| --- | --- |
| 名称 | `AI-OM-standard-daily` |
| 触发 | 每天 03:30。注册片段带 StartWhenAvailable。该标志不是漏窗后的按序自动补跑 |
| 完整命令行 | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File <仓库根>\scripts\run_standard_all.ps1` |
| 起始于 | 仓库根 |
| 运行账户 | 当前采集用户 Interactive / Limited |
| 超时 | 4 小时 |
| 失败策略 | 不用 `--fail-fast` |
| 日志 | `logs/standard-all-YYYY-MM-DD.log` |

## 注册

在仓库根执行（不要用 basic 的任务名或脚本路径）：

```powershell
$repo = (Resolve-Path ".").Path
$ps1  = Join-Path $repo "scripts\run_standard_all.ps1"
$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$ps1`"" `
    -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -Daily -At 03:30
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 4)
$principal = New-ScheduledTaskPrincipal `
    -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive `
    -RunLevel Limited
Register-ScheduledTask `
    -TaskName "AI-OM-standard-daily" `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Principal $principal `
    -Description "AI-OM-Platform daily read-only standard --all" `
    -Force
```

## 立即运行

```powershell
Start-ScheduledTask -TaskName "AI-OM-standard-daily"
Get-ScheduledTaskInfo -TaskName "AI-OM-standard-daily"
```

结束后检查 `data/YYYY-MM-DD/summary_standard.json`：`profile=standard`、`mode=all`、eligible / attempted /
succeeded / failed / skipped。
日志：`logs/standard-all-YYYY-MM-DD.log`。

手动同一入口：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_standard_all.ps1
```

## 查询 / 停用 / 删除

```powershell
Get-ScheduledTask -TaskName "AI-OM-standard-daily"
Disable-ScheduledTask -TaskName "AI-OM-standard-daily"
Enable-ScheduledTask -TaskName "AI-OM-standard-daily"
Unregister-ScheduledTask -TaskName "AI-OM-standard-daily" -Confirm:$false
```

不要对 `AI-OM-basic-daily` 执行删除或改触发。

## 常见失败排查

| 现象 | 先查 | 处置 |
| --- | --- | --- |
| 找不到任务 | 名称是否为 `AI-OM-standard-daily` | 按上文注册；不要改 basic 任务 |
| 到点没跑 | 用户未登录；机器休眠 | 登录采集账户。StartWhenAvailable 不保证开机后补跑 |
| LastTaskResult ≠ 0，无 SUMMARY | 包装脚本是否把 Python stderr 当成终止错误 | 日志只有 start、没有正文和 `exit=` 时，先看是不是 Windows PowerShell 5.1 把 stderr 当成终止错误，不要先归因到 ExecutionPolicy、工作目录或脚本路径。动作仍须 Bypass，工作目录仍是仓库根，脚本仍是 `run_standard_all.ps1` |
| 找不到 python | `.venv` 缺失 | 恢复 venv 并安装 `requirements.txt` |
| `summary_standard.json` failed>0 | 单台 SSH/命令失败 | 记失败 id；看 `meta_standard.json`；不改 required 伪装成功 |
| 退出码 2 | 参数、清单，或 `--date` 不是本机当天 | 确认 `--profile standard`；inventory 可读。`--date` 只能省略或等于本机当天。历史日报走 `generate_daily_report.py`，不要用采集命令补历史目录 |
| 读不到私钥 | 任务账户与 `~/.ssh` 不一致 | 密钥只放 `~/.ssh/<ssh_key>` |
| 写到 basic 日志或 basic 任务被改 | 注册时复制错任务名/脚本 | 本任务只用 `run_standard_all.ps1` 与 `standard-all-*.log` |

collect 退出码：`0` 全部成功 / `1` 至少一台失败 / `2` 参数、清单或非当天 `--date`。包装脚本不传 `--date`。

四个日批包装在写 `start` 之前共用程序根 `temp/recovery/pipeline.lock`。锁被占用则退出码 3，日志含
`skip=lock`，此时还不启动 Python。退出码 3 不是设备失败（1），也不是完成（0）。打不开锁是退出码 4。
漏窗协调器代码已合入 main，尚未注册。说明见 `docs/ops-windows-recovery.md`。
不改 03:30，也不另开第五个日批任务。本文件不是注册、改任务或回填的授权。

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

- 禁止改 basic / standard 命令表
- 禁止改动 `AI-OM-basic-daily`
- 禁止 `.bat`
- 禁止提交 `raw/`、`data/`、`logs/`、密钥
