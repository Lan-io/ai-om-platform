# AGENTS.md — AI-OM-Platform

## Project

多厂商网络设备 AI 自动化运维平台。
覆盖设备只读巡检、配置分析、故障检测与指导、配置备份、自动报告及本地驾驶舱工作台。当前处于 Phase 6（系统硬化、稳定性与交付），历史阶段决议已归档，详见 `PROGRESS.md`。拓扑已移出当前范围。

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
  - `src/aion/cockpit/`：驾驶舱只读索引、Read Model 与查询
  - `src/aion/demo/`：云端演示用的脱敏数据集生成（只读源数据，输出新数据根）与演示门禁服务
  - `deploy/cloud-demo/`：云端演示的 nginx / systemd / fail2ban 模板（不含任何密钥或门禁码）
  - `deploy/aiom/`：采集 VM（aiom）的日批注册与驾驶舱 443（nginx + 门禁）模板（不含任何密钥或门禁码）
  - `scripts/`：CLI 入口、调度包装、独立工具
  - `tests/`：测试与设备输出 fixtures
- **默认部署**：单台 Windows 采集机一体运行（采集 + 文件真源 + 驾驶舱只读索引 + 驾驶舱 Web）。
  现行生产机是 aiom（Windows Server 2022 虚拟机，唯一采集机；旧机 gw 日批停用、留作回退），见 `docs/ops-migrate-gw-to-vm.md`。
  不另设独立平台服务器，不以麒麟 VM 为现行方案。
  驾驶舱 Web 为离线只读工作台（Python stdlib HTTP + `frontend/dist`，无 Node / 无外网 / 无采集 / 无模型）。
  aiom 上以开机任务常驻：对外只有 nginx 443（TLS + 门禁码），门禁与只读 API 两个 Python 服务只绑 `127.0.0.1`。
  其它 Windows 本机手动启动只开 `127.0.0.1`，见 `docs/ops-windows-cockpit.md`。
  云端演示机只做脱敏演示（同一前端与服务，数据根换成 `build_demo_dataset.py` 的输出，同样 nginx 443 + 门禁，
  由开发机 `publish_demo.py` 发布），不是生产部署，见 `docs/ops-cloud-demo.md`。
- **数据流**：本机采集 → 本地 `raw/` + `data/` → 日报 / 登记表 → 驾驶舱只读索引。无「向平台推送 API」。
- **运行时原则**：日常定时巡检、日报、登记表由纯 Python 脚本执行（不调用模型）。模型仅用于开发、迭代脚本和复杂故障分析。
- **离线与断网约束**：采集机不在办公网时不要采集。补采与异常恢复顺序以 `PROGRESS.md` 及对应日程说明为准。工作约定以本文件为准，不要再建已删除的规则目录。

## Source of Truth

代码是实现真相。文档冲突时先识别并报告，不要自行选边改代码。任务规格以 Linear 为准，不以 Notion 为准。

| 问题 | 读哪里 |
| --- | --- |
| 项目目标与阶段摘要 | `PROJECT.md` |
| 当前阶段、活跃票、生产禁区、踩坑 | `PROGRESS.md`（状态看板，短） |
| 某张已完成票的完整历史 | `CHANGELOG.md` 对应条目、PR 描述、`docs/archive/progress-*.md` |
| 目录、CLI、依赖、类型、ignore | `docs/conventions.md` |
| Profile 命令边界与成功标准 | `docs/profiles.md` |
| 日报与风险规则 | `docs/reporting.md` |
| 设备清单 | `docs/device-inventory.json` |
| SSH 主机密钥 / legacy | `docs/ops-ssh-hostkeys.md` |
| 生产机 aiom（采集 + 驾驶舱 443） | `docs/ops-migrate-gw-to-vm.md` |
| 驾驶舱本机启动 / 云端脱敏演示 | `docs/ops-windows-cockpit.md` / `docs/ops-cloud-demo.md` |
| 当前活跃任务 | `PROGRESS.md` §1；票据状态以 Linear 为准 |

不要把上述文档中的摘要扩展成新规则，也不要把命令表、进度、阈值数字复制进本文件。

## Hard Rules

- 只使用只读账号，禁止任何写操作（配置修改、save 等）；不得为测试向设备下发配置命令。
  代码侧护栏是 `tests/test_readonly_commands.py`：采集表、series 命令、探测脚本和 SSH 会话会发出的每条命令，
  只能是厂商只读动词（Huawei / H3C `display`、DPtech `show`）开头的单行，外加两条会话级分页命令。
  新增厂商、动词或分页命令，必须先有意识地改这个测试，不得为了让命令通过而放宽它。
- 设备列表必须从 docs/device-inventory.json 读取，禁止猜测或硬编码。
- 厂商差异通过 vendor 字段 + 解析策略处理，禁止写死单一厂商逻辑。
- 所有采集结果必须同时保存：原始输出（raw/）+ 结构化 JSON（data/）。
- 目录结构必须严格遵循 docs/conventions.md（日期优先 + 设备 id），禁止自行发明其他组织方式。
- **任务交接与文档同步**：每个改动仓库的任务在提交 PR 前，必须按下文「文档同步与写入预算」更新 `PROGRESS.md` 与 `CHANGELOG.md`（技术英文，写明票号与改动边界）。未登记不得结项。
- 不提交 raw/、data/、logs/、temp/、backups/、reports/ 下的运行时数据。
- 脚本必须模块化，可独立命令行运行，返回明确成功/失败状态。
- `资料库/` 默认不参与索引；编写采集与解析时可 `@` 打开对应手册或 `资料库/**/*.md` 链接页，优先以官方文档为准。
- 访问 paramiko 等第三方库内部属性/方法（存根未导出、Pylance 报 `reportAttributeAccessIssue`）时，必须用 `cast(Any, ...)` 或 `#
  type: ignore[attr-defined]` 并注释原因；禁止留红线，禁止全局关类型检查。细则见 `docs/conventions.md`「访问第三方库内部属性」。
- **basic profile 已冻结**（见 `docs/profiles.md`），禁止再向 basic 命令表增加告警/堆叠/环境等项。
- **禁止绕过主机密钥校验**。
- **云端演示安全红线**（原在 `PROGRESS.md` §3，2026-12-05 移入）：
  - 云端演示只发布 `build_demo_dataset.py` 的输出（泄漏扫描通过）；绝不发布仓库设备清单、`config/`、SSH 密钥或原始数据。服务仍只绑 `127.0.0.1`，由反向代理对外。
  - 云端演示始终在 LAN-156 门禁之后；不得直接暴露 `:8766` / `:8767`，不得把门禁码写进文件。
- **未经用户明确要求不要跑 `--all` 或扩大并发**。
- **不得新增 pandas、matplotlib、playwright、weasyprint 等依赖**。
- **不引入 Netmiko**；会话层保持自研 Paramiko 客户端。
- **不引入 ntc-templates**；basic / standard / deep 解析均自研。该库有一部分 Huawei VRP / H3C Comware 模板（如 `display interface brief`），
  但没有 DPtech 模板，standard 用到的电源、风扇、告警、日志缓冲等命令也没有模板；只用一部分就得维护两套解析，本机机型输出仍要自己核对。

## Tech Preferences

- 本机脚本优先 Python 3.11+；SSH 使用 **paramiko**（当前 pin `>=3.5,<4`）。
- `socket` / `paramiko.Channel` I/O 用 bytes；发送前对 `str` 显式 encode，避免 bytes/str 混用。
- 定时任务使用 Windows 任务计划程序。
- 配置与规则尽量外置，避免硬编码。

## Development Approach

- 阶段 1 采用「最小可验证单元」：先选一台设备打通完整公共框架（连接、采集、落盘、基础解析），验证通过后再扩展同厂商，最后引入新厂商。
- 禁止一上来就写全量多厂商大脚本。
- basic 冻结后：standard 先实机点名验证命令，再写 `profiles/standard.py` 与对应 parser。
- **任务交接闭环**（提交 PR 前）：(1) 相关/全量测试 100% 通过，pyright 0 errors；(2) 写清楚的 Git Commit；
  (3) 按「文档同步与写入预算」更新文档；(4) 必要时同步 Linear 票据状态。

## Commands

在仓库根目录、使用仓库 `.venv`（与 CI 一致，见 `.github/workflows/ci.yml`）：

- 测试：`.venv/Scripts/python.exe -m pytest tests`（改单模块时可先跑对应测试文件）
- 类型检查：`.venv/Scripts/python.exe -m pyright src scripts tests`
- Markdown：`.venv/Scripts/python.exe scripts/lint_markdown.py`（CI 阻断；不限行长，标题和列表前后留空行）
- 只用 `.venv/Scripts/python.exe`，不用裸 `python` / `pip`（本机系统 Python 版本不是 3.11）。
- macOS / Linux 开发机的解释器是 `.venv/bin/python`；Windows 专属测试（kernel32 锁、PowerShell 包装脚本）在那里自动跳过，全量由 CI（windows-latest）覆盖。
- 独立 worktree 没有 `.venv`：用主目录的解释器，pyright 加
  `--pythonpath <主目录>/.venv/Scripts/python.exe`；不要在 worktree 里另建 venv 或链接。
- `scripts/*.ps1` 按任务计划程序的方式验证：`powershell.exe -NoProfile -ExecutionPolicy Bypass -File ...`（5.1）。
- 文本编码规则见 `docs/conventions.md`「文本 I/O 与 Windows 编码」。

## 文档同步与写入预算

目的：让每个会话读得少、又不丢关键记忆。各工具（Claude / Grok 等）共用此规则。

- **`PROGRESS.md` 是状态看板，不是日志**，总长 ≤ 150 行。只写：活跃票、近期完成索引、生产禁区、踩坑、待办。
  - 进行中的票：§1 写 ≤ 5 行（目标、边界、下一步）。
  - 合并后：从 §1 移除，在 §2 表格加**一行**（票号、main commit、PR、一句话）。
  - 新的长期踩坑：§4 加**一行**；新的生产禁区或待决事项：§3 / §5 各一行。
  - 测试数、哈希、回放细节、评审轮次**不写进 PROGRESS.md**，写进 CHANGELOG 条目或 PR 描述。
  - 超出预算时：把 §2 最旧的行与过时内容原文移入 `docs/archive/progress-phase<N>.md`。
- **`CHANGELOG.md`**：每张票一条，放在 `[Unreleased]` 顶部，≤ 15 行（Added / Changed / Fixed 要点、边界、验证结果一行）。
  - 编辑时**只读文件开头约 80 行**找插入点，不要整文件读取。
- 默认不读：`docs/archive/`、`temp/`、`资料库/`、`CHANGELOG.md` 全文。需要某票历史时再按票号搜索。

## 多 Agent 协作

本仓库同时被多个 Agent 使用。动手前先 `git status` 与 `git worktree list`：

- 主目录有其它 Agent 的未提交改动或其它票正在进行时，在**独立 git worktree / 分支**里工作，不要切换主目录分支、不要改动别人正在改的文件。
- 文档整理类改动（`PROGRESS.md` / `CHANGELOG.md` 重排）应避开正在进行的票，在其合并后再 rebase 落地。
- PR 门禁只有 CI（`ci.yml`：pytest + pyright），没有自动审查机器人。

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
- 风险等级、健康设备率与设备分以 `docs/reporting.md` 为准。不得擅自改变 P0–P3 语义。不得恢复 `active_count > 0 → P1`。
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
3. **规划禁令**：上文 Hard Rules 同样约束建议本身（不建议运行时调用模型、未经要求的 `--all` / 批量真机 / 扩大并发、被禁依赖）。
4. **领域对齐**：采集/parser/profile → `docs/profiles.md`；日报/登记/风险 → `docs/reporting.md`；目录/CLI/ignore → `docs/conventions.md`。
5. **可落地性**：规划代码变更时，说明 fixtures/回归测试范围（见本文件 `Testing & QA`）；涉及 SSH/采集时再对齐相关规范。
6. **不复制事实源**：不要把 docs 摘要扩写成新规则；细节留在 `docs/`。
