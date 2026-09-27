# 调度边界

驾驶舱 HTTP 是人手启动的本机服务，不是第五个日批。任务计划只应有四条采集/报告日批。索引可以手动 rebuild，sqlite
应覆盖已经存在的日期。04:15 之后自动出现「今天」留给次日人工看，不是本次必过。

## Sub-features

- `sched-four-daily` `schtasks` 查询应有且仅有这四个 AI-OM
  日批名：`AI-OM-basic-daily`、`AI-OM-standard-daily`、`AI-OM-report-daily`、`AI-OM-registration-daily`。
- `sched-no-cockpit-task` 没有把 `run_cockpit_api.ps1` / `serve_cockpit_api.py` /
  8766 登记成任务。没有驾驶舱任务名。
- `sched-manual-listener` 本次 Launch 的 8766 不是任务计划拉起的（复用实例也要核 OwningProcess 命令行）。
- `sched-rebuild-dates` 手动 `python scripts/rebuild_cockpit_index.py`（或 Launch
  包装脚本已做过 rebuild）之后，`data/cockpit.sqlite` 含最近已有 `data/YYYY-MM-DD` 日期。
- `sched-0415-tomorrow` 「04:15 之后 sqlite 自动有今天」记 Gotchas，标次日人工观察，不作为本次必过。

## How to get to it (user POV)

- 本机任务计划程序里看 AI-OM 任务。
- 人在仓库根跑 `scripts/run_cockpit_api.ps1` 打开页面；人走关窗口，服务停。
- 需要刷新索引时再跑 rebuild 或再跑包装脚本。不要指望 8766 常驻。

## Driving it with 本机浏览器与 HTTP

Preconditions:

- 可执行 `schtasks`。不要改任务、不要启用/禁用、不要新建。
- Launch 已记录 `started_by_skill` 与 PID。
- 不要跑 `--all`。不要登记第五任务。

- **List tasks.**

```powershell
schtasks /Query /FO LIST /V | Select-String -Pattern "AI-OM-|8766|cockpit|run_cockpit"
```

四个日批名应存在。出现驾驶舱/8766/`run_cockpit_api` 任务 → `FAIL`。不要为「干净」去删除用户任务；只记录。

- **Optional weekly.** `AI-OM-cleanup-weekly` 若存在：记在证据。它是 conventions
  里的可选周清理，不是驾驶舱任务，也不是第五个日批。不要因此 `FAIL`。不要把它改掉。
- **Listener origin.** 对 8766 OwningProcess 取命令行（`Get-CimInstance Win32_Process`
  的 `CommandLine`）。应是 `serve_cockpit_api.py` 或包装脚本拉起的 python，且
  `started_by_skill` 为 true 时 PID 对得上 Launch 记录。命令行若来自 `schtasks` / `taskeng` 拉起
  → `FAIL`。复用实例（`started_by_skill=false`）仍检查命令行不是任务计划；Cleanup 仍不准杀。
- **Rebuild coverage.** 若本次 Launch 走了 `run_cockpit_api.ps1`，rebuild 已发生。若复用实例且
  sqlite 日期明显旧：只读再跑一次 `.\.venv\Scripts\python.exe
  scripts\rebuild_cockpit_index.py`（无 `--all` 以外的采集；rebuild 只读已有 `data/`
  `reports/`）。然后列出 sqlite 日期，应包含 `data/` 下最近那个 `YYYY-MM-DD` 目录。不要为缺今天去采集。
- **Not always-on.** 本项不要求现在把服务停掉来证明「人走就停」。记录：产品要求 8766 非常驻；本次若
  `started_by_skill=true`，Cleanup 会停 PID。不要把服务登记成开机启动。
- **Proof.** schtasks 命中行、8766 命令行、sqlite 日期列表、data 目录最近日期、Launch PID。

## Gotchas

- 「04:15 之后 sqlite 自动有今天」：LAN-70 把 rebuild 挂在 `AI-OM-registration-daily` 末尾，不启
  8766。本次验收时间若还没到下一次 04:15，**不要 FAIL**。标为次日人工观察。
- 禁止为了本 feature 去改任务计划或补第五个任务。
- 禁止 `taskkill python` / 按进程名清盘。
- `run_cockpit.py` / 8765 已撤回。任务或监听里若还出现它们 → `FAIL`。
- 可选周清理任务不是驾驶舱常驻，不要写成「必须没有除四个日批以外的任何 AI-OM 任务」；日批四个、驾驶舱零任务，才是本项口径。
