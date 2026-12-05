# Windows 每周数据保留清理任务计划

采集机按天保留 raw / data / backups / logs / reports，删除超龄日期目录（或 `logs/` 下带日期的文件名）。  
**只调度清理**，不采集、不生成日报。  
不改动 `AI-OM-basic-daily` / `AI-OM-standard-daily` / `AI-OM-report-daily` 的名称与触发时间。

等价命令：

```text
python scripts/cleanup_old_data.py
python scripts/cleanup_old_data.py --dry-run
python scripts/cleanup_old_data.py --date-ref YYYY-MM-DD --dry-run
```

预览用 `--dry-run`（只打印将删路径）。包装脚本跑正式删除。  
包装脚本优先用仓库 `.venv\Scripts\python.exe`。

保留策略是**按天计数**，不是 GFS。审计建议的「backups 月度快照」未实现，后续若需要再加。默认天数见 `config/settings.example.yaml` 的
`retention:`；本机 `config/settings.yaml` 可覆盖。缺配置则用代码内默认值。

## 文件

| 路径 | 作用 |
| --- | --- |
| `scripts/cleanup_old_data.py` | 清理入口（纯 Python） |
| `scripts/run_cleanup.ps1` | 包装脚本（禁止 bat）。按脚本位置切到仓库根，写日志，回传退出码 |
| 本文件 | 注册 / 立即跑 / 核验 / 卸载 / 排查 |

规则见 `docs/conventions.md`：只删 `YYYY-MM-DD` 目录或 `logs/*YYYY-MM-DD*` 文件；不动 `.gitkeep`；即使保留天数写成 0 也不删
`--date-ref` 当天（默认今天）。

## 与日批的差异

| 项 | basic | standard | report | cleanup |
| --- | --- | --- | --- | --- |
| 任务名 | `AI-OM-basic-daily` | `AI-OM-standard-daily` | `AI-OM-report-daily` | `AI-OM-cleanup-weekly` |
| 触发 | 每天 02:30 | 每天 03:30 | 每天 04:00 | 每周日 05:00 |
| 脚本 | `scripts/run_basic_all.ps1` | `scripts/run_standard_all.ps1` | `scripts/run_report_daily.ps1` | `scripts/run_cleanup.ps1` |
| 日志 | `logs/basic-all-YYYY-MM-DD.log` | `logs/standard-all-YYYY-MM-DD.log` | `logs/report-daily-YYYY-MM-DD.log` | `logs/cleanup-YYYY-MM-DD.log` |
| 超时 | 3 小时 | 4 小时 | 30 分钟 | 30 分钟 |

## 默认保留天数

| 目录 | 天数 |
| --- | --- |
| `raw/` | 30 |
| `data/` | 90 |
| `backups/` | 180 |
| `logs/` | 90 |
| `reports/` | 365 |

判定：`(date-ref − 目录日期) >= 保留天数` 则删除。date-ref 当天永远保留。

## 前提

- 工作目录：程序根 / 仓库根（由 `$PSScriptRoot` / `Resolve-Path` 推导，禁止把盘符写进脚本）。无 `--root` 时清数据根，未配置时即仓库根
- Python 3.11+，依赖已装在仓库 `.venv`（不另装依赖）
- **不需要** SSH 私钥；本任务不登录设备
- 运行账户与三份日批相同即可。注册时优先复用已有任务的 Principal，避免 WORKGROUP 下 `USERDOMAIN\USERNAME` 映射失败
- aiom：本任务**目前未注册**（与 gw 一致，见 `docs/ops-migrate-gw-to-vm.md`「待决」）。若将来注册，运行账户为本机非管理员 `aiomsvc`，登录类型 Password。`deploy/aiom/register_aiom_tasks.ps1` 只注册四个日批，但每次运行都会重置 `aiomsvc` 密码，并把其它以 `aiomsvc` 运行的任务（含手工注册的本任务）一并更新为新密码（LAN-172）。本页的 Interactive 片段只适用于 gw

## 任务参数

| 项 | 值 |
| --- | --- |
| 名称 | `AI-OM-cleanup-weekly` |
| 触发 | 每周日 05:00（日报 04:00 之后）。注册片段带 StartWhenAvailable。该标志不是漏窗后的自动补跑 |
| 完整命令行 | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File <仓库根>\scripts\run_cleanup.ps1` |
| 起始于 | 仓库根 |
| 运行账户 | 与现有日批同一账户（Interactive / Limited） |
| 超时 | 30 分钟 |
| 日志 | `logs/cleanup-YYYY-MM-DD.log`（按日 append；`logs/` 已 gitignore） |

## 注册

在仓库根执行。账户**禁止写死用户名**：先复用已注册日批的 Principal；没有日批时再用 `USERDOMAIN\用户` → `计算机名\用户` → 裸用户名回退。

```powershell
$repo = (Resolve-Path ".").Path
$ps1  = Join-Path $repo "scripts\run_cleanup.ps1"
$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$ps1`"" `
    -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At 05:00
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30)

$principal = $null
foreach ($name in @("AI-OM-standard-daily", "AI-OM-basic-daily", "AI-OM-report-daily")) {
    $existing = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    if ($existing -and $existing.Principal) {
        $principal = $existing.Principal
        break
    }
}
if (-not $principal) {
    $user = $env:USERNAME
    $candidates = @(
        $(if ($env:USERDOMAIN) { "$env:USERDOMAIN\$user" }),
        $(if ($env:COMPUTERNAME) { "$env:COMPUTERNAME\$user" }),
        $user
    ) | Where-Object { $_ }
    $principal = New-ScheduledTaskPrincipal `
        -UserId $candidates[0] `
        -LogonType Interactive `
        -RunLevel Limited
}

Register-ScheduledTask `
    -TaskName "AI-OM-cleanup-weekly" `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Principal $principal `
    -Description "AI-OM-Platform weekly retention cleanup (day-count, not GFS)" `
    -Force
```

不要改 02:30 / 03:30 / 04:00 三个已有任务。

## 立即运行（验收）

先 dry-run（不删）：

```powershell
.\.venv\Scripts\python.exe scripts\cleanup_old_data.py --dry-run
```

包装脚本（正式删除，与任务同一入口）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_cleanup.ps1
```

或：

```powershell
Start-ScheduledTask -TaskName "AI-OM-cleanup-weekly"
Get-ScheduledTaskInfo -TaskName "AI-OM-cleanup-weekly"
```

日志：`logs/cleanup-YYYY-MM-DD.log`，应含 `start` 与 `exit`。不入库。

## 查询 / 停用 / 删除

```powershell
Get-ScheduledTask -TaskName "AI-OM-cleanup-weekly"
Disable-ScheduledTask -TaskName "AI-OM-cleanup-weekly"
Enable-ScheduledTask -TaskName "AI-OM-cleanup-weekly"
Unregister-ScheduledTask -TaskName "AI-OM-cleanup-weekly" -Confirm:$false
```

不要对 `AI-OM-basic-daily` / `AI-OM-standard-daily` / `AI-OM-report-daily` 执行删除或改触发。

## 常见失败排查

| 现象 | 先查 | 处置 |
| --- | --- | --- |
| 找不到任务 | 名称是否为 `AI-OM-cleanup-weekly` | 按上文注册；不要改三个日批 |
| `Register-ScheduledTask` 报账户无 SID | `USERDOMAIN\USERNAME` 在 WORKGROUP 下映射失败 | 复用已有日批 Principal（上面的脚本已这样做） |
| LastTaskResult ≠ 0，无 start/exit | ExecutionPolicy、工作目录、脚本路径 | 必须 Bypass；工作目录仓库根；确认指向 `run_cleanup.ps1` |
| 找不到 python | `.venv` 缺失 | 恢复 venv 并安装 `requirements.txt` |
| 退出码 1 | 某个过期目录删不掉（文件被占用、权限） | 看日志 `[error] … not deleted`；其余过期目录已照常删除，处理后下周自动重试 |
| 退出码 2 | `--date-ref` 非法或晚于今天，或 `retention` 不是非负整数 | 看日志 `[error]`；对照 `settings.example.yaml` |
| 当天目录被删 | 不应发生 | 报缺陷：date-ref 当天必须保护 |
| `.gitkeep` 消失 | 不应发生 | 清理只认日期名 |
| 三个日批时间被改 | 注册时复制错任务名 | 立刻停手；本任务只用 `run_cleanup.ps1` |

清理退出码：`0` 成功（含 dry-run）/ `1` 有路径删不掉（其余照删）/ `2` 参数或配置错误。  
调度器 `LastTaskResult` 与包装脚本 exit 一致。包装脚本若拿不到 `$LASTEXITCODE` 则按 `1` 退出。

## 离开办公网

采集机不在办公网时不要采集。

四个日批的注册片段都带 `StartWhenAvailable`。该属性不是安全串行恢复，
也不表示四个独立任务会按 basic、standard、日报、登记的依赖顺序自动补跑。
本任务的注册片段同样带该标志。2026-10-19 的只读预检没有看到 `AI-OM-cleanup-weekly`。
上文的注册步骤当时未执行。本文不注册它，也不修改四个日批。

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
周清理不拿这把锁，也不插入日批链。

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
- 2026-10-15 不回补。清理任务不要插进任何补跑。

上述记录不是授权。不得据此注册恢复任务、修改任务计划程序、手动补采，或回填 2026-10-15。
不改触发时间，不提高并发。

## 禁止

- 禁止改 basic / standard 命令表、parsers、`risk_engine`、报告模板
- 禁止改动三个已有日批的名称与触发时间
- 禁止提交 `raw/`、`data/`、`logs/`、`reports/`、`backups/` 运行时数据
- 禁止把盘符或账户名写死进脚本
- 禁止用 `.bat` 替代本包装脚本
- 禁止引入新依赖或调用模型
