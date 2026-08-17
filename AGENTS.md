# AGENTS.md — AI-OM-Platform

## Project

多厂商网络设备 AI 自动化运维平台。  
只读巡检、配置分析、故障检测与指导、配置备份、拓扑生成、自动报告，后期支持领导驾驶舱。

当前厂商：Huawei、H3C、DPtech（保持可扩展）。

## Architecture

- **本机（Windows）**：采集执行端。负责 SSH 只读登录、数据采集、本地解析、调用外部 AI、定时任务、文件存储。通过 API 向平台推送结果。
- **平台（后期虚拟机，Linux/麒麟）**：展示与服务端。负责接收 API 数据、存储、看板展示。

数据流：本机采集 → API 推送结构化结果 → 平台存储 → 看板展示。

**重要**：日常定时巡检由纯 Python 脚本执行（不调用模型）。模型仅用于开发、迭代脚本和复杂故障分析。

## Key Files（每次新会话必须先读）

- AGENTS.md（本文件）
- PROJECT.md
- PROGRESS.md
- docs/device-inventory.json
- docs/conventions.md
- docs/profiles.md（profile 命令边界与成功标准，单一事实源）

## Hard Rules

- 只使用只读账号，禁止任何写操作（配置修改、save 等）。
- 设备列表必须从 docs/device-inventory.json 读取，禁止猜测或硬编码。
- 厂商差异通过 vendor 字段 + 解析策略处理，禁止写死单一厂商逻辑。
- 所有采集结果必须同时保存：原始输出（raw/）+ 结构化 JSON（data/）。
- 目录结构必须严格遵循 docs/conventions.md（日期优先 + 设备 id），禁止自行发明其他组织方式。
- 重要进度与决策变更必须同步更新 PROGRESS.md 和 CHANGELOG.md。
- 不提交 raw/、data/、logs/、temp/、backups/ 下的运行时数据。
- 脚本必须模块化，可独立命令行运行，返回明确成功/失败状态。
- 资料库/ 目录下存放了部分厂商官方手册和文档链接，编写采集与解析逻辑时可随时查阅参考，优先以官方文档为准。
- 访问 paramiko 等第三方库内部属性/方法（存根未导出、Pylance 报 `reportAttributeAccessIssue`）时，必须用 `cast(Any, ...)` 或 `# type: ignore[attr-defined]` 并注释原因；禁止留红线，禁止全局关类型检查。细则见 `docs/conventions.md`「访问第三方库内部属性」。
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

1. 读取本文件、PROJECT.md、PROGRESS.md、docs/device-inventory.json、docs/profiles.md
2. 确认当前阶段
3. 再开始任务
