# Changelog

## Unreleased

### Added

#### LAN-121：解析字段、死代码与文档口径（2026-09-28）

- 华为活跃告警 `max_severity` 取结构化行里的级别。DPtech 没有独立告警命令，保持 null。计分仍看告警原文
- 华为 interface brief 在表头有 `inErrors` / `outErrors` 时求和；没有这两列则为 null。up/down 计数不变
- DPtech 电源 `Abnormal` 不再收成 Absent。登记表电源列记故障
- 风险引擎只减 `deduction`。删除走不到的分数回退，以及未使用的 CPU/内存百分比别名
- DPtech 温度异常默认与 `thresholds.temp_abnormal_c` 共用 70。解析不读 settings。非默认值不重算已落盘 JSON
- 文档：LAN-109 已在 main `81baa58`。工作约定是 `AGENTS.md`。采集机不在办公网时不要采集。
  2026-09-25 回办公网后只补日报再登记。2026-09-26 至 2026-09-28 按 basic、standard、日报、登记顺序重跑
- Ignore：`.cursorignore` 增加 `config/license.json`。`.gitignore` 继续排除运行时目录、
  `config/settings.yaml`、`config/license.json`、`data/cockpit.sqlite`。
  `.cursorindexingignore` 不隐藏 `资料库/**/*.md` 与报告模板。文件名保留，不另起一套

#### LAN-109：空闲超时把已收缓冲写入原始文件（2026-09-22）

- 命令空闲超时时，原始文件同时保留 `[collect error]` 和超时前的缓冲片段。片段按 65536 UTF-8 字节截断，避免无界回显整份写盘
- `bytes` 记截断后的片段长度。其它 SSH 失败没有片段时仍只写错误行，`bytes=0`
- 不改空闲计时何时刷新（LAN-107）。不改 `max_more_pages`、命令表、六个 `run_*.ps1`、日报文案。失败输出不写 `backups/`
- 单测 `tests/test_ssh_client.py`、`tests/test_p3t9_correctness.py`。不登设备。已落地（main `81baa58`，PR #43）

#### LAN-108：日报缺 summary 时已有 meta 标成批次未完成（2026-09-22）

- `summary_<profile>.json` 缺失但当日已有 `meta_<profile>.json`：批次状态为「批次未完成」，计数只来自这些 meta 的 `success`。没有 meta 的设备不算成功
- summary 与该剖面 meta 都没有：仍是「未采集」。设备一览该列仍是 `data`
- 不补写 summary。不改六个 `run_*.ps1`、SSH、登记表 meta 回退、索引 null
- 单测 `tests/test_daily_report.py`。不登设备。已落地（GitHub #39）

#### LAN-107：SSH 读循环分页回显不再刷新空闲计时（2026-09-22）

- `_read_until_prompt`：分页回显（CSI / ESC、C0 控制字节、补页空格，以及同一块里被退格抹掉的字节）不刷新空闲计时。正文仍刷新。慢速持续流出的大配置没有墙钟上限
- 不改 `max_more_pages`、`config_command_timeout`、命令表、六个 `run_*.ps1`。不按设备写特例
- 当时原始文件只写错误行。缓冲落盘已由 LAN-109 在 main `81baa58` 落地
- 单测 `tests/test_ssh_client.py`。不登设备。已落地（GitHub #38）

#### LAN-112：日批包装 stderr 不再把整批杀掉（2026-09-22）

- 六个 `scripts/run_*.ps1` 调用 Python 时拆掉 Windows PowerShell 5.1 的 `$ErrorActionPreference = Stop` 加原生 stderr
  `2>&1` 管道。该次调用用 Continue。`python -u` 让进度在进程还活着时进日志。头、正文、`exit=` 都用
  `Add-Content -Encoding utf8`，不再头尾 UTF-8、正文 UTF-16。不回写历史日志
- 脚本退出码等于 Python 退出码。退出码 1 仍表示至少一台失败
- `run_registration_daily.ps1`：生成步骤 stderr 且退出码 1 之后仍重建索引；exit 2 仍跳过
- 日志已打开之后，找不到 python 或脚本路径不存在：非 0 退出并写入该日志。解析数据根时找不到 python 仍非 0 退出
- 排查句：`docs/ops-windows-basic-schedule.md`、`docs/ops-windows-standard-schedule.md`、
  `docs/ops-windows-report-schedule.md`、`docs/ops-windows-registration-schedule.md`。不改任务时间、任务名、动作路径
- 已落地（GitHub #37）。不改采集 / 解析 / 空闲计时。未在 Windows PowerShell 5.1 上跑

#### 文档口径：LAN-74 已落地，当前票改为 LAN-112（2026-09-22）

- LAN-74 在 Linear 为 Done。GitHub #33 于 2026-09-18 合入 main `427877f`。进行中标记改为已落地
- 当时当前实现票改为 LAN-112（日批包装：stderr 不再把整批杀掉）。不是 LAN-75。LAN-112 已落地（GitHub #37）
- 本条只同步文档。不改采集 / 解析 / 包装脚本

#### LAN-74：P6 离线许可校验钩子（2026-09-18）

- `aion.license.evaluate_license` / `enforce_license`：本机离线校验程序根 `config/license.json`
- `license.required` 缺省 `false`。无文件时 collect / 日报 / 登记 / 工作台启动与现在一样。非 bool → `ConfigError` / exit 2
- 已放文件则仍校验 `issued_to`、`expires`（`YYYY-MM-DD`，`>=` 本机今天有效）。非法 / 过期 / `required=true` 缺文件 → 四个业务入口
  exit 2，不采集、不写报、不听 8766。cleanup 不检查
- `config/license.example.json`；`.gitignore` 增加 `config/license.json`。包装脚本不解析许可文件
- 文档：`docs/conventions.md`、`docs/ops-windows-migrate.md`（许可跟程序走，不跟数据根）、`docs/ops-windows-cockpit.md`
- 单测 `tests/test_license.py`。不改 collect 命令表 / parser / 扣分 / 索引 schema / LAN-48 路径 / LAN-72 数据根。无 MSI / 无在线激活 /
  无硬件绑定 / 无签名。不开 Phase 7
- 已落地（GitHub #33，2026-09-18 合入 main `427877f`）

#### LAN-72：P6 程序与数据目录分离（2026-09-18）

- 单一解析 `aion.config.resolve_data_root()`：非空 `AION_DATA_ROOT` → 非空 `paths.data_root` → 程序根（仓库根）
- 默认不配 env / 不配 `data_root` 时，路径与 LAN-73 合入时相同。不搬现网数据，不写自动迁移，不写死盘符
- `raw/` `data/` `reports/` `backups/` `logs/` 与 `data/cockpit.sqlite` 默认写数据根；inventory / settings /
  `frontend/dist` 仍在程序根
- `config/settings.example.yaml` 增加 `paths.data_root`（空=仓库根）。非法类型 → `ConfigError` / CLI exit 2
- cleanup 无 `--root` 时清数据根。六个 `run_*.ps1` 经 `scripts/_data_root.ps1` 写数据根 `logs/`
- `docs/ops-windows-migrate.md` 分「未拆（默认）」和「已拆」；conventions / cockpit / 日批文档点到数据根
- 单测 `tests/test_data_root.py`。不改 collect 命令表 / parser / 扣分 / 索引 schema / LAN-48 HTTP 路径
- 已落地

#### LAN-73：P6 换机迁移说明（2026-09-18）

- 新文档 `docs/ops-windows-migrate.md`：换 Windows 采集机只拉仓库 + 拷运行时数据 + Python，不装 Node、不手改代码
- 现行布局仍是仓库根 = 程序 + 数据（**不做** LAN-72 目录分离）。必移仓库（含 `frontend/dist`）、`.venv` 或按
  `requirements.txt` 重装、清单，以及 `data/` `reports/` `raw/` `backups/` `logs/`（若要历史）
- 不移 / 不交付：`config/settings.yaml`、`~/.ssh` 私钥、`node_modules`、资料库 PDF、`data/cockpit.sqlite`（新机
  `--all-days` 重建）
- 新机四个日批仍按已有 `docs/ops-windows-*-schedule.md` 注册，**不**注册驾驶舱；先 `--all-days` 再 `run_cockpit_api.ps1`
- `docs/ops-windows-cockpit.md` / `docs/conventions.md` 链到换机文档；无参 rebuild 只写今天，多日须先 `--all-days`
- 不写死盘符。不改 collect / parser / 扣分 / 索引 schema / API 路径。无 `run_cockpit.py` / 无 8765
- 已落地

#### LAN-67：P5 采集机真机验收（verify-cockpit 六项 PASS）（2026-09-18）

- 采集机入口 `http://127.0.0.1:8766/`，按 LAN-67 六项跑全表：首页四计数、14 日矩阵缺日色与点格日期、需关注对日报/登记表、详情时钟不可信与采集日横轴、当日六档筛选与仅
  html/xlsx 导出、四个日批且 8766 非常驻
- 六项 `PASS`。清单台数跟启用 inventory / `inventory_total`（本次 22）。`parse_warning` 抽查无命中、04:15 自动写入「今天」标次日观察
- 不改 collect / parser / 扣分 / 索引 schema / 页面实现。证据在 `temp/verify-cockpit/`（不入库）
- 已落地；Phase 5 本轮收口

#### LAN-79：P5 工作台页面打进交付物（`frontend/dist` 随仓库走）（2026-09-18）

- Cloud Agent 构建 `frontend/`，提交 `frontend/dist/`（含 `index.html` 与 assets）
- `.gitignore` 改为 `/dist/`，不再忽略 `frontend/dist`；`node_modules/` 仍不入库
- 采集机启动 = 拉代码 + `.venv` + `run_cockpit_api.ps1`；删掉「从开发机拷 dist」日常前提
- 缺 dist 提示改为 `git pull`，不写采集机 `npm install`；开发机改源码后 `npm ci` + `npm run build` 并把新 dist 一并提交
- 文档：`docs/ops-windows-cockpit.md`、`docs/conventions.md`、PROGRESS / AGENTS / PROJECT
- 已落地

#### LAN-69：P5 工作台行为与契约测试（2026-09-18）

- 用纯 Python unittest 锁住已落地工作台行为：日期缺省=今天、非法日期结构化错误不 500、缺日 `day_status=no_data` 且 counts 为 null、未知设备
  404、导出仅 html/xlsx 且缺档不撒 raw/backups
- 前端源码 + 纯函数：三页读同一 `?date=`、矩阵格点进 `/device/:id?date=`、当日六档筛选（全部 / P0–P3 / 采集失败；`parse_warning`
  是状态不是第七档）、站点·角色只滤首页矩阵、`clock_unreliable=true` 不采信 `device_recorded_time` 作横轴
- 单测 `tests/test_cockpit_behavior.py`（`dispatch` + 源码断言；无 Playwright / 无 `--all` / 不改 API 路径）
- 已落地

#### LAN-71：P5 数据质量字段进契约（NTP / parse / inspected）（2026-09-18）

- `DeviceDay` 补设备级 `clock_unreliable` / `device_recorded_time`（只读转义当日 `analysis.json` 的
  `inspected[]` / 风险行；已有 `clock_note` / `ntp_status` / `clock_status` / `ntp_synchronized`
  原样透出，不新造采集侧字段）
- `GET /api/device/{id}` 与 `GET /api/day` 的 device 对象带上述字段；缺 NTP / 无 parse 提示 / 缺日不 500（缺则省略或空数组）
- `/device/:id` 显示时钟/时钟不可信、parse 提示条数与摘要、当日 basic/standard；`clock_unreliable=true` 时不把
  `device_recorded_time` 当趋势横轴
- 态势 / 当日页把 `counts.attempted` 与 `counts.inspected` 分开写；缺日 counts 仍为 null
- 单测 `tests/test_cockpit_quality.py`（固定 fixture；无 `--all` / 无 Playwright / 不改扣分）
- 已落地

#### LAN-70：P5 索引进日批（派生层自动刷新）（2026-09-18）

- `scripts/run_registration_daily.ps1` 在 `generate_registration.py` 之后调用
  `rebuild_cockpit_index.py`（无参数=今天）
- 登记失败仍 rebuild；只有 exit 2 且还没跑生成才跳过；退出码取较重；同一 `logs/registration-YYYY-MM-DD.log`
- 不新增第五个日批任务，不改 04:15，不 `Register-ScheduledTask`；手动 `run_cockpit_api.ps1` 仍不注册
- 文档：`docs/ops-windows-registration-schedule.md`、`docs/ops-windows-cockpit.md`、`docs/conventions.md`
  写清登记表之后 rebuild；操作说明以仓库根为准（顺手去掉 basic/standard/report 计划文档里的盘符示例）
- 单测 `tests/test_cockpit_index_daily.py`（包装脚本顺序 + 不注册任务计划；无 `--all`）
- 已落地

#### LAN-68：P5 离线运行时交付（2026-09-17）

- 新文档 `docs/ops-windows-cockpit.md`：开发机 `npm ci` + `npm run build` 产出 `frontend/dist`（当时约定不入库；**LAN-79 起
  dist 随仓库提交**）；采集机 `rebuild_cockpit_index.py` 后 `serve_cockpit_api.py`；浏览器只开
  `http://127.0.0.1:8766/`
包装脚本 `scripts/run_cockpit_api.ps1`：重建索引后启动，对齐现有 `run_*.ps1`；**不注册**任务计划（索引进日批已由 LAN-70 挂在登记表 04:15）
- 无 dist 时 API 仍 200，页面写清「前端未构建」；禁止 `--host 0.0.0.0`、禁止暴露 raw/backups、运行时不调 Node / 不采集 / 不调模型
- 单测 `tests/test_cockpit_offline_runtime.py`（包装脚本路径断言 + 文档约束；无运行时 Node）
- 已落地

#### LAN-54 / P5T10：态势密度（2026-09-17）

- 矩阵列头改为日号（换月列 `9/4`）；侧栏补当日状态 / 清单台数 / 站点·角色多选（只滤首页矩阵）/ 最近有数据日
- 首页三卡下、矩阵上固定 6 个小模块：采集完整度、时钟不可信、解析提示、备份四态、站点分布、CPU≥80 或内存≥90（展示阈值，不改 risk_engine）
- 只消费 LAN-48 已有字段；缺日 / null 画「—」；不改索引 schema / 不新增 API
- 单测 `tests/test_cockpit_density.py`（无运行时 Node）
- 已落地

#### LAN-53 / P5T9：工作台前端修正（2026-09-17）

- 侧栏共用一个 `<input type="date">`；态势 / 当日巡检链接带当前 `?date=`；无 id 的「设备详情」改为「从矩阵或当日表点入」
- 态势首屏：概览 / 分布 / 需关注三列 + 14 日矩阵占满剩余高度 + 8 态图例；备份摘要收成一行；主区去掉 `max-width: 80rem`
- `/day` 筛选与导出同行、表头 sticky；`/device/:id` 身份+状态+资源上半屏，趋势 16rem，风险可滚
- 单测 `tests/test_cockpit_polish.py`（无运行时 Node）；不改 LAN-48 路径语义 / 索引 schema
- 已落地

#### LAN-52 / P5T8：Daily Inspection（2026-09-17）

- `/day?date=` 当日明细：顶栏日期 + `day_status`、六档筛选、设备表、钻取已有 `/device/:id`、导出已落盘 html/xlsx
- 只调 LAN-48 `GET /api/day`、`GET /api/overview`、`GET /export/daily_inspection.html`、`GET
  /export/registration.xlsx`；不 fetch `analysis.json`
- 筛选在 `devices[]` 上客户端完成：全部 / P0 / P1 / P2 / P3 / 采集失败；fail 不塞进 P0；`not_run` / `no_data` 只在全部
- 缺日「该日无巡检数据」；缺档 404 `export_missing` 写「该日无此归档」；CPU/内存 `null` 画「—」
- 单测 `tests/test_cockpit_day.py`（无运行时 Node）；DeviceDetail 不回退
- 留给后续票：LAN-48 未暴露字段（如独立 `ntp_ok` / 评分）按 — 降级，不改 Read Model / 不改索引 schema

#### LAN-51 / P5T7：Device Detail（2026-09-17）

- `/device/:id?date=` 单设备钻取：身份、当日状态、CPU/内存、14 日趋势、风险要点、NTP/备份/未恢复
- 只调 LAN-48 `GET /api/device/{id}` 与 `GET /api/device/{id}/history?days=14`；404 `unknown_device`
  写「清单或索引中无此设备」
- `cpu_percent` / `memory_percent` / 风险计数为 `null` 画「—」；缺日 ≠ 健康；时钟不可信时横轴只用采集日
- 单测 `tests/test_cockpit_device.py`（无运行时 Node）
- 留给后续票：当日巡检见 LAN-52

#### LAN-50 / P5T6：Dashboard V2（2026-09-17）

- `/` 态势首页：今日概览、健康分布、需关注、14 日矩阵、备份摘要计数
- 只调 LAN-48 `GET /api/overview|history|day`；缺日「该日无巡检数据」；`counts.*` 为 `null` 画「—」
- 矩阵 8 态色值只在 CSS tokens；单测 `tests/test_cockpit_dashboard.py`（无运行时 Node）
- 留给后续票：当日巡检见 LAN-52

#### LAN-49 / P5T5：Frontend Foundation（2026-09-17）

- `frontend/`：React + TypeScript + Vite + ECharts；色板只在 CSS tokens；路由占位 Dashboard / DayInspection /
  DeviceDetail（不做业务页）
- `serve_cockpit_api.py` 同进程托管 `frontend/dist`，仍只绑 `127.0.0.1`（默认 8766）；无 dist 时 API 仍 200
- 安全头补 `Referrer-Policy` 与 CSP `default-src 'self'`；静态路径不托管 raw/data/backups/reports
- 单测 `tests/test_cockpit_frontend.py`；运行时不调 Node
- 留给后续票：当日巡检见 LAN-52

#### LAN-48 / P5T4：Cockpit Data Contract / API（2026-09-17）

- 在 LAN-44 只读索引之上加 Read Model：`DaySummary` / `DeviceDay` / `RiskEvent` + 状态枚举（不引 Pydantic）
- 只读 API：`scripts/serve_cockpit_api.py`，绑 `127.0.0.1`（默认 8766，无 `--host`）
- `GET /api/overview|day|history`、`GET /api/device/{id}`、`GET /api/device/{id}/history`；export 仅已有
  html/xlsx
- 采集失败 ≠ 设备风险；无 analysis 时风险计数为 `null`；缺日 `no_data`；不改索引 schema
- 单测 `tests/test_cockpit_api.py`（临时目录 + `rebuild_index`）；未做页面 / 未改采集端

### Changed

#### LAN-55：read_model `_device_ids`（2026-09-17，`d460eaa`）

- `_device_ids` 用 `_as_text` + set 收集 index 中的设备 id
- 已落地

#### LAN-47：回退驾驶舱 Web（保留 LAN-44 索引）（2026-09-17）

- 撤回已合并的 LAN-45 / LAN-46 本机 Web（四块页、NOC 一屏、`scripts/run_cockpit.py`、`127.0.0.1:8765`）
- 保留只读 SQLite 索引：`index.py` / 查询 / `cli.py` / `rebuild_cockpit_index.py` /
  `tests/test_cockpit_index.py` / `data/cockpit.sqlite`
- 本机页面 Web 已撤回；V2 规划已锁定于 Linear《Phase 5 规划（工作台 V2，2026-09-17）》
- 本票不实现前端 V2；未改采集 / parser / 扣分 / 日报 / 登记 / SSH / 日批

### Added（近期摘要）

- P5T0 / LAN-40 单机 Windows 一体（文档）
- P5T1 / LAN-44 驾驶舱只读 SQLite 索引
- P5T2 / LAN-45、P5T3 / LAN-46 本机 Web：已由 LAN-47 撤回
- Phase 2 / P2T1–T5、R1、P3/P4 日报与登记链：已合入

逐条历史以 `404a29f`（对齐前最后一份完整 CHANGELOG）为准；`PROGRESS.md` 为现行进度。
