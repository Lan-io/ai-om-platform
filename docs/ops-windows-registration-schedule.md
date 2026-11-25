# Windows 每日设备登记表任务计划

采集机在日报 04:00 之后生成当日 `registration.xlsx`，并重建驾驶舱索引。  
**只调度登记表这一个 04:15 任务**，不采集、不改日报、不启 8766。不新增第五个日批任务，不改 04:15。不改动 `AI-OM-basic-daily` /
`AI-OM-standard-daily` / `AI-OM-report-daily` 的名称与触发时间。

等价命令（包装脚本按此顺序）：

```text
python scripts/generate_registration.py
python scripts/rebuild_cockpit_index.py
```

`rebuild_cockpit_index.py` 无参数 = 今天。登记表之后 rebuild：登记失败（exit 1）仍 rebuild；只有参数错误（exit 2
且还没跑生成）才跳过。退出码取登记表与 rebuild 中较重者（2 > 1 > 0），写进同一 `logs/registration-YYYY-MM-DD.log`。

默认写今天的 `reports/YYYY-MM-DD/registration.xlsx`。04:15 排在 04:00 日报之后，通常已有
`analysis.json`，风险列、「解析提示」与「配置备份」四态优先读该文件。
包装脚本优先用仓库 `.venv\Scripts\python.exe`，用 `$PSScriptRoot` 定位仓库根。  
**不要**再在 `run_report_daily.ps1` 里调用登记生成（避免与 04:15 双写）。  
**不要**把 `run_cockpit_api.ps1` 登记成任务计划（手动启动仍见 `docs/ops-windows-cockpit.md`）。

## 文件

| 路径 | 作用 |
| --- | --- |
| `scripts/generate_registration.py` | 登记表入口（纯 Python，openpyxl） |
| `scripts/rebuild_cockpit_index.py` | 登记表之后 rebuild `data/cockpit.sqlite`（无参数=今天；不提交） |
| `scripts/run_registration_daily.ps1` | 包装脚本（禁止 bat）。按脚本位置切到仓库根，先登记再 rebuild，写同一日志，回传较重退出码 |
| 本文件 | 注册 / 立即跑 / 核验 / 卸载 / 排查 |

产物见 `docs/conventions.md`：`reports/YYYY-MM-DD/registration.xlsx`；索引 `data/cockpit.sqlite` 为派生层，不入库。

## 与其它任务的差异

| 项 | basic | standard | report | registration |
| --- | --- | --- | --- | --- |
| 任务名 | `AI-OM-basic-daily` | `AI-OM-standard-daily` | `AI-OM-report-daily` | `AI-OM-registration-daily` |
| 触发 | 每天 02:30 | 每天 03:30 | 每天 04:00 | 每天 **04:15**（日报之后） |
| 脚本 | `scripts/run_basic_all.ps1` | `scripts/run_standard_all.ps1` | `scripts/run_report_daily.ps1` | `scripts/run_registration_daily.ps1` |
| 日志 | `logs/basic-all-YYYY-MM-DD.log` | `logs/standard-all-YYYY-MM-DD.log` | `logs/report-daily-YYYY-MM-DD.log` | `logs/registration-YYYY-MM-DD.log` |
| 超时 | 3 小时 | 4 小时 | 30 分钟 | 30 分钟 |

登记表只读清单、当日 `data/`、`backups/` 与可选 `analysis.json`，不登录设备、不调用模型。无当日 data 仍写出全量清单行。  
04:15 多一步 rebuild，仍是这一个任务，不是第五个日批。rebuild 不启 HTTP、不绑端口。

## 前提

- 工作目录：程序根 / 仓库根。`reports/`、`data/cockpit.sqlite` 与日志在数据根（未配置时即仓库根）
- Python 3.11+，依赖已装在仓库 `.venv`（含 openpyxl）
- **不需要** SSH 私钥；本任务不采集
- 运行账户与三份日批相同。注册时**优先复用已有任务的 Principal**，避免 WORKGROUP 下 `USERDOMAIN\USERNAME` 映射失败
- aiom（2026-11-20 起，owner 决定）：运行账户为本机非管理员 `aiomsvc`，登录类型 Password（不论是否登录都运行），用 `deploy/aiom/register_aiom_tasks.ps1` 注册。本页的 Interactive 片段只适用于 gw，gw 下线后改写。见 `docs/ops-migrate-gw-to-vm.md`

## 任务参数

| 项 | 值 |
| --- | --- |
| 名称 | `AI-OM-registration-daily` |
| 触发 | 每天 04:15。注册片段带 StartWhenAvailable。该标志不是漏窗后的按序自动补跑 |
| 完整命令行 | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File <仓库根>\scripts\run_registration_daily.ps1` |
| 起始于 | 仓库根 |
| 运行账户 | 与现有日批同一账户（Interactive / Limited） |
| 超时 | 30 分钟 |
| 日志 | `logs/registration-YYYY-MM-DD.log`（按日 append；`logs/` 已 gitignore） |
| 正式产物 | `reports/YYYY-MM-DD/registration.xlsx`；派生索引 `data/cockpit.sqlite`（不提交） |

## 注册

在仓库根执行。账户**禁止写死用户名**：先复用已注册日批的 Principal；没有日批时再用 `USERDOMAIN\用户` → `计算机名\用户` → 裸用户名回退。

```powershell
$repo = (Resolve-Path ".").Path
$ps1  = Join-Path $repo "scripts\run_registration_daily.ps1"
$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$ps1`"" `
    -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -Daily -At 04:15
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30)

$principal = $null
foreach ($name in @("AI-OM-report-daily", "AI-OM-standard-daily", "AI-OM-basic-daily")) {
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
    -TaskName "AI-OM-registration-daily" `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Principal $principal `
    -Description "AI-OM-Platform daily registration.xlsx then rebuild cockpit index (after report 04:00)" `
    -Force
```

不要改 02:30 / 03:30 / 04:00 三个已有任务，也不要改 `AI-OM-cleanup-weekly`。

## 立即运行（验收）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_registration_daily.ps1
```

或：

```powershell
Start-ScheduledTask -TaskName "AI-OM-registration-daily"
Get-ScheduledTask -TaskName "AI-OM-registration-daily" | Select-Object TaskName, State
Get-ScheduledTaskInfo -TaskName "AI-OM-registration-daily"
```

任务结束后检查 `reports/YYYY-MM-DD/registration.xlsx`，以及 `data/cockpit.sqlite` 已按今天重建。  
运行日志：`logs/registration-YYYY-MM-DD.log`，应含 `start` 与 `exit`（同一文件记录登记与 rebuild，或 skip）。不入库。

## 查询 / 停用 / 删除

```powershell
Get-ScheduledTask -TaskName "AI-OM-registration-daily"
Disable-ScheduledTask -TaskName "AI-OM-registration-daily"
Enable-ScheduledTask -TaskName "AI-OM-registration-daily"
Unregister-ScheduledTask -TaskName "AI-OM-registration-daily" -Confirm:$false
```

不要对 `AI-OM-basic-daily` / `AI-OM-standard-daily` / `AI-OM-report-daily` 执行删除或改触发。

## 常见失败排查

| 现象 | 先查 | 处置 |
| --- | --- | --- |
| 找不到任务 | 名称是否为 `AI-OM-registration-daily` | 按上文注册；不要改三个日批 |
| `Register-ScheduledTask` 报账户无 SID | `USERDOMAIN\USERNAME` 在 WORKGROUP 下映射失败 | 复用已有日批 Principal（上面的脚本已这样做） |
| LastTaskResult ≠ 0，无 start/exit | 包装脚本是否把 Python stderr 当成终止错误 | 有 start 但没有正文和 `exit=` 时，先看是不是 Windows PowerShell 5.1 把 stderr 当成终止错误，不要先归因到 ExecutionPolicy、工作目录或脚本路径。动作仍须 Bypass，工作目录仍是仓库根，脚本仍是 `run_registration_daily.ps1` |
| 找不到 python | `.venv` 缺失 | 恢复 venv 并安装 `requirements.txt`（含 openpyxl） |
| 退出码 2 | 清单 JSON 非法或 `--config` 不存在 | 看日志 `[error]` |
| xlsx 风险列全是 — | 04:15 早于日报，或当日无 `analysis.json` 且 `data/` 也没有 | 确认 04:00 report 已成功；可手工补跑本脚本 |
| 三个日批时间被改 | 注册时复制错任务名 | 立刻停手；本任务只用 `run_registration_daily.ps1` |

登记退出码：`0` 已写出 / `2` 清单或配置错误 / `1` 其它失败。  
rebuild 退出码：`0` 已写出 / `2` 参数错误。  
包装脚本：登记表失败也要 rebuild；只有 exit 2 且还没跑生成才跳过 rebuild。最终 exit 取两者较重（2 > 1 > 0）。  
调度器 `LastTaskResult` 与包装脚本 exit 一致。包装脚本若拿不到 `$LASTEXITCODE` 则按 `1` 退出。

四个日批包装在写 `start` 之前共用程序根 `temp/recovery/pipeline.lock`。锁被占用则退出码 3，日志含
`skip=lock`，此时还不启动 Python。退出码 3 不是登记失败，也不是完成（0）。打不开锁是退出码 4。
漏窗协调器代码已合入 main，尚未注册。说明见 `docs/ops-windows-recovery.md`。
不改 04:15，也不另开第五个日批任务。本文件不是注册、改任务或回填的授权。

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

- 禁止改 basic / standard 命令表、parsers、`risk_engine`、报告模板、索引 schema
- 禁止改动 basic / standard / report / cleanup 的名称与触发时间
- 禁止新增第五个日批任务，禁止改 04:15
- 禁止在 `run_report_daily.ps1` 末尾再调登记（已有独立 04:15 任务）
- 禁止日批启动 `serve_cockpit_api.py` / 8766，禁止把 `run_cockpit_api.ps1` 登记为任务计划
- 禁止提交 `raw/`、`data/`、`logs/`、`reports/`、`backups/` 运行时数据
- 禁止把盘符或账户名写死进脚本；操作说明以仓库根为准
- 禁止用 `.bat` 替代本包装脚本
- 禁止引入 pandas 或调用模型
