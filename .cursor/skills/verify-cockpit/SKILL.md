---
name: verify-cockpit
description: >-
  本机只读校验 Phase 5 驾驶舱（127.0.0.1:8766）是否符合 LAN-67 六项验收口径
  用浏览器/CDP 与 HTTP，不用 Playwright。与真源冲突标 FAIL，勿把错误现状写成标准
---

# verify-cockpit

本机只读工作台的验收技能。写的是「应当如何」，不是「当前 DOM 碰巧怎样」。

只覆盖 Phase 5 / LAN-67 六项。不要扩 Phase 6/7。不要改
`src/`、`scripts/`、`frontend/`、`docs/`、`tests/`、日批、索引 schema、Linear、GitHub。不要
`git add` 本目录。

## Product truth

冲突时按此顺序，前者覆盖后者：

1. Linear LAN-67 验收口径（六项）
2. `docs/ops-windows-cockpit.md`
3. `docs/conventions.md` 驾驶舱条款
4. `tests/test_cockpit_behavior.py` 与 `tests/test_cockpit_quality.py` 已锁契约

LAN-67 标题里的「22 台」是当时清单快照，不是公式。清单台数 = `docs/device-inventory.json` 中 `enabled` 不为
`false` 的设备数，并与 `GET /api/overview` 的 `counts.inventory_total`、侧栏「清单 N 台」一致。禁止把
22 写进断言。

页面、API、sqlite 与真源冲突：该 feature 标 `FAIL`，Gotchas 写偏差。禁止把错误现状改成验收标准。只有启动步骤、选择器、API
路径写错时才改本技能文件。

## Hard limits

- 入口只认 `http://127.0.0.1:8766/`。不要绑 `0.0.0.0`、不要用 8765、不要跑 `run_cockpit.py`。
- 不要 Playwright / Cypress / Selenium / 为技能新增 npm 或测试框架。
- 不要运行时 Node / npm。没有 `frontend/dist` 时 API 仍要 Doctor，页面 Drive 标
  `BLOCKED`，不要在采集机跑 `npm`。
- 不要真机 `--all`、SSH 采集、改配置、调模型。
- 不要把 `raw/`、`backups/`、`config/settings.yaml` 写进证据。
- 不要登记第五个任务计划，不要改已有日批。
- 8766 非常驻：人走就停。本技能只停本次 Launch 记下的 PID。
- 证据目录：`temp/verify-cockpit/<run-id>/`（`temp/` 已 gitignore）。Cleanup 不删证据。

## Verdicts

每个 feature 只报一个：`PASS` / `FAIL` / `SKIP` / `BLOCKED`。

- `PASS`：用户路径走通，可见状态与真源一致。
- `FAIL`：走通了，但与真源不符。
- `SKIP`：前置缺失（例如该日没有 `reports/`），记原因。不要去 `raw/` 补。
- `BLOCKED`：实例不值得 Drive（Doctor 失败、无 dist、端口不是本机 8766）。

## Isolate

8766 是采集机单例。已在听则复用，不要再启一条。Refuse to double-drive。记下 `started_by_skill`。复用的实例
Cleanup 不准杀。

## Launch

工作目录：仓库根。

1. 记 `HEAD=$(git rev-parse HEAD)` 到证据目录的 `git-head.txt`。
2. 看 8766 是否已在听：

```powershell
Get-NetTCPConnection `
  -LocalAddress 127.0.0.1 `
  -LocalPort 8766 `
  -State Listen `
  -ErrorAction SilentlyContinue |
  Select-Object -ExpandProperty OwningProcess
```

已在听：写
`launch.json`：`started_by_skill=false`、`pid=<OwningProcess>`、`url=http://127.0.0.1:8766/`。不要再启
`run_cockpit_api.ps1`，也不要手启 `serve_cockpit_api.py`。Cleanup 不要杀该 PID。

未在听：只启动这一条路径（包装脚本自己优先 `.venv\Scripts\python.exe`）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_cockpit_api.ps1
```

不要同时再手启 `serve_cockpit_api.py`。窗口保持开。就绪标志是日志或 stdout 出现：

```text
[ok] cockpit http://127.0.0.1:8766
```

日志：`logs/cockpit-api-YYYY-MM-DD.log`。记下包装进程 PID，以及随后占用 `127.0.0.1:8766` 的监听
PID。两者都写入 `launch.json`，`started_by_skill=true`。Rebuild 由包装脚本先做；不要为凑数据跑 `--all`。

没有 `frontend/dist/index.html`：Launch 仍算完成，Doctor 必须做，所有页面 Drive 标 `BLOCKED`。

## Doctor

只读 HTTP。对 `http://127.0.0.1:8766` 发 GET。任意 5xx 或连不上 → 全表 `BLOCKED`。

从 `docs/device-inventory.json` 取一个 `enabled` 不为 `false` 的 `id`，记为 `$DEV`。不要猜
hostname。

必查：

- `GET /api/overview` → 200，JSON，含
`counts.inventory_total`、`counts.attempted`、`counts.inspected`、`counts.failed`、`counts.not_run`、`day
_status`。四个计数是独立字段。
- `GET /api/day` → 200。
- `GET /api/history` → 200，`days` 长度为 14（默认窗）。
- `GET /api/device/$DEV` → 200 或结构化 404（`unknown_device`），不得 500。
- 非法日期不得 500：`GET /api/overview?date=not-a-date`、`GET
  /api/day?date=2026/09/15`。期望 400 且 `error=invalid_date`。

缺日（选一个 sqlite 与 `data/` 都没有的 `YYYY-MM-DD`，例如远早于库存的日期）：`day_status` 必须是
`no_data`；`counts.attempted` / `inspected` / `failed` / `not_run` 必须是 JSON
`null`，禁止用 `0` 冒充健康。

保存响应体到证据目录（可截关键字段）。不要保存 `raw/` 内容。

## Drive

用 Cursor 本机浏览器 / CDP / 本技能列出的 HTTP。不要加测试框架。

稳定句柄（优先于坐标）：

| 用户可见 | 句柄 |
| --- | --- |
| 侧栏品牌 | 文本 `AI-OM` |
| 日期 | `aria-label="查看日期"` 的 `input type=date` |
| 态势 | 导航链接 `态势` → `/` |
| 当日巡检 | 导航链接 `当日巡检` → `/day` |
| 清单台数 | 侧栏 `清单 N 台` |
| 今日概览 | 标题 `今日概览`；行内 `已采` / `已巡检` / `失败` / `未跑` |
| 需关注 | 标题 `需关注` |
| 近 14 日矩阵 | 标题 `近 14 日`；格是 `a.matrix-cell`，`aria-label` 含日期与状态 |
| 站点 / 角色筛选 | 侧栏 `h3` `站点`、`角色` 下的 checkbox |
| 当日筛选 | 按钮 `全部` `P0` `P1` `P2` `P3` `采集失败` |
| 导出 | 链接 `日报 HTML`、`登记表 xlsx` |
| 详情趋势 | 标题 `近 14 日 CPU / 内存`；文案 `横轴为采集日`；`role=img` `aria-label="CPU 与内存趋势"` |
| 时钟不可信 | 文案 `时钟不可信` |
| 缺日 | 文案 `该日无巡检数据`；chip `无数据`；`code` 为 `no_data` |

从 `features/README.md` 选要跑的 feature。LAN-67 全表验收跑全部六个。生成后试跑至少跑 `home-overview`。

## Evidence

每个 run 写到 `temp/verify-cockpit/<run-id>/`：

- `git-head.txt`：`git rev-parse HEAD`
- `launch.json`：url、pids、`started_by_skill`
- Doctor 的 JSON 摘录（overview / day / history / device / invalid_date）
- 页面可见数字（清单、已采、已巡检、失败、未跑）与 API 对照
- sqlite 有哪几天：只读查询 `data/cockpit.sqlite` 的日期列（`SELECT DISTINCT date FROM
  day_summary ORDER BY date` 或当前 schema 等价表）。不要把整个 sqlite 拷进证据。
- `reports/` 是否存在该日 `daily_inspection.html` 与
  `registration.xlsx`（记路径存在与否，不要贴全文，不要碰 `raw/`）
- 浏览器 snapshot / screenshot（首页身份 `AI-OM`、入口 URL 可见）
- 每 feature 的 verdict 与一句原因

Proof 标准：走真实用户路径；记下动作和结果状态；副作用（sqlite 日期、reports 文件是否存在）与可见数字一起核。不要用测试专用
endpoint 代替页面。

## Cleanup

只停本次 Launch 写入 `launch.json` 且 `started_by_skill=true` 的 PID（包装进程 + 8766 监听进程）。用
PID。禁止 `taskkill` 按进程名清盘。禁止杀复用的实例。不要删证据目录。

```powershell
Stop-Process -Id <pid> -ErrorAction SilentlyContinue
```

停完再确认 `127.0.0.1:8766` 已无 Listen。若仍在听且 PID 不是本次记下的，停下报告，不要再杀。

## Helpers

无独立 helper 脚本。Python 优先仓库 `.venv\Scripts\python.exe`。openpyxl 已在
`requirements.txt`，比对登记表时可用；不要为此再装包。

查 sqlite 日期示例：

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -c @"
import sqlite3
c = sqlite3.connect('data/cockpit.sqlite')
q = \"SELECT name FROM sqlite_master WHERE type='table'\"
print([r[0] for r in c.execute(q).fetchall()])
"@
```

先列出表名，再对含日期的表做 `DISTINCT date`。不要假设未在契约里写死的表名。

## Feature map

见 `features/README.md`。六个文件，不增。
