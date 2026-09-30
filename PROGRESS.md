# Progress — AI-OM-Platform

**Last Updated**: 2026-09-28

## Current Phase

Phase 6 — **硬化与授权**（LAN-74 离线许可校验钩子已落地。LAN-112 日批包装已落地（PR #37）。
LAN-107 SSH 读循环已落地（#38）。LAN-108 日报缺 summary 已落地（#39）。
LAN-109 空闲超时缓冲落盘已落地（main `81baa58`）。
当前记录票是 **LAN-121**（解析字段与文档口径；办公网补采仍未做），不是 LAN-75，也不是 LAN-110 / LAN-111。
Phase 5 本机驾驶舱本轮已收口（P5T0 架构已锁定为单台 Windows
一体；**P5T1 / LAN-44 只读 SQLite 索引已落地；LAN-45/46 本机 Web 已按 LAN-47 撤回。V2 规划已锁定于 Linear 文档《Phase 5
规划（工作台 V2，2026-09-17）》；P5T4 / LAN-48 Read Model / API 已落地；P5T5 / LAN-49 前端壳已落地；P5T6 / LAN-50
态势首页已落地；P5T7 / LAN-51 设备详情已落地；P5T8 / LAN-52 当日巡检已落地；P5T9 / LAN-53 前端修正已落地；P5T10 / LAN-54
态势密度已落地；LAN-55 `d460eaa` `_device_ids` 已落地；LAN-68 离线运行时交付已落地；LAN-70 索引进日批已落地；LAN-71
数据质量字段进契约已落地；LAN-69 工作台行为与契约测试已落地；LAN-79 工作台页面打进交付物已落地；LAN-67 采集机验收六项 PASS，Phase 5
本轮收口（已落地）**；LAN-73 换机迁移说明已落地；LAN-72 程序与数据目录分离已落地）。
阶段 3 报告与登记日批已收口。工作约定在 `AGENTS.md`，事实源仍在 `docs/`。
P2T5 历史未恢复告警可见已落地；**LAN-14
/ Phase 2 故障检测本轮收口**。无人值守：02:30 basic → 03:30 standard → 04:00 report → 04:15 registration（末尾
rebuild 索引）。

## Decisions（2026-09-28，LAN-121）

- 华为活跃告警 `max_severity` 取结构化行里的级别。DPtech 没有独立告警命令，该字段保持 null。计分仍看告警原文，不改 P0–P3。
- 华为 interface brief 只在表头有 `inErrors` / `outErrors` 时求和；没有这两列则为 null。up/down 计数不变。下游日报仍不读这个字段。
- DPtech 电源 `Abnormal` 保持原状态，登记表电源列记故障，不再当成空槽。
- 风险引擎只减每行 `deduction`。未使用的 CPU/内存百分比别名已删除。
- DPtech 温度异常默认与 `thresholds.temp_abnormal_c` 共用 70。解析不读 `settings.yaml`。把 settings 改成别的数，不会重算已经落盘的 JSON，也不会改历史 P2。
- 采集机不在办公网时不要采集。2026-09-25 至 09-28 的空窗是人把采集机带出办公点，加上四个日批 `StartWhenAvailable` 在同一秒补跑：日报在 `data/` 出现前退出码 2，索引当时没有设备行。
- 回到办公网再补，不要四件套同一秒启动。2026-09-25 只补日报，再跑登记（重建索引），不要为这一天再登设备。
  2026-09-26 至 2026-09-28 按 basic、standard、日报、登记的顺序各跑完一轮。步骤写在四份日程说明里。
- `.cursorignore` 增加 `config/license.json`，与 `settings.yaml` 一样留在本机。
  `.gitignore` 已忽略运行时目录、`settings.yaml`、`license.json`、`data/cockpit.sqlite`。
  两个索引用 ignore 文件名保留，不隐藏 `资料库/**/*.md` 和报告模板。
- 规划票 LAN-75、LAN-76、LAN-77、LAN-78、LAN-110、LAN-111 在 2026-09-28 改了说明，本轮不实现。

## Decisions（2026-09-22，LAN-107）

- `_read_until_prompt` 仍是空闲超时，没有墙钟上限。这一块收包里留下正文（不是分页回显）就刷新 `config_command_timeout`（默认 300 秒）。慢速但持续流出的大配置仍能收完。
- 分页回显不刷新空闲计时：CSI / ESC、C0 控制字节（含回车、退格）、补页空格。同一块里被退格抹掉的字节不算正文增长。不设字节数阈值。不改 `max_more_pages`。
- 不按 hostname 或管理 IP 写特例。不改 basic / standard 命令表，不改六个 `run_*.ps1`。
- LAN-107 本身不改原始文件。缓冲落盘随后由 LAN-109 落地（main `81baa58`）。
- 不登设备。已落地（#38）。

## Decisions（2026-09-22，LAN-108）

- `summary_<profile>.json` 缺失、当日已有 `meta_<profile>.json`：日报该剖面为「批次未完成」。应采 / 成功 / 失败只来自这些 meta。没有 meta 的设备不算成功。
- summary 与该剖面 meta 都没有：仍是「未采集」。设备一览该列仍是 `data`（有目录、summary 无状态），不改成 ok/fail，也不改成「未采集」。
- 不补写 summary。不改六个包装脚本、SSH、登记表 meta 回退、索引 null。不登设备。已落地（#39）。

## Decisions（2026-09-22，LAN-109）

- 命令空闲超时时，`SSHError.partial` 带上 `_read_until_prompt` 已经收到的缓冲。什么时候刷新空闲计时不改（LAN-107，#38）。
- `_run_one_command` 把该缓冲写入这条命令的原始文件，前面可以截断，错误行保留。截断上限写死为 65536 UTF-8 字节。`bytes` 记截断后的片段长度；没有片段时仍是 0。
- 失败输出不写 `backups/`。成功路径仍只在命令成功且 `is_config` 时写备份。
  不改 `max_more_pages`、命令表、六个包装脚本、日报文案。不按 hostname 或管理 IP 写特例。
  不登设备。已落地（main `81baa58`，PR #43）。

## Decisions（2026-09-22，LAN-112）

- 六个 `scripts/run_*.ps1`：调用 Python 时拆掉 Windows PowerShell 5.1 的 `$ErrorActionPreference = Stop` 与原生 stderr
  `2>&1` 管道。该次调用用 Continue，并加 `python -u`。日志头、正文、`exit=` 都用 `Add-Content -Encoding utf8`。不回写历史日志。
- 包装脚本退出码仍是 Python 退出码。退出码 1 仍表示至少一台失败，不改成 0。
- `run_registration_daily.ps1`：生成步骤写了 stderr 且退出码为 1 时仍重建索引。exit 2 仍跳过重建。
- 日志已打开之后，找不到 python 或脚本路径不存在：非 0 退出并写入该日志。解析数据根时找不到 python 仍非 0 退出（与改前一样，停在写日志之前）。
- 运维排查：basic / standard 的「日志无 SUMMARY」，以及 report / registration 里同一类误导句，先看是不是包装脚本把 stderr
  当成终止错误。不改任务时间、任务名、动作路径。
- 不改 `src/aion/ssh/`、空闲计时、命令表、parser、日报「未采集」文案。LAN-112 范围不含 LAN-107 至 LAN-111。LAN-112 已落地（PR #37）。

## Decisions（2026-09-22，文档口径）

- LAN-74 在 Linear 为 Done。GitHub PR #33 于 2026-09-18 合入 main `427877f`。仓库里的进行中标记改为已落地。
- 当时当前实现票改为 **LAN-112**（日批包装：stderr 不再把整批杀掉）。不是 LAN-75。LAN-112 已落地（PR #37）。
- LAN-75 在 Linear 改回 Backlog，标题和范围不变。

## Decisions（2026-09-18，LAN-74）

- 离线许可钩子：程序根 `config/license.json`（gitignore）+ `config/license.example.json`。不放数据根。不上网、不绑硬件、不验签、不做
  MSI。
- `license.required` 缺省 `false`。现网不放文件、不改 settings，行为与 `dc33bd6` 相同。非 bool → `ConfigError` / CLI exit 2。
- 判定：`required=false` 且无文件 → 放行；文件存在则仍校验结构与截止日。`required=true` 且无文件 / 非法 / 过期 → exit 2。`expires >=`
  本机今天（与日检同一套）有效。
- 插入点：collect / 日报 / 登记 / `serve_cockpit_api.py`。cleanup **不**插。包装脚本不解析许可文件。不改四个日批，不注册驾驶舱。
- 不改 collect 命令表 / parser / 扣分 / 索引 schema / LAN-48 HTTP 路径 / LAN-72 数据根解析。无 `run_cockpit.py` / 无 8765。不开
  Phase 7。已落地（PR #33）。

## Decisions（2026-09-18，LAN-72）

- 程序根 = 仓库根；数据根 = `raw/` `data/` `reports/` `backups/` `logs/` 与 `data/cockpit.sqlite` 的父级。日期优先 +
  设备 id 不变。
- 默认不配 `AION_DATA_ROOT`、不配 `paths.data_root` → 数据根 = 程序根（与 LAN-73 合入时相同）。现网零配置路径不变。
- 单一解析：`aion.config.resolve_data_root()`。顺序：非空 env → 非空 settings `paths.data_root` → 程序根。相对路径相对程序根。
  空 / 缺键 = 未配置。类型非法 → `ConfigError` / CLI exit 2。不写死盘符。
- 不搬现网数据、不写自动迁移、不用符号链接当主路径。要拆时人拷、再改 settings 或任务环境。
- 包装脚本工作目录仍是程序根；日志跟数据根 `logs/`。六个 `run_*.ps1` 共用 `scripts/_data_root.ps1` →
  `_print_data_root.py`，不在 PowerShell 里解析 YAML。
- `docs/ops-windows-migrate.md` 分「未拆（默认）」和「已拆」。已拆必移数据根整棵（仍不拷 `cockpit.sqlite`）。
- 不改 collect 命令表 / parser / 扣分 / 索引 schema / LAN-48 HTTP 路径。无 `run_cockpit.py` / 无 8765。不做 LAN-74。已落地。

## Decisions（2026-09-18，LAN-73）

- 换机说明：新文档 `docs/ops-windows-migrate.md`。只拉仓库 + 拷运行时数据 + Python，能继续日检和打开工作台。不装 Node，不手改代码。
- 现行布局仍是仓库根 = 程序 + 数据。**本票不做目录分离**（LAN-72）。不写死盘符。
- 必移：Git 仓库（含已提交的 `frontend/dist`）、`.venv` 或按 `requirements.txt` 重装、`docs/device-inventory.json`，以及
  `data/` `reports/` `raw/` `backups/` `logs/`（若要历史）。不移 / 不交付：`config/settings.yaml`、`~/.ssh` 私钥、
  `node_modules`、资料库 PDF、`data/cockpit.sqlite`（新机 `--all-days` 重建）。
- 新机四个日批仍按已有 `docs/ops-windows-*-schedule.md` 注册；**不**注册驾驶舱。先 `rebuild_cockpit_index.py --all-days`
  再 `run_cockpit_api.ps1`。入口仍是 `http://127.0.0.1:8766/`。无参 rebuild 只写今天，多日须先 `--all-days`。
- 不改 collect / parser / 扣分 / 索引 schema / API 路径。无 `run_cockpit.py` / 无 8765。不做 LAN-72 / LAN-74。已落地。

## Decisions（2026-09-18，LAN-67）

- 采集机按 `docs/ops-windows-cockpit.md` 打开 `http://127.0.0.1:8766/`，用 verify-cockpit 对 LAN-67 六项跑全表：首页四计数、14
  日矩阵缺日色与点格日期、需关注对日报/登记表、详情时钟不可信与采集日横轴、当日六档筛选与仅 html/xlsx 导出、四个日批且 8766 非常驻。六项
  `PASS`。
- 清单台数以启用 inventory 与 `counts.inventory_total` 为准（本次 22），不把「22」写进断言。`parse_warning` 抽查无命中、04:15
  自动写入「今天」按技能标次日观察，不拉低验收。
- 不改 collect / parser / 扣分 / 索引 schema / LAN-48 路径。无 `run_cockpit.py` / 无 8765。不开 Phase 6/7。证据在
  `temp/verify-cockpit/`（gitignore）。已落地。

## Decisions（2026-09-18，LAN-79）

- 工作台页面随仓库走：提交 `frontend/dist/`（含 `index.html`）。采集机只拉代码 + `.venv` + `run_cockpit_api.ps1`，不装
  Node、不跑 npm、不从开发机拷 dist。
- `.gitignore` 用 `/dist/` 只忽略仓库根 Python 打包产物，不误伤 `frontend/dist`。`node_modules/` 仍不入库。
- 缺 dist 时 API 仍 200；提示 `git pull`，不写采集机 `npm install`。开发机改源码后 `npm ci` + `npm run build` 并把新 dist
  一并提交。
- 不改 collect / parser / 扣分 / 索引 schema / LAN-48 路径。无 `run_cockpit.py` / 无 8765。不开 LAN-67 / Phase 6/7。已落地。

## Decisions（2026-09-18，LAN-69）

- 工作台已锁定行为用单测固住：日期缺省=今天；非法日期结构化错误（现行 400 `invalid_date`）不 500；缺日 `day_status=no_data`、counts 为 null
  不填 0；未知设备 404 `unknown_device`；导出仅已有 html/xlsx，缺档不撒 raw/backups。
- 前端不跑浏览器：三页读同一 `?date=`；矩阵格 → `/device/:id?date=`；当日筛选与现行 UI 一致（全部 / P0–P3 / 采集失败；`parse_warning` 是
  8 态之一，不是第七档筛选）；站点·角色只滤首页矩阵；`clock_unreliable=true` 不把 `device_recorded_time` 当趋势横轴。
- 不改 collect / parser / 扣分 / 索引 schema / LAN-48 路径。无 Playwright / 无 `run_cockpit.py` / 无 8765。不开
  LAN-67 / Phase 6/7。已落地。

## Decisions（2026-09-18，LAN-71）

- 工作台数据质量进契约：`DeviceDay` 设备级 `clock_unreliable` / `device_recorded_time`，只读转义当日 `analysis.json` 的
  `inspected[]` / 风险行；已有 NTP 键名原样透出，不新造采集侧字段、不改扣分。
- `parse_warning` / `parse_warnings` 保持现有语义；缺失 = 空数组 / false，不当 0 风险。`counts.attempted` ≠
  `inspected` ≠ `failed` ≠ `not_run`；缺日 counts 仍为 null。
- `/device/:id` 显示时钟/时钟不可信、parse 提示条数与摘要、当日 basic/standard；`clock_unreliable=true` 时横轴只用采集日。
- 不改 collect / parser / 扣分 / 索引 schema / LAN-48 路径。无 `run_cockpit.py` / 无 8765。不开 LAN-67 / LAN-69 /
  Phase 6/7。已落地。

## Decisions（2026-09-18，LAN-70）

- 索引进日批：`scripts/run_registration_daily.ps1` 在写出登记表后调用 `rebuild_cockpit_index.py`（无参数=今天）。SQLite
  仍是派生层。
- 登记失败仍 rebuild；只有参数错误（exit 2 且还没跑生成）才跳过。退出码取较重，写进同一 `logs/registration-YYYY-MM-DD.log`。
- 不新增第五个日批任务，不改 04:15，包装脚本不 `Register-ScheduledTask`。手动 `run_cockpit_api.ps1` 仍不注册任务计划、不启日批 8766。
- 操作说明以仓库根为准，不把盘符当规范；脚本用 `$PSScriptRoot` 定位。
- 不改 collect / parser / 扣分 / 索引 schema / LAN-48 路径。无 `run_cockpit.py` / 无 8765。不开 LAN-67 / LAN-69 /
  LAN-71 / Phase 6/7。已落地。

## Decisions（2026-09-17，LAN-68）

- 离线运行时交付：新文档 `docs/ops-windows-cockpit.md` + 可选包装 `scripts/run_cockpit_api.ps1`（rebuild 后启动）。
- Node 只在开发机构建 `frontend/dist`（`npm ci` + `npm run build`）。当时约定 dist 不入库；**LAN-79 已改：`frontend/dist`
  随仓库提交**。采集机只跑 Python；只绑 `127.0.0.1:8766`。无 dist 时 API 仍 200。
- **不注册**任务计划（索引进日批已由 LAN-70 挂在登记表 04:15）。不改 collect / parser / 扣分 / 索引 schema / LAN-48 路径。无
  `run_cockpit.py` / 无 8765。不开 LAN-67 / LAN-69 / Phase 6/7。已落地。

## Decisions（2026-09-17，LAN-54）

- 态势密度：矩阵列头日号 + 换月列；侧栏当日状态 / 清单 / 站点·角色过滤（只滤首页矩阵）/ 最近有数据日；首页固定 6 个小模块。
- 只消费 LAN-48 已有字段。缺日 / null 画「—」。CPU≥80 / 内存≥90 只用于展示计数，不改 `risk_engine`。
- 不改索引 schema、不改采集 / parser / 扣分 / 日批 / LAN-48 路径语义。无 `run_cockpit.py` / 无 8765。不开 Phase 6/7。已落地。

## Decisions（2026-09-17，LAN-53）

- 工作台前端修正：日期贯穿三页、首屏矩阵占主体、当日/详情比例。日期框只改 URL `?date=`。
- 侧栏「设备详情」无 id 时不再当一级入口。矩阵 8 态图例用已有 tokens。不做巨型 KPI / 发光 / 玻璃 / 健康环 / NOC。
- 不改索引 schema、不改采集 / parser / 扣分 / 日批 / LAN-48 路径语义。无 `run_cockpit.py` / 无 8765。已落地。

## Decisions（2026-09-17，LAN-52）

`/day?date=` 当日明细落地：筛选（全部 / P0 / P1 / P2 / P3 / 采集失败）+ 设备列表 + 钻取已有 `/device/:id` + 导出已落盘 html/xlsx。

- 只消费 LAN-48 `GET /api/day`、`GET /api/overview`、`GET /export/daily_inspection.html`、`GET
  /export/registration.xlsx`。缺日写「该日无巡检数据」；缺档 404 `export_missing` 写「该日无此归档」。CPU/内存 `null`
  画「—」。采集失败单独分栏，不塞进 P0。
- 不改索引 schema、不改采集 / parser / 扣分 / 日批 / LAN-48 路径语义。无 `run_cockpit.py` / 无 8765。本波 T4–T8 实现票至此。

## Decisions（2026-09-17，LAN-51）

- `/device/:id` 单设备钻取落地：身份、当日状态、资源、14 日 CPU/内存趋势、风险要点、NTP/备份/未恢复。
- 只消费 LAN-48 `GET /api/device/{id}` 与 `GET /api/device/{id}/history?days=14`。404 `unknown_device`
  写「清单或索引中无此设备」。`cpu_percent` / `memory_percent` 为 `null` 画「—」，不画成 0。缺日写清；时钟不可信时横轴只用采集日。
- 不改索引 schema、不改采集 / parser / 扣分 / 日批 / LAN-48 路径语义。DayInspection 业务页已由 LAN-52 填。无 `run_cockpit.py`
  / 无 8765。

## Decisions（2026-09-17，LAN-50）

- `/` 态势首页落地：今日概览 + `status_counts` 堆叠 + `attention[]` + 14 日矩阵 + 备份摘要计数。
- 只消费 LAN-48 `GET /api/overview|history|day`。缺日写「该日无巡检数据」；`counts.*` 为 `null` 画「—」，不画成 0。矩阵 8 态走 CSS
  tokens，不自造扣分。
- 不改索引 schema、不改采集 / parser / 扣分 / 日批。Device 详情已由 LAN-51 填；DayInspection 业务页已由 LAN-52 填。无
  `run_cockpit.py` / 无 8765。

## Decisions（2026-09-17，LAN-49）

- 驾驶舱前端工程落地：`frontend/`（React + TypeScript + Vite + ECharts），运行时只托管已构建的 `frontend/dist`。
- 与 LAN-48 同进程、只绑 `127.0.0.1:8766`。无 dist 时 API 仍可用。当时范围不做 Dashboard 业务页；态势已由 LAN-50 落地。Device /
  DayInspection 当时不做；已分别由 LAN-51 / LAN-52 填。
- 不改索引 schema、不改采集 / parser / 扣分 / 日批。无 `run_cockpit.py` / 无 8765。

## Decisions（2026-09-17，LAN-48）

- 驾驶舱消费侧 Read Model / API 落地：`DaySummary` / `DeviceDay` / `RiskEvent`；stdlib HTTP 只绑 `127.0.0.1`。
- 不改索引 schema、不改采集 / parser / 扣分 / 日批。页面由 LAN-49 起。无 `run_cockpit.py` / 无 8765。
- 状态枚举：`healthy | info | warning | critical | collect_failed | not_run | no_data |
  parse_warning`。采集失败 ≠ 设备风险；缺数据 ≠ 健康；missing ≠ 0。

## Decisions（2026-09-17，进度对齐）

- V2 第一张实现票是 Linear **LAN-48**（P5T4 Data Contract / API），已落地。LAN-49 为 P5T5 Frontend
  Foundation，已落地。LAN-50 为 P5T6 Dashboard，已落地。LAN-51 为 P5T7 Device Detail，已落地。LAN-52 为 P5T8 Daily
  Inspection，已落地。LAN-53 为 P5T9 前端修正，已落地。LAN-54 为 P5T10 态势密度，已落地。LAN-55 为 read_model
  `_device_ids`（`d460eaa`），已落地。LAN-68 为离线运行时交付，已落地。LAN-70 为索引进日批，已落地。LAN-71 为数据质量字段进契约，已落地。LAN-69
  为工作台行为与契约测试，已落地。LAN-79 为工作台页面打进交付物，已落地。LAN-67 为采集机真机验收，已落地。LAN-73 为 P6 换机迁移说明，已落地。LAN-72
  为 P6 程序与数据目录分离，已落地。LAN-74 为 P6 离线许可校验钩子，已落地。
- T4–T10 功能页与壳修正已合入。LAN-68 / LAN-70 / LAN-71 / LAN-69 / LAN-79 / LAN-67 / LAN-73 / LAN-72 已落地。LAN-74 已落地。本票不做
  Phase 7 / MSI / 在线激活。
- V2 页面波 LAN-48–54 已结。P5 收口顺序 LAN-68→70→71→69→79→67 已合入。一张 Linear 票 = 一个 PR。不要一票新开 Project，不要把票正文抄进
  Project 说明。
- 任务源 = Linear；代码源 = GitHub `Lan-io/ai-om-platform`。Notion 只是旧文档备份。
- LAN-45/46 的 Done 是历史合入，不是现行 Web。

## Decisions（2026-09-17，LAN-47）

- **撤回 LAN-45 / LAN-46 已合并的本机驾驶舱 Web**（含四块页、NOC 一屏、`run_cockpit.py` / `127.0.0.1:8765`）。代码回到 LAN-44
  索引层之后、Web 之前。
- **保留**：`index.py` / 索引查询 / `cli.py` / `rebuild_cockpit_index.py` / `tests/test_cockpit_index.py` /
  `data/cockpit.sqlite` 路径与 gitignore；LAN-40 单机 Windows 一体定位不回退。
- 不推倒采集 / 分析 / 日报 / 登记表 / SSH / 日批。
- 此后不以「本机 Web 已上线」为现行能力。
- **V2 规划已锁定**：离线只读工作台；开发可用 React+TS+Vite+ECharts；生产仅 Python stdlib HTTP + `frontend/dist`；运行时无 Node
  / 无外网 / 无采集 / 无模型。顺序 P5T4 Data Contract → T5 Foundation → T6 Dashboard → T7 Device → T8
  DayInspection。

## Decisions（2026-09-15，P5T0 架构锁定）

- **默认部署 = 单台 Windows 一体**：采集 + 文件真源 + 本地驾驶舱。不再以「必须再有一台平台服务器 / 麒麟 VM」为现行方案。
- **驾驶舱范围**：系统运行状态、当日巡检、巡检视角的网络概况、历史查询与导出。不做设备实时监控（Zabbix）。不含拓扑（已移出 Phase 5）。
- **阶段表**：5 本机驾驶舱 → 6 硬化与授权 → 7 手册库与模型适配。
- **运行时零模型**：日检 / 日报 / 登记表不调模型。MSI 推迟。授权钩子属 Phase 6。（SQLite 索引已由 LAN-44 落地；本机 Web 已由 LAN-47 撤回。）
- 历史「本机与平台解耦（API）/ 后期虚拟机」表述已被本决策取代，见 `PROJECT.md` / `AGENTS.md`。

## Decisions（2026-09-16，P5T3 / LAN-46，已由 LAN-47 撤回）

- 曾在 LAN-45 同一进程上重构首屏为暗色 NOC 一屏。已撤回，不再作为现行能力。

## Decisions（2026-09-16，P5T2 / LAN-45，已由 LAN-47 撤回）

- 曾落地 `scripts/run_cockpit.py`、`127.0.0.1:8765`、stdlib `http.server` 四块页。已撤回，不再作为现行能力。

## Decisions（2026-09-15，P5T1 / LAN-44）

- 驾驶舱索引是派生层：真源仍是 `data/` `reports/` `backups/` `logs/` 按日目录。
- 库路径 `data/cockpit.sqlite`，gitignored，不提交。只用 stdlib `sqlite3`。
- 本票不做 HTTP / HTML 看板 / FastAPI / Flask。不改命令表、parser、扣分、日批。

## Decisions（2026-09-02，规范分层；2026-09-28 迁到 Antigravity）

- **工作约定 vs 事实源**：AI 怎么工作以仓库根 `AGENTS.md` 为准。命令表、目录、日报规则仍以
  `docs/profiles.md`、`docs/conventions.md`、`docs/reporting.md` 为准。不要把 docs 全文搬进 `AGENTS.md`，也不要把
  `PROGRESS.md` 写进 `AGENTS.md`。
- 规则目录已从仓库删除，不要重建。`.cursorignore` 与 `.cursorindexingignore` 这两个文件名保留，仍是 AI 可见性与索引边界。
- Session Start 按需读文档。

## Decisions（2026-08-14 — 2026-08-19）

- **basic 冻结**；Profile 单一事实源 `docs/profiles.md`。
- **ntc-templates 不引入**；paramiko 钉 `>=3.5,<4`。
- 日报正式交付：`analysis.json` + `daily_inspection.html`。运行时零模型。
- 主机密钥：TOFU / 不匹配拒绝；legacy 按连接。

## Done（摘要；细节见 CHANGELOG）

- [x] 阶段 0–4：采集/解析/日报/登记表/日批/厂商注册表/规范分层/解析可见性/备份连续与跨日趋势（LAN-14 本轮收口）
- [x] **P5T0 / LAN-40** 单机 Windows 一体文档
- [x] **P5T1 / LAN-44** 只读 SQLite 索引 `data/cockpit.sqlite`；无 Web
- [x] **P5T2 / LAN-45** 本机 Web → **已由 LAN-47 撤回**
- [x] **P5T3 / LAN-46** NOC 一屏 → **已由 LAN-47 撤回**
- [x] **LAN-47** 回退驾驶舱 Web、保留 LAN-44 索引（2026-09-17）
- [x] **P5T4 / LAN-48** Cockpit Data Contract / API（只读；已落地）
- [x] **P5T5 / LAN-49** Frontend Foundation（Vite dist + 静态托管，不做首页；已落地）
- [x] **P5T6 / LAN-50** Dashboard V2（今日态势 + 14 日矩阵；已落地）
- [x] **P5T7 / LAN-51** Device Detail（单设备钻取 + 登记补齐；已落地）
- [x] **P5T8 / LAN-52** Daily Inspection（当日筛选 + 已有归档导出；已落地）
- [x] **P5T9 / LAN-53** 工作台前端修正（日期贯穿 + 首屏比例 + 导航；已落地）
- [x] **P5T10 / LAN-54** 态势密度（小模块 + 矩阵日号 + 侧栏过滤；已落地）
- [x] **LAN-55** read_model `_device_ids`（`d460eaa`；已落地）
- [x] **LAN-68** P5 离线运行时交付（`docs/ops-windows-cockpit.md` + `run_cockpit_api.ps1`；已落地）
- [x] **LAN-70** P5 索引进日批（登记表 04:15 之后 `rebuild_cockpit_index.py`；已落地）
- [x] **LAN-71** P5 数据质量字段进契约（NTP / parse / inspected；已落地）
- [x] **LAN-69** P5 工作台行为与契约测试（已落地）
- [x] **LAN-79** P5 工作台页面打进交付物（`frontend/dist` 随仓库走；已落地）
- [x] **LAN-67** P5 采集机真机验收（verify-cockpit 六项 PASS；已落地）
- [x] **LAN-73** P6 换机迁移说明（`docs/ops-windows-migrate.md`；已落地）
- [x] **LAN-72** P6 程序与数据目录分离（`resolve_data_root`；已落地）
- [x] **LAN-74** P6 离线许可校验钩子（`aion.license`；已落地，PR #33）

## Next（执行顺序）

| # | Task | 说明 |
| --- | --- | --- |
| 22 | 分析与故障检测 | **LAN-14 本轮已收口**（P2T5）；后续为阶段 2 以外增强 |
| 23 | ~~P5T0 架构改写单机一体~~ | **LAN-40 完成（仅文档）** |
| 24 | ~~P5T1 驾驶舱只读索引~~ | **完成（LAN-44）**：`data/cockpit.sqlite`；无 Web |
| 25 | ~~P5T2 本机驾驶舱 Web~~ | **已撤回（LAN-47）**；不再作为现行能力 |
| 26 | ~~P5T3 驾驶舱 UI 重构~~ | **已撤回（LAN-47）**；不再作为现行能力 |
| 27 | ~~P5T4 Data Contract / API~~ | **LAN-48 已落地**：读侧契约 + `127.0.0.1` API，不含业务页面，不触采集端 |
| 28 | ~~P5T5 Frontend Foundation~~ | **LAN-49 已落地**：`frontend/` + 同进程托管 dist |
| 29 | ~~P5T6 Dashboard~~ | **LAN-50 已落地**：`/` 今日态势 + 14 日矩阵 |
| 30 | ~~P5T7 Device~~ | **LAN-51 已落地**：`/device/:id` 单设备钻取 |
| 31 | ~~P5T8 DayInspection~~ | **LAN-52 已落地**：`/day` 当日筛选 + 已有归档导出 |
| 32 | ~~P5T9 前端修正~~ | **LAN-53 已落地**：日期贯穿 + 首屏比例 + 导航 |
| 33 | ~~P5T10 态势密度~~ | **LAN-54 已落地**：矩阵日号 + 侧栏过滤 + 六个小模块 |
| 34 | ~~P5 离线运行时交付~~ | **LAN-68 已落地**：`docs/ops-windows-cockpit.md` + `run_cockpit_api.ps1`（不注册任务计划） |
| 35 | ~~P5 索引进日批~~ | **LAN-70 已落地**：04:15 登记表包装脚本末尾 rebuild；不新增第五个任务 |
| 36 | ~~P5 数据质量字段进契约~~ | **LAN-71 已落地**：DeviceDay 时钟 / parse / inspected 只读转义；不改索引 schema |
| 37 | ~~P5 工作台行为与契约测试~~ | **LAN-69 已落地**：`tests/test_cockpit_behavior.py` 锁住日期/缺日/筛选/矩阵/导出；无 Playwright |
| 38 | ~~P5 工作台页面打进交付物~~ | **LAN-79 已落地**：`frontend/dist` 随仓库提交；采集机不装 Node |
| 39 | ~~P5 采集机真机验收~~ | **LAN-67 已落地**：verify-cockpit 六项 PASS；Phase 5 本轮收口 |
| 40 | ~~P6 换机迁移说明~~ | **LAN-73 已落地**：`docs/ops-windows-migrate.md` |
| 41 | ~~P6 程序与数据目录分离~~ | **LAN-72 已落地**：默认仍合一；可配 `AION_DATA_ROOT` / `paths.data_root` |
| 42 | ~~P6 离线许可校验钩子~~ | **LAN-74 已落地**（PR #33）：默认 `license.required=false`；程序根 `config/license.json` |
| 43 | 日批包装 stderr 不再杀掉整批 | **LAN-112，已落地（PR #37）**。不是 LAN-75。不改采集代码 |
| 44 | SSH 读循环分页回显不再刷新空闲计时 | **LAN-107，已落地（#38）**。不改命令表，不登设备 |
| 45 | 日报缺 summary 时已有 meta 标成批次未完成 | **LAN-108，已落地（#39）**。不补写 summary。不改包装脚本、SSH、登记表、索引 |
| 46 | 空闲超时把已收缓冲写入原始文件 | **LAN-109 已落地**（main `81baa58`，PR #43）。截断上限 65536 字节。不改空闲计时，不写 `backups/` |
| 47 | 解析字段与文档口径 | **LAN-121**。华为告警级别与接口错误计数、DPtech 电源 Abnormal、温度默认单源、死代码。不改 P0–P3。办公网补采未做 |

## Notes

- 命令表以 `docs/profiles.md` 为准。日批：basic 02:30 → standard 03:30 → report 04:00 → registration 04:15（末尾
  rebuild 索引）。
- 运行时数据不入库。`frontend/dist` 随仓库走（LAN-79 已落地）。本机无 `run_cockpit.py` / 无 8765。LAN-48 只读 API 已落地。LAN-49
  前端壳已落地。LAN-50 态势首页已落地。LAN-51 设备详情已落地。LAN-52 当日巡检已落地。LAN-53 前端修正已落地。LAN-54 态势密度已落地。LAN-55
  `_device_ids`（`d460eaa`）已落地。LAN-68 离线运行时交付已落地。LAN-70 索引进日批已落地。LAN-71 数据质量字段进契约已落地。LAN-69
  工作台行为与契约测试已落地。LAN-67 采集机验收已落地。LAN-73 换机迁移说明已落地。LAN-72 程序与数据目录分离已落地。LAN-74
  离线许可校验钩子已落地。LAN-112 日批包装已落地（PR #37）。LAN-107 已落地（#38）。LAN-108 已落地（#39）。
  LAN-109 已落地（main `81baa58`）。当前记录票是 LAN-121。采集机不在办公网时不要采集。
