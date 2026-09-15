# Windows 每日设备登记表任务计划

采集机在日报 04:00 之后生成当日 `registration.xlsx`。  
**只调度登记表**，不采集、不改日报。不改动 `AI-OM-basic-daily` / `AI-OM-standard-daily` / `AI-OM-report-daily` 的名称与触发时间。

等价命令：

```text
python scripts/generate_registration.py
```

默认写今天的 `reports/YYYY-MM-DD/registration.xlsx`。04:15 排在 04:00 日报之后，通常已有 `analysis.json`，风险列、「解析提示」与「配置备份」四态优先读该文件。  
包装脚本优先用仓库 `.venv\Scripts\python.exe`。  
**不要**再在 `run_report_daily.ps1` 里调用登记生成（避免与 04:15 双写）。

## 文件

| 路径 | 作用 |
| --- | --- |
| `scripts/generate_registration.py` | 登记表入口（纯 Python，openpyxl） |
| `scripts/run_registration_daily.ps1` | 包装脚本（禁止 bat）。按脚本位置切到仓库根，写日志，回传退出码 |
| 本文件 | 注册 / 立即跑 / 核验 / 卸载 / 排查 |

产物见 `docs/conventions.md`：`reports/YYYY-MM-DD/registration.xlsx`。

## 与其它任务的差异

| 项 | basic | standard | report | registration |
| --- | --- | --- | --- | --- |
| 任务名 | `AI-OM-basic-daily` | `AI-OM-standard-daily` | `AI-OM-report-daily` | `AI-OM-registration-daily` |
| 触发 | 每天 02:30 | 每天 03:30 | 每天 04:00 | 每天 **04:15**（日报之后） |
| 脚本 | `scripts/run_basic_all.ps1` | `scripts/run_standard_all.ps1` | `scripts/run_report_daily.ps1` | `scripts/run_registration_daily.ps1` |
| 日志 | `logs/basic-all-YYYY-MM-DD.log` | `logs/standard-all-YYYY-MM-DD.log` | `logs/report-daily-YYYY-MM-DD.log` | `logs/registration-YYYY-MM-DD.log` |
| 超时 | 3 小时 | 4 小时 | 30 分钟 | 30 分钟 |

登记表只读清单、当日 `data/`、`backups/` 与可选 `analysis.json`，不登录设备、不调用模型。无当日 data 仍写出全量清单行。

## 前提

- 工作目录：仓库根
- Python 3.11+，依赖已装在仓库 `.venv`（含 openpyxl）
- **不需要** SSH 私钥；本任务不采集
- 运行账户与三份日批相同。注册时**优先复用已有任务的 Principal**，避免 WORKGROUP 下 `USERDOMAIN\USERNAME` 映射失败

## 任务参数

| 项 | 值 |
| --- | --- |
| 名称 | `AI-OM-registration-daily` |
| 触发 | 每天 04:15；错过则开机后补跑（StartWhenAvailable） |
| 完整命令行 | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File <仓库根>\scripts\run_registration_daily.ps1` |
| 起始于 | 仓库根 |
| 运行账户 | 与现有日批同一账户（Interactive / Limited） |
| 超时 | 30 分钟 |
| 日志 | `logs/registration-YYYY-MM-DD.log`（按日 append；`logs/` 已 gitignore） |
| 正式产物 | `reports/YYYY-MM-DD/registration.xlsx` |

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
    -Description "AI-OM-Platform daily device registration.xlsx (after report 04:00)" `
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

任务结束后检查 `reports/YYYY-MM-DD/registration.xlsx`。  
运行日志：`logs/registration-YYYY-MM-DD.log`，应含 `start` 与 `exit`。不入库。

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
| LastTaskResult ≠ 0，无 start/exit | ExecutionPolicy、工作目录、脚本路径 | 必须 Bypass；工作目录仓库根；确认指向 `run_registration_daily.ps1` |
| 找不到 python | `.venv` 缺失 | 恢复 venv 并安装 `requirements.txt`（含 openpyxl） |
| 退出码 2 | 清单 JSON 非法或 `--config` 不存在 | 看日志 `[error]` |
| xlsx 风险列全是 — | 04:15 早于日报，或当日无 `analysis.json` 且 `data/` 也没有 | 确认 04:00 report 已成功；可手工补跑本脚本 |
| 三个日批时间被改 | 注册时复制错任务名 | 立刻停手；本任务只用 `run_registration_daily.ps1` |

登记退出码：`0` 已写出 / `2` 清单或配置错误 / `1` 其它失败。  
调度器 `LastTaskResult` 与包装脚本 exit 一致。包装脚本若拿不到 `$LASTEXITCODE` 则按 `1` 退出。

## 禁止

- 禁止改 basic / standard 命令表、parsers、`risk_engine`、报告模板
- 禁止改动 basic / standard / report / cleanup 的名称与触发时间
- 禁止在 `run_report_daily.ps1` 末尾再调登记（已有独立 04:15 任务）
- 禁止提交 `raw/`、`data/`、`logs/`、`reports/`、`backups/` 运行时数据
- 禁止把盘符或账户名写死进脚本
- 禁止用 `.bat` 替代本包装脚本
- 禁止引入 pandas 或调用模型
