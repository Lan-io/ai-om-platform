# AGENTS.md — AI-OM-Platform

## Project

多厂商网络设备 AI 自动化运维平台。
只读巡检、配置分析、故障检测与指导、配置备份、自动报告；本机驾驶舱为 Phase 5（只读 SQLite 索引已落地；LAN-45/46 Web 已撤回；LAN-48 Read Model / API
已落地；LAN-49 前端壳已落地；LAN-50 态势首页已落地；LAN-51 设备详情已落地；LAN-52 当日巡检已落地；LAN-53 前端修正已落地；LAN-54 态势密度已落地；LAN-55
`_device_ids` 已落地；LAN-68 离线运行时交付已落地；LAN-70 索引进日批已落地；LAN-71 数据质量字段进契约已落地；LAN-69
工作台行为与契约测试已落地；LAN-79 工作台页面打进交付物已落地；**LAN-67 采集机验收六项 PASS，Phase 5 本轮收口（已落地）**；**LAN-73
换机迁移说明（已落地）**；**LAN-72 程序与数据目录分离（已落地）**；**LAN-74 离线许可校验钩子（已落地）**）。拓扑已移出 Phase 5。

当前厂商：Huawei、H3C、DPtech（保持可扩展）。

## Architecture

- **职责边界**：
  - `src/aion/ssh/`：SSH 会话层
  - `src/aion/vendors/`：厂商插件注册表（`supports` / `commands` / `parse`）；collect 只查表
  - `src/aion/profiles/`：采集 Profile 定义（命令表仍在此，不按 hostname/IP 分叉）
  - `src/aion/parsers/`：厂商输出解析
  - `src/aion/analysis/`：数据分析与风险计算
  - `src/aion/report/`：报告渲染
  - `src/aion/registration/`：设备登记表
  - `scripts/`：CLI 入口、调度包装、独立工具
  - `tests/`：测试与设备输出 fixtures
- **默认部署**：单台 Windows 一体（采集 + 文件真源 + 驾驶舱只读索引）。不以独立平台服务器或麒麟 VM 为现行方案。本机页面 Web 属 V2：LAN-48 API
  已落地，LAN-49 前端壳已落地，LAN-50 态势首页已落地，LAN-51 设备详情已落地，LAN-52 当日巡检已落地，LAN-53 前端修正已落地，LAN-54
  态势密度已落地，LAN-68 离线运行时交付已落地，LAN-70 索引进日批已落地，LAN-71 数据质量字段进契约已落地，LAN-69
  工作台行为与契约测试已落地，LAN-79 工作台页面打进交付物已落地，LAN-67 采集机验收已落地，LAN-73 换机迁移说明已落地，LAN-72
  程序与数据目录分离已落地，LAN-74 离线许可校验钩子已落地。LAN-112 日批包装已落地（PR #37）。
  LAN-107 SSH 读循环已落地（#38）。LAN-108 日报缺 summary 已落地（#39）。
  LAN-109 空闲超时缓冲落盘已落地（main `81baa58`）。
  当前记录票是 LAN-121（2026-09-28 解析与文档修正；办公网补采未做）。
- **本机**：SSH 只读登录、数据采集、本地解析、定时任务、文件存储；驾驶舱索引已落地；LAN-48 只读 API 已落地。模型仅用于开发、迭代脚本和复杂故障分析，不进入日检 / 日报 /
  登记运行时。

数据流：本机采集 → 本地 `raw/` + `data/` → 日报 / 登记表 → 驾驶舱只读索引。无「向平台推送 API」。V2 在索引之上加 Read Model / API + 本机只读
Web（运行时无 Node / 无外网 / 无采集 / 无模型）。

历史双机（本机推 API → 后期 Linux/麒麟虚拟机）方案已被 2026-09-15 决策取代。

**重要**：日常定时巡检、日报、登记表由纯 Python 脚本执行（不调用模型）。模型仅用于开发、迭代脚本和复杂故障分析。

采集机不在办公网时不要采集。

2026-09-25 回到办公网后只补日报，再跑登记（重建索引），不要为这一天再登设备。
2026-09-26 至 2026-09-28 按 basic、standard、日报、登记的顺序各跑完一轮。
四个日批的 `StartWhenAvailable` 会在同一秒补跑，补跑时要按这个顺序手工执行。
细则在 `docs/ops-windows-basic-schedule.md`，以及 standard / report / registration 三份日程说明，
也写在 `PROGRESS.md` 的 2026-09-28 决策。工作约定以本文件为准，不要再建已删除的规则目录。

## Source of Truth

代码是实现真相。文档冲突时先识别并报告，不要自行选边改代码。任务规格以 Linear 为准，不以 Notion 为准。

| 问题 | 读哪里 |
| --- | --- |
| 项目目标与阶段摘要 | `PROJECT.md` |
| 当前阶段、已完成工作、历史决策 | `PROGRESS.md` |
| 目录、CLI、依赖、类型、ignore | `docs/conventions.md` |
| Profile 命令边界与成功标准 | `docs/profiles.md` |
| 日报与风险规则 | `docs/reporting.md` |
| 设备清单 | `docs/device-inventory.json` |
| SSH 主机密钥 / legacy | `docs/ops-ssh-hostkeys.md` |
| 当前记录票 | Linear LAN-121。LAN-109 已落地于 main `81baa58`。LAN-75 至 LAN-78、LAN-110、LAN-111 不是当前实现票 |

不要把上述文档中的摘要扩展成新规则，也不要把命令表、进度、阈值数字复制进本文件。

## Hard Rules

- 只使用只读账号，禁止任何写操作（配置修改、save 等）；不得为测试向设备下发配置命令。
- 设备列表必须从 docs/device-inventory.json 读取，禁止猜测或硬编码。
- 厂商差异通过 vendor 字段 + 解析策略处理，禁止写死单一厂商逻辑。
- 所有采集结果必须同时保存：原始输出（raw/）+ 结构化 JSON（data/）。
- 目录结构必须严格遵循 docs/conventions.md（日期优先 + 设备 id），禁止自行发明其他组织方式。
- 重要进度与决策变更必须同步更新 PROGRESS.md 和 CHANGELOG.md。
- 不提交 raw/、data/、logs/、temp/、backups/、reports/ 下的运行时数据。
- 脚本必须模块化，可独立命令行运行，返回明确成功/失败状态。
- `资料库/` 默认不参与索引；编写采集与解析时可 `@` 打开对应手册或 `资料库/**/*.md` 链接页，优先以官方文档为准。
- 访问 paramiko 等第三方库内部属性/方法（存根未导出、Pylance 报 `reportAttributeAccessIssue`）时，必须用 `cast(Any, ...)` 或 `#
  type: ignore[attr-defined]` 并注释原因；禁止留红线，禁止全局关类型检查。细则见 `docs/conventions.md`「访问第三方库内部属性」。
- **basic profile 已冻结**（见 `docs/profiles.md`），禁止再向 basic 命令表增加告警/堆叠/环境等项。
- **禁止绕过主机密钥校验**。
- **未经用户明确要求不要跑 `--all` 或扩大并发**。
- **不得新增 pandas、matplotlib、playwright、weasyprint 等依赖**。
- **不引入 Netmiko**；会话层保持自研 Paramiko 客户端。
- **不引入 ntc-templates**；basic / standard / deep 解析均自研。三厂商（含 DPtech）输出差异大，该库覆盖不了本机机型。

## Tech Preferences

- 本机脚本优先 Python 3.11+；SSH 使用 **paramiko**（当前 pin `>=3.5,<4`）。
- `socket` / `paramiko.Channel` I/O 用 bytes；发送前对 `str` 显式 encode，避免 bytes/str 混用。
- 定时任务使用 Windows 任务计划程序。
- 配置与规则尽量外置，避免硬编码。

## Development Approach

- 阶段 1 采用「最小可验证单元」：先选一台设备打通完整公共框架（连接、采集、落盘、基础解析），验证通过后再扩展同厂商，最后引入新厂商。
- 禁止一上来就写全量多厂商大脚本。
- basic 冻结后：standard 先实机点名验证命令，再写 `profiles/standard.py` 与对应 parser。

## Testing & QA

- 改已有行为时先看相关测试是否已覆盖。修 bug 优先补能复现问题的测试。新 parser 走现有 fixtures 模式。
- 不要改测试去迎合错误实现。不要删测试来消除失败。不要伪造设备输出。改厂商 parser 时检查对应 vendor fixture 与回归测试。
- 回归范围按模块，不另造测试框架：`src/aion/ssh/` → SSH client tests；
  `src/aion/profiles/` → profile / collection tests；`src/aion/parsers/` → 对应 vendor fixtures/tests；
  `src/aion/analysis/` → analysis / report tests；`src/aion/report/` → daily report tests；
  `src/aion/registration/` → registration tests。

## Reporting & Outputs

- 日报与登记表运行时不得调用模型，不得执行设备采集；只分析已经落盘的数据。
- 正式日报交付：`reports/YYYY-MM-DD/analysis.json` 与 `daily_inspection.html`。`daily_inspection.md` 只是调试副本。
- 登记表正式产物：`reports/YYYY-MM-DD/registration.xlsx`。
- 风险等级和健康分以 `docs/reporting.md` 为准。不得擅自改变 P0–P3 语义。不得恢复 `active_count > 0 → P1`。
  计划内 shutdown、空光模块、接入半双工等过滤保持现有定义。建议须带主机名与管理地址。

## Session Start

默认以本文件为准，**不要每个会话都读齐全部领域文档和 22 台 inventory**。

按任务再读：

| 任务 | 再读 |
| --- | --- |
| **审计 / 架构设计 / 后续规划**（可不改代码） | `PROGRESS.md` + 话题相关 `docs/*.md`；遵守下文 `Planning & Audit` 章节 |
| 判断当前阶段 / 下一步 | `PROGRESS.md` |
| 改 parser / profile / 命令边界 | `docs/profiles.md`、`docs/conventions.md`、对应 fixtures |
| 改日报 / 风险 / 登记表 | `docs/reporting.md`、`docs/conventions.md` |
| 改 SSH / 主机密钥 / 算法 | `docs/conventions.md`、`docs/ops-ssh-hostkeys.md` |
| 新增或修改设备 | `docs/device-inventory.json`、`docs/conventions.md` |
| 改架构或阶段目标 | `PROJECT.md`、`PROGRESS.md` |

## Planning & Audit

讨论方案、审计、架构、排期、路线图时，即使不改代码，也须遵守：

1. **先读再答**：`PROGRESS.md` + 本话题对应领域文档
   （`profiles` / `reporting` / `conventions` / `ops-ssh-hostkeys` / `PROJECT.md`）。
   未读不得假设命令表、阈值、进度。
2. **只出方案**：代码是实现真相；文档冲突先报告，不自行选边改代码或编造未实现能力。
3. **规划禁令**：不得建议运行时调用模型；未经用户明确要求不得建议 `--all`、批量真机、扩大并发；
   不得建议 Netmiko / ntc-templates / pandas / matplotlib / playwright / weasyprint。
4. **领域对齐**：采集/parser/profile → `docs/profiles.md`；日报/登记/风险 → `docs/reporting.md`；目录/CLI/ignore → `docs/conventions.md`。
5. **可落地性**：规划代码变更时，说明 fixtures/回归测试范围（见本文件 `Testing & QA`）；涉及 SSH/采集时再对齐相关规范。
6. **不复制事实源**：不要把 docs 摘要扩写成新规则；细节留在 `docs/`。
