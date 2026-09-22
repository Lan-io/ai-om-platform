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

- **默认部署**：单台 Windows 一体（采集 + 文件真源 + 驾驶舱只读索引）。不以独立平台服务器或麒麟 VM 为现行方案。本机页面 Web 属 V2：LAN-48 API
  已落地，LAN-49 前端壳已落地，LAN-50 态势首页已落地，LAN-51 设备详情已落地，LAN-52 当日巡检已落地，LAN-53 前端修正已落地，LAN-54
  态势密度已落地，LAN-68 离线运行时交付已落地，LAN-70 索引进日批已落地，LAN-71 数据质量字段进契约已落地，LAN-69
  工作台行为与契约测试已落地，LAN-79 工作台页面打进交付物已落地，LAN-67 采集机验收已落地，LAN-73 换机迁移说明已落地，LAN-72
  程序与数据目录分离已落地，LAN-74 离线许可校验钩子已落地。LAN-112 日批包装已落地（PR #37）。LAN-107 SSH 读循环已落地（#38）。当前实现票是 LAN-108（日报：缺 summary 时不要把已有 meta 标成未采集；本 PR）。
- **本机**：SSH 只读登录、数据采集、本地解析、定时任务、文件存储；驾驶舱索引已落地；LAN-48 只读 API 已落地。模型仅用于开发、迭代脚本和复杂故障分析，不进入日检 / 日报 /
  登记运行时。

数据流：本机采集 → 本地 `raw/` + `data/` → 日报 / 登记表 → 驾驶舱只读索引。无「向平台推送 API」。V2 在索引之上加 Read Model / API + 本机只读
Web（运行时无 Node / 无外网 / 无采集 / 无模型）。

历史双机（本机推 API → 后期 Linux/麒麟虚拟机）方案已被 2026-09-15 决策取代。

**重要**：日常定时巡检、日报、登记表由纯 Python 脚本执行（不调用模型）。模型仅用于开发、迭代脚本和复杂故障分析。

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
| 当前实现票 | Linear LAN-108（日报：缺 summary 时不要把已有 meta 标成未采集；本 PR） |

不要把上述文档中的摘要扩展成新规则，也不要把命令表、进度、阈值数字复制进 Cursor Rules。

## Hard Rules

- 只使用只读账号，禁止任何写操作（配置修改、save 等）。
- 设备列表必须从 docs/device-inventory.json 读取，禁止猜测或硬编码。
- 厂商差异通过 vendor 字段 + 解析策略处理，禁止写死单一厂商逻辑。
- 所有采集结果必须同时保存：原始输出（raw/）+ 结构化 JSON（data/）。
- 目录结构必须严格遵循 docs/conventions.md（日期优先 + 设备 id），禁止自行发明其他组织方式。
- 重要进度与决策变更必须同步更新 PROGRESS.md 和 CHANGELOG.md。
- 不提交 raw/、data/、logs/、temp/、backups/ 下的运行时数据。
- 脚本必须模块化，可独立命令行运行，返回明确成功/失败状态。
- `资料库/` 默认不参与索引；编写采集与解析时可 `@` 打开对应手册或 `资料库/**/*.md` 链接页，优先以官方文档为准。
- 访问 paramiko 等第三方库内部属性/方法（存根未导出、Pylance 报 `reportAttributeAccessIssue`）时，必须用 `cast(Any, ...)` 或 `#
  type: ignore[attr-defined]` 并注释原因；禁止留红线，禁止全局关类型检查。细则见 `docs/conventions.md`「访问第三方库内部属性」。
- **basic profile 已冻结**（见 `docs/profiles.md`），禁止再向 basic 命令表增加告警/堆叠/环境等项。
- **不引入 Netmiko**；会话层保持自研 Paramiko 客户端。
- **不引入 ntc-templates**；basic / standard / deep 解析均自研。三厂商（含 DPtech）输出差异大，该库覆盖不了本机机型。

## Tech Preferences

- 本机脚本优先 Python 3.11+；SSH 使用 **paramiko**（当前 pin `>=3.5,<4`）。
- 定时任务使用 Windows 任务计划程序。
- 配置与规则尽量外置，避免硬编码。

## Development Approach

- 阶段 1 采用「最小可验证单元」：先选一台设备打通完整公共框架（连接、采集、落盘、基础解析），验证通过后再扩展同厂商，最后引入新厂商。
- 禁止一上来就写全量多厂商大脚本。
- basic 冻结后：standard 先实机点名验证命令，再写 `profiles/standard.py` 与对应 parser。

## Session Start

默认以本文件为准，**不要每个会话都读齐全部领域文档和 22 台 inventory**。

按任务再读：

| 任务 | 再读 |
| --- | --- |
| **审计 / 架构设计 / 后续规划**（可不改代码） | `PROGRESS.md` + 话题相关 `docs/*.md`；遵守 `.cursor/rules/08-planning-audit.mdc` |
| 判断当前阶段 / 下一步 | `PROGRESS.md` |
| 改 parser / profile / 命令边界 | `docs/profiles.md`、`docs/conventions.md`、对应 fixtures |
| 改日报 / 风险 / 登记表 | `docs/reporting.md`、`docs/conventions.md` |
| 改 SSH / 主机密钥 / 算法 | `docs/conventions.md`、`docs/ops-ssh-hostkeys.md` |
| 新增或修改设备 | `docs/device-inventory.json`、`docs/conventions.md` |
| 改架构或阶段目标 | `PROJECT.md`、`PROGRESS.md` |
