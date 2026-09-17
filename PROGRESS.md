# Progress — AI-OM-Platform

**Last Updated**: 2026-09-17

## Current Phase

Phase 5 — **本机驾驶舱**（P5T0 架构已锁定为单机 Windows 一体；**P5T1 / LAN-44 只读 SQLite 索引已落地；本机 Web 已按 LAN-47 撤回，等待 V2 规划票**）。阶段 3 报告与登记日批已收口。Cursor 规范分层已落地（Rules 指向 docs，不复制事实源）。P2T5 历史未恢复告警可见已落地；**LAN-14 / Phase 2 故障检测本轮收口**。无人值守：02:30 basic → 03:30 standard → 04:00 report → 04:15 registration。

## Decisions（2026-09-15，P5T0 架构锁定）

- **默认部署 = 单台 Windows 一体**：采集 + 文件真源 + 本地 Web 驾驶舱。不再以「必须再有一台平台服务器 / 麒麟 VM」为现行方案。
- **驾驶舱范围**：系统运行状态、当日巡检、巡检视角的网络概况、历史查询与导出。不做设备实时监控（Zabbix）。不含拓扑（已移出 Phase 5）。
- **阶段表**：5 本机驾驶舱 → 6 硬化与授权 → 7 手册库与模型适配。
- **运行时零模型**：日检 / 日报 / 登记表不调模型。MSI 推迟。授权钩子属 Phase 6。SQLite 索引是后续票，本票只写规划不实现。
- 历史「本机与平台解耦（API）/ 后期虚拟机」表述已被本决策取代，见 `PROJECT.md` / `AGENTS.md`。

## Decisions（2026-09-17，LAN-47）

- **撤回 LAN-45 / LAN-46 已合并的本机驾驶舱 Web**（含四块页、NOC 一屏、`run_cockpit.py` / `127.0.0.1:8765`）。代码回到 LAN-44 索引层之后、Web 之前。
- **保留**：`index.py` / 索引查询 / `cli.py` / `rebuild_cockpit_index.py` / `tests/test_cockpit_index.py` / `data/cockpit.sqlite` 路径与 gitignore；LAN-40 单机 Windows 一体定位不回退。
- 不推倒采集 / 分析 / 日报 / 登记表 / SSH / 日批。本票不实现前端 V2。
- 此后不以「本机 Web 已上线」为现行能力；V2 另开规划票。

## Decisions（2026-09-16，P5T3 / LAN-46，已由 LAN-47 撤回）

- 在 LAN-45 同一进程上重构首屏：暗色 NOC 一屏（底 `#0B0F14` / 卡 `#121820`），四块为今日健康环、告警设备、近 14 日趋势、等级分布。历史 HTML/xlsx 放到 `/history`，不铺在首屏。
- 字体只内嵌阿里巴巴普惠体 Regular + Medium woff2；图表只内嵌一份 Apache ECharts。无 npm / CDN / FastAPI / Flask。
- `/api/day?date=` 只读索引 + 当日 `analysis.json`。不改索引表结构、命令表、parser、扣分、日批。
- 本决策覆盖 LAN-45 中「禁止图表库 / 暗色主题 / 复用日报浅色 styles.css」的首屏视觉约束；绑 `127.0.0.1:8765` 与 stdlib `http.server` 不变。

## Decisions（2026-09-16，P5T2 / LAN-45，已由 LAN-47 撤回）

- 本机只读 Web 绑 `127.0.0.1`，默认端口 8765，可 `--port`。CLI：`python scripts/run_cockpit.py [--port N] [--root PATH]`。
- 一页四块（系统运行状态 / 当日巡检 / 网络概况 / 历史与导出）；顶栏日期选择。缺日写「无当日数据」，不崩。
- 只展示与导出已有 HTML/xlsx，不重新生成；不把 raw/备份正文返回浏览器。启动时索引缺失可调用 LAN-44 `rebuild_index`。
- stdlib `http.server` + 服务端 HTML；复用日报 `styles.css` 变量。禁止 FastAPI / Flask / pandas / Tailwind / 图表库 / 暗色主题 / 登录盒。不改命令表、parser、扣分、日批。

## Decisions（2026-09-15，P5T1 / LAN-44）

- 驾驶舱索引是派生层：真源仍是 `data/` `reports/` `backups/` `logs/` 按日目录。
- 库路径 `data/cockpit.sqlite`，gitignored，不提交。只用 stdlib `sqlite3`。
- 本票不做 HTTP / HTML 看板 / FastAPI / Flask。不改命令表、parser、扣分、日批。

## Decisions（2026-09-02，Cursor 规范分层）

- **Rule vs 事实源**：`.cursor/rules/*.mdc` 只约束 AI 怎么工作；命令表/目录/日报规则仍以 `docs/profiles.md`、`docs/conventions.md`、`docs/reporting.md` 为准。禁止把 docs 全文搬进 Rule，禁止把 `PROGRESS.md` 写进 Rule。
- **Session Start 按需读文档**：不再要求每个新会话读齐 inventory 与全部领域文档。
- **ignore 分层**：`.cursorignore` = AI 尽量不可见（venv + 密钥类）；`.cursorindexingignore` = 默认不索引但仍可 `@`。`资料库/` PDF 不索引，`资料库/**/*.md` 可索引。不把 raw/data/reports/资料库放进 `.cursorignore`。
- **未做**：Skills / Hooks / CI；命令表与计划任务不变。
- **规划/审计护栏（同日补充）**：`08-planning-audit.mdc` 常驻；`03`–`07` 增加 `description` 触发词（全量审计、后续规划等），纯聊天无 `.py` 打开时由 `08` + 智能挂载补齐约束。

## Decisions（2026-08-14）

- **basic 冻结**：不再增加命令。
- **standard**：堆叠·环境·**活跃告警**·**限量日志/trap 采样（近 24h 解析侧过滤）**·**clock/ntp**；不做全量日志导出。
- **deep** / **Netmiko** / **Nornir**：占位 / 不引入 / 暂缓。
- 资料：`资料库/迪普LSW6600交换机/` 已含命令手册 v6.2.3、典型配置 v7.0、用户手册 v6.1。
- Profile 单一事实源：`docs/profiles.md`。

## Decisions（2026-08-17，P3T1）

- **ntc-templates：不引入**；basic / standard / deep 均不采用。原因：三厂商（含 DPtech ADX/LSW）输出差异大，现有解析已自研覆盖，引入后仍要做 schema 映射并增加依赖。
- **paramiko：维持 `requirements.txt` 中 `paramiko>=3.5,<4`**。较新主版本移除 SHA-1 KEX，本机部分接入交换机（如 S5720）仅提供该类算法；设备侧 SSH 算法升级并另开专项评估前不升级。
- 日常巡检与日报均为纯 Python，运行时不调用模型。

## Decisions（2026-08-18，P3T2）

- 日报正式交付：`analysis.json` + `daily_inspection.html`。Markdown 仅调试，不得作为唯一交付。
- 风险分级 P0–P3 与健康分写死为可调常量，规则见 `docs/reporting.md`；文案为模板，不调模型。
- 报告主展示主机名 / 管理地址 / 厂商 / 角色；`device_id` 仅次要。
- 允许 jinja2；禁止 pandas / matplotlib / playwright / ntc / Netmiko。
- 备份缺失须同时没有 `collected=true` 与当日非空 `backups/*.cfg`。告警扣分按原文级别/类型，禁止 `active_count>0` 一律 P1/−10。
- 计划内不记问题：手工 shutdown、空口无光模块、接入半双工。接口 Up/Down 只认近期日志/告警原文。运维建议须带主机名与管理地址。

## Decisions（2026-08-19，P3T5）

- **主机密钥**：在自研 Transport 握手后校验。未知主机走 TOFU（追加 known_hosts + 日志），已登记但不匹配则拒绝。K3 原文的「RejectPolicy + 带外确认」由本任务覆盖为 TOFU。默认不得关闭校验。
- **legacy 算法**：`allow_legacy_algorithms` 只作用于当前连接；禁止类级永久前置 SHA-1。paramiko 仍钉 `>=3.5,<4`。

## Done

- [x] 阶段 0 文档与清单；阶段 1 basic 全厂商最小验证 + 批量入口
- [x] basic 冻结；`docs/profiles.md`；文档对齐（PROJECT / conventions / AGENTS）
- [x] standard 命令表修订（日志策略 + clock/ntp + 明确不做项）
- [x] 迪普 LSW 官方手册入库
- [x] **P2 T1** dev-02 Huawei standard 命令点名（2026-08-14）
  - 对照表：`tests/fixtures/huawei_s12700e_standard/PROBE_RESULTS.md`
  - 要点：CSS 用 `display css status`；温度用 `display temperature all`；`display alarm active` 空输出=无告警；logbuffer **无 starttime**；trap/log size 50 约 0.3s / 8–10KB
  - basic 冒烟：`collect.py --profile basic --device-id dev-02` exit 0
- [x] **P2 T2** Huawei standard 最小实现（2026-08-14）
  - `profiles/standard.py` + `parsers/huawei_standard.py`；CLI `--profile standard`
  - 全部 optional；空 `display alarm active` → active_count=0
  - 实机：`collect.py --profile standard --device-id dev-02` exit 0；产物 stack/environment/alarms/clock/meta
  - basic 回归：`collect.py --profile basic --device-id dev-02` exit 0
  - 非 Huawei：`--profile standard --device-id dev-01` exit 2
- [x] **P2 T3** Huawei standard 第二台 + meta 分 profile（2026-08-14）
  - 真源：`meta_basic.json` / `meta_standard.json`；`summary_<profile>.json`；`meta.json` / `summary.json` 仅本次兼容
  - fixtures：`tests/fixtures/huawei_s5720_standard/`
  - 实机 exit 0：dev-08 standard+basic；dev-02 standard+basic 回归；两份 meta 共存
  - parser 最小适配：iStack / Slot-FanID / sensor=NA / 结构化告警行
- [x] **P2 T4** H3C standard 命令点名（2026-08-14，仅探测）
  - 对照：`tests/fixtures/h3c_s10506_standard/PROBE_RESULTS.md`
  - 要点：`display irf configuration`；`display environment` 直接有温度；`display alarm` 短表；`display logbuffer size 50` 无 starttime
  - **未实现** H3C collect/parser；`--profile standard --device-id dev-01` 仍 exit 2（T4 当时状态；T5 已实现）
- [x] **P2 T5** H3C standard 最小实现（2026-08-14）
  - `profiles/standard.py` 支持 H3C；`parsers/h3c_standard.py`（IRF→stack、H3C 时钟/日志时间戳、24h 过滤）
  - 全部 optional；`display trapbuffer` unrecognized，**未纳入**命令表
  - 实机：`--profile standard --device-id dev-01` exit 0；basic dev-01 exit 0
  - Huawei 回归：`--profile standard --device-id dev-02` exit 0
- [x] **P2 T6** DPtech LSW standard 命令点名（2026-08-16，仅探测）
  - 对照：`tests/fixtures/dptech_lsw6600_standard/PROBE_RESULTS.md`
  - 要点：`show vsm`；环境用 `show environment [power\|fan]`；日志用 `show logging syslog recent 50`；**无 show alarm**
  - **未实现** DPtech collect/parser；`--profile standard --device-id dev-05` 仍 exit 2（T6 当时状态；T7 已实现）
- [x] **P2 T7** DPtech LSW standard 最小实现（2026-08-16）
  - `profiles/standard.py` 仅 switch；`parsers/dptech_standard.py`（VSM→stack、environment 综合表、ISO 日志 24h）
  - 无独立 alarm：`active_count=0`，不从 syslog 伪造活跃告警
  - 实机：dev-05 standard+basic exit 0；回归 dev-01 / dev-02 standard exit 0
  - ADX dev-03 `--profile standard` exit 2
- [x] **P2 T8** DPtech ADX standard 命令点名（2026-08-16，仅探测）
  - 对照：`tests/fixtures/dptech_adx3000_standard/PROBE_RESULTS.md`
  - 要点：主备是 **`show hotbackup state`**（silence/master）；**无 `show vsm`**；环境用 `show environment [power|fan]`；日志用 `show logging syslog recent 50`；**无 show alarm**；`show ntp status` 可用但本机未同步
  - **未实现** ADX collect/parser；`--profile standard --device-id dev-03` 仍 exit 2（T8 当时状态；T9 已实现）
- [x] **P2 T9** DPtech ADX standard 最小实现（dev-03，2026-08-17）
  - 独立 `_DPTECH_ADX_STANDARD`（9 条全部 optional）；`parsers/dptech_standard.py` 按 raw key 分流
  - `stack_type=hotbackup`；环境兼容无 Frame[] 的 `Power[n]`/`Fan[n]`；`alarms.active_count=0`
  - 实机：dev-03 standard+basic exit 0；回归 dev-05 LSW / dev-02 Huawei standard exit 0
  - 未改 basic；未并入 LSW 表
- [x] **P2 T10** standard `--all` 冒烟（2026-08-17）
  - `collect.py --profile standard --all` exit 0
  - eligible=22 attempted=22 succeeded=22 failed=0 skipped=0
  - 真源 `data/2026-08-17/summary_standard.json`（profile=standard / mode=all / order=inventory-array）
  - 抽查：Huawei switch / H3C switch / DPtech LSW / DPtech ADX 四类 `meta_standard.json` + stack/environment/alarms/clock 均在
  - 未改 basic；未提交 raw/data
- [x] **P2 T11** Windows 每日 basic `--all` 任务计划（2026-08-17）
  - 包装脚本 `scripts/run_basic_all.ps1`（无 bat）；说明 `docs/ops-windows-basic-schedule.md`
  - 任务名 `AI-OM-basic-daily`，每日 02:30；立即运行验证 exit 0
  - `data/2026-08-17/summary_basic.json`：eligible=22 attempted=22 succeeded=22 failed=0 skipped=0
  - 未改 basic 命令表；未注册 standard 日批；未提交 raw/data/密钥
- [x] **P2 T12** Windows 每日 standard `--all` 任务计划（2026-08-17）
  - `scripts/run_standard_all.ps1`；`docs/ops-windows-standard-schedule.md`
  - 任务 `AI-OM-standard-daily`，每日 03:30；立即运行 LastTaskResult=0
  - `summary_standard.json`：eligible=22 attempted=22 succeeded=22 failed=0 skipped=0
  - `AI-OM-basic-daily` 仍为 02:30 / `run_basic_all.ps1`；未改命令表；未提交 raw/data/密钥
- [x] **P3 T1** 关闭开放项 + 日报入口（2026-08-17）
  - 书面关闭：不引入 ntc-templates；paramiko 钉死 3.x（见上方 Decisions）
  - 当时以 Markdown 为 MVP 呈现；**正式交付已由 P3T2 改为 HTML + analysis.json**
  - 未改 basic/standard 命令表
- [x] **P3 T2** 巡检日报重构：分析引擎 + 管理级 HTML（2026-08-18）
  - `src/aion/analysis/load_day.py` + `risk_engine.py`；`src/aion/report/`（Jinja2 模板）
  - 正式产物：`reports/YYYY-MM-DD/analysis.json` + `daily_inspection.html`；MD 仅调试
  - P0–P3 规则 + 健康分；主展示主机名/IP/角色；不调模型
  - 依赖仅新增 jinja2；未引入 pandas/matplotlib/playwright/ntc/Netmiko
  - 未改采集命令表与采集逻辑；规则见 `docs/reporting.md`
  - 修订：备份认盘上 `.cfg`；告警按种类计分并列出原文；已巡检一览 + SVG 饼/柱图
- [x] **日报过滤 + 版权 + 全量重采（2026-08-18）**
  - 过滤 shutdown / 空光模块 / 接入半双工；接入 `recent_log_sample`；建议绑定主机名+IP
  - HTML 版权：青岛市教育装备与信息技术中心 网络运维团队，电话 18678958207
  - 全量采集 basic+standard `--all` 均 22/22；报告 `reports/2026-08-18/`
  - 修改前备份在桌面 `0818备份`
  - 补：`active_sample` 全量保留；dev-07 第 9 条及以后的 LOS/光模块失效进入报告；resumed 收光忽略
- [x] **日报呈现（同口多次 Down / 告警全文 / 备份说明，2026-08-18）**
  - 同端口多次 up/down 合并计数；网络健康通栏展示原文；备份结论并入巡检成果
  - 回退副本：桌面 `0818备份-2`（含当时 `reports/2026-08-18`）
  - 再修：空电源槽不告警；风险表短描述；原报告已备份后按 2026-08-18 数据重生成
- [x] **P3 T3** 日报挂接 Windows 任务计划（2026-08-18）
  - `scripts/run_report_daily.ps1`；说明 `docs/ops-windows-report-schedule.md`；`docs/conventions.md` 补日批包装入口一句
  - 任务 `AI-OM-report-daily`，每日 04:00（standard 03:30 之后缓冲）；`--no-markdown`
  - 正式产物 `reports/YYYY-MM-DD/analysis.json` + `daily_inspection.html`；不写调试 MD
  - 手动包装脚本 exit 0；立即运行 LastTaskResult=0；日志含 start/exit
  - `AI-OM-basic-daily` 仍为 02:30 / `run_basic_all.ps1`；`AI-OM-standard-daily` 仍为 03:30 / `run_standard_all.ps1`
  - 未改命令表 / parsers / risk_engine / 模板；未引入新依赖；未提交 raw/data/logs/reports/密钥
- [x] **P3 T3.1** 审计 P0/P1 正确性修复（2026-08-19）
  - A1：会话 recv 改为 incremental UTF-8，跨 TCP 块不再独立 decode
  - A4：认证失败 / 缺钥 / 无法加载私钥不重试，仅网络类错误重试
  - A2+B5：H3C `link status is DOWN` 与 DPtech 接口+DOWN 进 `alarm_port_down`；`Administratively DOWN` 仍过滤
  - A3：DPtech 温度按 `TEMP_ABNORMAL_C=70` 计 abnormal；改写恒 0 死断言并加过热样本
  - A7：同 kind 告警组取最重级别/扣分，不再取首条
  - **未做（当时）**：A5/A6 已由 P3T5 完成；B8 已由 P3T6 完成；仍待 R1–R3
  - 未改命令表与三计划任务名称/时间；未引入新依赖；未提交 raw/data/logs/reports/密钥
- [x] **P3 T4** 数据保留与清理（2026-08-19）
  - `cleanup_old_data.py`：raw 30 / data 90 / backups 180 / logs 90 / reports 365；`--dry-run` / `--date-ref`
  - 只删日期目录或 logs 带日期文件；保护 `.gitkeep` 与当天
  - `run_cleanup.ps1` + `docs/ops-windows-cleanup-schedule.md`（可选 `AI-OM-cleanup-weekly` 周日 05:00）
  - 按天保留，未做 GFS 月度快照
  - 未改命令表 / parsers / risk_engine / 三任务时间；未引入新依赖；未提交运行时数据
- [x] **P3 T5** 安全基线 A5+A6（2026-08-19）
  - A5：自研 Transport 在 `start_client` 之后、公钥认证之前校验主机密钥；默认 `~/.ssh/known_hosts`（`ssh.known_hosts` 可覆盖）
  - 匹配继续；不匹配 `HostKeyMismatchError`（不重试）；未知主机 TOFU 追加写入并打日志（类型 + SHA256 指纹）
  - 删除未执行的 `AutoAddPolicy`；禁止默认关闭校验
  - A6：去掉类级 `_preferred_kex` 永久前置 SHA-1；`apply_ssh_algorithm_policy` 只改当前 Transport
  - `allow_legacy_algorithms: true`：该连接现代算法优先再追加 SHA-1，并可关 rsa-sha2；`false`：不提供 SHA-1 KEX、不关 rsa-sha2
  - 运维说明：`docs/ops-ssh-hostkeys.md`；`settings.example.yaml` 已改语义注释
  - 单测：`tests/test_ssh_client.py`（match / mismatch / TOFU / 类级 preferred 无脏状态）；全量 `tests/` 144 OK
  - 真机：`basic` dev-02 / dev-08 exit 0；`basic --all` eligible=22 attempted=22 succeeded=22 failed=0；`standard --all` 22/22 failed=0
  - 未做 inventory `legacy_ssh` 覆盖（22/22 不需要）
  - 未改命令表与四个计划任务名称/时间；未引入新依赖；未提交 raw/data/logs/reports/known_hosts/密钥
- [x] **P3 T6** 清单/配置退出码 B8（2026-08-19）
  - `JSONDecodeError` / 非数组 / 元素非对象 / 缺 id / id 重复 / 非法 id（`^[A-Za-z0-9_-]+$`）→ `InventoryError` → collect CLI **exit 2**
  - `--config` 指定但不存在不再静默回退默认；YAML 语法错误与 `ssh`/`retention` 关键类型非法 → `ConfigError` → **exit 2**
  - 单设备 `device_id` 不在清单仍为 2；批量清单文件级错误在进循环前 2；单台采集失败仍为 1
  - 单测：`tests/test_inventory_config.py`；`.venv` 下 `tests/` **166 OK**
  - 未改命令表 / parsers / risk_engine / 模板 / P3T5 安全策略 / 计划任务名称与时间
  - 未引入新依赖；未提交运行时数据
  - **未做（当时）**：R1–R3、`registration.xlsx`（已由 P3T7 完成）
- [x] **P3 T7** 登记表自动化 `registration.xlsx`（2026-08-20）
  - `src/aion/registration/` + `scripts/generate_registration.py`
  - 正式产物：`reports/YYYY-MM-DD/registration.xlsx`（conventions 写死）
  - 以 inventory 数组顺序输出全量行；无当日 data 时巡检列为「无」
  - 主机名/型号：当日 `identity.json` 非空覆盖清单；备份认 `config_backup.collected` 或当日非空 `.cfg`
  - 依赖新增 `openpyxl>=3.1,<4`；禁止 pandas
  - 单测：`tests/test_registration.py`；`.venv` 下 `tests/` **173 OK**；本机 22 行、顺序与清单一致
  - 当时未注册独立计划任务（P3T7.1 已挂 04:15）；未改命令表 / parsers / risk_engine / SSH
  - 未提交运行时数据（xlsx 在 `reports/`，gitignore）
- [x] **P3 T7.1** 登记表健康一览 + 日批挂接（2026-08-21）
  - 追加 CPU% / 内存% / 温度℃ / 电源 / 风险 / 异常摘要；空槽 INFO 电源不算异常
  - 风险优先 `analysis.json`，否则调用现有 `analyze_day`；不改 `risk_engine` 语义
  - 标红：≥90 红、≥80 黄、温度 abnormal、电源故障、P0/P1（整行浅红）、巡检 fail、备份无
  - `scripts/run_registration_daily.ps1`；`docs/ops-windows-registration-schedule.md`
  - 任务 `AI-OM-registration-daily` Ready，每天 04:15，Principal=`11295`（复用 report）
  - 既有任务仍为 basic 02:30 / standard 03:30 / report 04:00
  - 包装脚本手动 exit 0，日志含 start/exit；本机 2026-08-20 xlsx 22 行、新列与标红可见
  - 未改命令表 / parsers / 任务时间；禁止 pandas；未提交运行时数据
- [x] **P3 T8** 阈值外置（2026-08-21）
  - settings `thresholds`：cpu/mem P3=80 P2=90，`temp_abnormal_c=70`（与原常量一致）
  - `get_thresholds` 单一入口；`analyze_day(thresholds=)`；登记标红不再单独 import 模块常量
  - 非法类型 ConfigError；无该段则行为不变
  - 单测 `tests/test_thresholds.py`；`.venv` 下 `tests/` **183 OK**
  - 未改命令表 / parsers / 计划任务；未提交运行时数据
  - **未做**：R1–R3
- [x] **P3 T9** K3 残留 P2 正确性 B9/B10/原子写/ifname（2026-08-21）
  - B9：磁盘/解析等非 SSH 异常写 fail meta（`success=false`），exit 1，保留已采 raw
  - B10：共享 `aion.cli_reject`；补 `Invalid input` / `Invalid command`；paging 禁用仍含裸 `invalid`，不误杀会话
  - JSON/raw 原子写（`*.tmp` + `os.replace`）
  - `normalize_ifname` 去连字符；Huawei 口名回归 + H3C `Ten-GigabitEthernet` 对齐
  - 可选：meta `ssh_key` 仅文件名；requirements 注释 4.0
  - 单测 `tests/test_p3t9_correctness.py`；`.venv` 下 `tests/` **196 OK**
  - 真机冒烟：`collect.py --profile basic --device-id dev-08` exit 0
  - 未改命令表与计划任务；未做 R1–R3；未提交运行时数据
- [x] **R2** 合并 basic/standard 采集主路径（2026-08-21）
  - `_collect_profile` + `_ProfileSpec`：命令循环、required 判定、fail meta 只维护一份
  - `collect_basic` / `collect_standard` 薄包装；`collect_one` 走统一入口
  - 产物 schema / exit 码 / P3T9 fail meta / CLI reject / 原子写不变
  - 单测 `TestProfileMergeWrites`；`.venv` 下 `tests/` **197 OK**
  - 真机：`basic` dev-08 exit 0；`standard` dev-02 exit 0（optional 的 stack/environment 失败与既有机型差异一致）
  - 未改命令表与计划任务；**未做 R1 / R3**；未提交运行时数据
- [x] **R3** 抽取 parser 公共层（2026-08-21）
  - `parsers/_common.py`：清洗、月份、KV、UTC+8 缺省时区、24h 过滤、alarm 装配
  - 三份 standard parser 改为导入；消除 Huawei 缺省 UTC 与 H3C/DPtech +8 的分叉
  - basic 未抽（接口挑选/CLI error 有厂商差异）
  - 单测 197 OK；真机 `basic` dev-08 / `standard` dev-02 均 exit 0
  - **未做 R1**；未改命令表 / schema / risk；未提交运行时数据
- [x] **Cursor 规范分层**（2026-09-02）
  - `AGENTS.md`：Source of Truth + 按需 Session Start；Hard Rules 保留
  - `.cursor/rules/`：01–07 短规则，指向 docs，不复制命令表/进度/阈值
  - `.cursorignore` 补密钥类；`.cursorindexingignore` 去掉全局 `**/*.html`（避免误伤日报模板），资料库 Markdown 可索引
  - `docs/conventions.md` 写明三套 ignore 职责；`PROJECT.md` 一句 SSOT 指针
  - 未改命令表 / parsers / risk / 计划任务；**未做 R1**；未建 Skill / Hook / CI
- [x] **Cursor 规划/审计护栏**（2026-09-02）
  - `08-planning-audit.mdc`：`alwaysApply: true`；纯规划/审计会话补齐 tripwire
  - `03`–`07`：`description` 含审计/规划触发词；保留 `globs` 供写代码时挂载
  - `AGENTS.md` Session Start 增「审计 / 架构设计 / 后续规划」行
  - 未改业务代码 / 计划任务
- [x] **P4 T1** 解析失败可见性 parse_warnings（2026-09-03）
  - `load_day`：JSON 损坏 / 非对象 / basic 成功缺 `resources.json` / standard 成功缺 `alarms.json` 写入设备级 `parse_warnings`；`time_filter=none` 且 `log_count>0` → `log_timestamps_unparsed`
  - `analysis.json` 顶层 `parse_warnings`；HTML「解析提示」P3 展示；**不改** `risk_engine` 扣分与健康分
  - `docs/reporting.md`：parse_warnings 不参与 P0–P2 扣分
  - 单测：损坏 JSON / 时间戳全失败 / 真正空日志；`.venv` 下 `tests/` **200 OK**
  - 未改命令表 / parsers / 日批；**未做 R1**；未跑真机；未提交运行时数据
- [x] **P4 T2** 登记表 parse_warnings 列（2026-09-13）
  - `registration.xlsx` 增加「解析提示」列；按 `device_id` 展示当日 `analysis.json` 的 `parse_warnings` 短摘要；有内容标黄，无则空
  - **不并入**风险/异常摘要；**不改** `risk_engine` 扣分
  - 单测：有 warning / 无 warning
  - 未改命令表 / parsers / 日批时间；**未做 R1**；未跑真机；未提交运行时数据
- [x] **R1** 厂商插件注册表（2026-09-14）
  - `VendorPlugin` + `src/aion/vendors/`：Huawei / H3C / DPtech 挂注册表；`collect` / `get_*_commands` / `_parse_outputs` 只查表
  - 命令表仍在 `profiles/basic.py` 与 `profiles/standard.py`，内容未改；DPtech standard 仍按 `switch`/`loadbalancer` 分表
  - 单测 `tests/test_vendor_registry.py`：查表、未知厂商、未知 DPtech 类型拒绝
  - 未新增厂商；未改日批名称/时间、risk 数字、paramiko pin；未跑真机 / `--all`

- [x] **P2 T1** 配置备份连续性与变更可见（LAN-35，2026-09-15）
  - 对比当日与上一存在非空 `backups/YYYY-MM-DD/<id>.cfg` 的备份日
  - `analysis.json` 每台：有备份 / 缺当日 / 与上次相同 / 有变更（短摘要，不落全量 diff）
  - HTML 巡检一览备份列展示；缺当日走既有 `backup_missing`；**不改**扣分数字
  - 单测有/无备份、相同、变更；未改命令表 / 日批 / 厂商；未跑真机 / `--all`

- [x] **P2 T2** 登记表备份列对齐 LAN-35 四态（LAN-36，2026-09-15）
  - `registration.xlsx`「配置备份」读 `inspected[].backup_status`；无 analysis 回退有/无
  - 缺当日标红；变更短摘要、不改 `risk_engine`；单测四态
  - 未改命令表 / 日批名称与时间；未跑真机 / `--all`

- [x] **P2 T3** 备份对比忽略时钟/banner/密文噪声（LAN-37，2026-09-15）
  - 对比前归一化：行内时间戳、单独 `!`/空白行、显然 banner/密文重编码；语义不变 → `unchanged`
  - 真变更仍 `changed` + 短摘要；不改 `risk_engine` 扣分与登记表列映射
  - 单测：仅时间戳、仅 `!`、ADX 密文重编码、命令增删；未改命令表 / 日批；未跑真机 / `--all`

- [x] **P2 T4** 跨日风险与资源趋势（LAN-38，2026-09-15）
  - 读昨日 `analysis.json`；不存在或损坏则跳过趋势、不失败
  - 风险：新增 / 连续出现 / 今日消失（设备+code，端口类含口名）；CPU/内存百分点变化
  - HTML「跨日趋势」；不改扣分与阈值；登记表不增列
  - 单测覆盖无昨日、新增、持续、消失、资源升降；未改命令表 / 日批；未跑真机 / `--all`

- [x] **P2 T5** 历史未恢复告警可见、不采信未对齐 NTP（LAN-39，2026-09-15）
  - 持续标「历史未恢复」或「连续 N 天」；新增仍「新增」；年龄只读 `consecutive_days`
  - 告警原文时间仅展示为「设备记录时间」；`ntp_unsync` 则不采信并注明时钟不可靠
  - 不改扣分、不消除历史告警、不改命令表 / 日批；**LAN-14 本轮收口说明**
  - 单测：新增、连续 N 天、ntp 不采信、时钟可靠仍展示；未跑真机 / `--all`

- [x] **P5T0** 架构改写：单机 Windows 一体（LAN-40，2026-09-15）
  - 默认部署改为采集 + 文件真源 + 本地 Web 驾驶舱；不以平台服务器 / 麒麟 VM 为现行方案
  - 阶段表：5 本机驾驶舱 → 6 硬化与授权 → 7 手册库与模型适配；拓扑移出 Phase 5
  - 仅文档；未改 `src/` / `tests/` / 命令表 / 日批名称与时间；未实现驾驶舱代码 / SQLite / MSI
  - 历史「本机推 API / 后期虚拟机」表述加取代说明后不再作为现行架构

- [x] **P5 T1** 驾驶舱只读索引（LAN-44，2026-09-15）
  - `src/aion/cockpit/` + `scripts/rebuild_cockpit_index.py [--date|--all-days]`
  - `data/cockpit.sqlite`：按日 summary 计数、报告文件标记、设备成败与 analysis 风险等级；不含 raw/配置正文
  - 缺日不崩溃；同日先删后写；库损坏可重建
  - 单测临时目录；未跑真机 / `--all`；无 Web

- [x] **P5 T2** 本机驾驶舱 Web（LAN-45，2026-09-16）→ **已由 LAN-47 撤回**（2026-09-17）
  - 曾落地 `run_cockpit.py` 与四块页；不再作为现行能力

- [x] **P5 T3** 驾驶舱 UI 重构（LAN-46，2026-09-16）→ **已由 LAN-47 撤回**（2026-09-17）
  - 曾落地 NOC 一屏与图表；不再作为现行能力

- [x] **LAN-47** 回退驾驶舱 Web、保留 LAN-44 索引（2026-09-17）
  - 删除 Web 入口、`web.py`、`day_payload.py`、cockpit `static/`、`test_cockpit_web.py`
  - `__init__.py` 不再导出 Web server；索引 CLI / 单测保留
  - 未改命令表 / parser / 扣分 / 日报模板 / 登记表 / SSH / 日批；未跑真机 / `--all`

- [x] **K3-P2** SSH 会话层残留（2026-09-14）
  - prompt/More 尾部窗口；空闲超时刷新；drain 真丢弃；回显过宽与正文 `--More--`；send 超时重试；Transport 异常关 socket
  - 单测 `tests/test_ssh_client.py`；禁止真机 `--all`
  - 未改命令表 / 日批；paramiko 仍 `>=3.5,<4`；**未做 R1**

## Next（执行顺序）

| # | Task | 说明 |
| --- | --- | --- |
| 1 | ~~dev-02 点名验证 Huawei standard~~ | 完成 |
| 2 | ~~实现 Huawei standard + CLI~~ | T2 完成 |
| 3 | ~~CLI `--profile standard`；basic 回归~~ | 完成 |
| 4 | ~~同厂商第二台 + meta 分文件~~ | T3 完成 |
| 5 | ~~H3C standard 点名（dev-01）~~ | T4 完成 |
| 6 | ~~H3C standard 实现（dev-01）~~ | T5 完成 |
| 7 | ~~DPtech LSW standard 点名（dev-05）~~ | T6 完成 |
| 8 | ~~DPtech LSW standard 实现（dev-05）~~ | **T7 完成（仅 switch）** |
| 9 | ~~ADX standard 点名（dev-03）~~ | **T8 完成（仅点名；未实现）** |
| 10 | ~~ADX standard 实现（dev-03）~~ | **T9 完成（独立表；未并入 LSW）** |
| 11 | ~~standard `--all` 冒烟~~ | **T10 完成：22/22 成功，failed=0** |
| 12 | ~~Windows 任务计划~~ | **T11 完成：`AI-OM-basic-daily` 每日 02:30** |
| 13 | ~~standard 日批~~ | **T12 完成：`AI-OM-standard-daily` 每日 03:30** |
| 14 | ~~关闭 ntc / paramiko 升级开放项 + 日报入口~~ | **P3T1 完成** |
| 15 | ~~分析引擎 + 管理级 HTML 日报~~ | **P3T2 完成** |
| 15b | ~~计划内告警过滤 + 版权 + 全量重采~~ | **2026-08-18 完成** |
| 16 | ~~日报挂接任务计划~~ | **P3T3 完成：`AI-OM-report-daily` 每日 04:00** |
| 16b | ~~审计 P0/P1 正确性修复~~ | **P3T3.1 完成（A1/A4/A2+B5/A3/A7）** |
| 17 | ~~数据保留与清理~~ | **P3T4 完成（按天保留；未做 GFS）** |
| 17b | ~~安全基线专项 A5+A6~~ | **P3T5 完成：TOFU/不匹配拒绝；legacy 按连接；basic+standard --all 22/22** |
| 17c | 架构重构 | **R1 / R2 / R3 完成**（厂商注册表 + collect 合并 + parser 公共层） |
| 17d | ~~登记表自动化~~ | **P3T7 + P3T7.1 完成**：xlsx 健康列 + `AI-OM-registration-daily` 04:15 |
| 17e | ~~清单退出码~~ | **P3T6 / B8 完成**：JSON/配置错误 exit 2 |
| 18 | ~~阈值外置~~ | **P3T8 完成**：settings `thresholds`，日报与登记共用 |
| 19 | ~~K3 残留 P2 正确性~~ | **P3T9 完成**：B9 fail-meta / B10 CLI reject / 原子写 / ifname |
| 20 | ~~R2 collect 主路径合并~~ | **R2 完成**：`_collect_profile` |
| 21 | ~~R3 parser 公共层~~ | **R3 完成**：`parsers/_common.py` |
| 21b | ~~Cursor 规范分层~~ | **完成**：Rules 指向 SSOT；未建 Skill / Hook / CI |
| 21c | ~~Cursor 规划/审计护栏~~ | **完成**：`08-planning-audit` + `03`–`07` description |
| 21d | ~~P4T1 解析失败可见性~~ | **完成**：`parse_warnings`；不改扣分 |
| 21e | ~~P4T2 登记表 parse_warnings 列~~ | **完成**：xlsx「解析提示」；不改 `risk_engine` |
| 21f | ~~K3-P2 SSH 会话层残留~~ | **完成**：空闲超时 / prompt 窗 / drain / echo / More / send / socket |
| 21g | ~~R1 厂商插件注册表~~ | **完成**：`src/aion/vendors/`；命令表未改 |
| 21h | ~~P2T1 配置备份连续性~~ | **完成（LAN-35）**：有备份/缺当日/相同/变更；不改扣分 |
| 21i | ~~P2T2 登记表备份列四态~~ | **完成（LAN-36）**：xlsx 对齐 `inspected[].backup_status`；不改扣分 |
| 21j | ~~P2T3 备份对比忽略噪声~~ | **完成（LAN-37）**：时钟/`!`/密文重编码不算变更；不改扣分 |
| 21k | ~~P2T4 跨日风险与资源趋势~~ | **完成（LAN-38）**：昨日 analysis 对比；无昨日不失败；不改扣分 |
| 21l | ~~P2T5 历史未恢复告警可见~~ | **完成（LAN-39）**：日报链年龄；不采信未对齐 NTP；**LAN-14 本轮收口** |
| 22 | 分析与故障检测 | **LAN-14 本轮已收口**（P2T5）；后续为阶段 2 以外增强 |
| 23 | ~~P5T0 架构改写单机一体~~ | **LAN-40 完成（仅文档）**：单机 Windows 一体 |
| 24 | ~~P5T1 驾驶舱只读索引~~ | **完成（LAN-44）**：`data/cockpit.sqlite`；无 Web |
| 25 | ~~P5T2 本机驾驶舱 Web~~ | **已撤回（LAN-47）**；不再作为现行能力 |
| 26 | ~~P5T3 驾驶舱 UI 重构~~ | **已撤回（LAN-47）**；不再作为现行能力 |
| 27 | 本机驾驶舱 Web V2 | **等待规划票**（本票不实现） |

## Notes

- paramiko 内部属性：`cast` / `type: ignore`（conventions）
- 只读账号 nmclaw；运行时数据不入库
- 命令表与日志策略以 `docs/profiles.md` 为准，勿多处复制
- 同一天 basic + standard 产物共存；**真源**为 `meta_<profile>.json` / `summary_<profile>.json`；`meta.json` / `summary.json` 仅为最后一次
- Windows 日批：`AI-OM-basic-daily` 02:30 → `AI-OM-standard-daily` 03:30 → `AI-OM-report-daily` 04:00（`--no-markdown`）→ `AI-OM-registration-daily` 04:15；可选 `AI-OM-cleanup-weekly` 周日 05:00
