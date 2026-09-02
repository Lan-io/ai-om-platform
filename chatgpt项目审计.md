---
document: chatgpt-project-audit
project: ai-om-platform
repository: https://github.com/lan-io/ai-om-platform
scope: 约束文件、ignore 编排、Cursor Rules 分层、AGENTS.md 与 docs 事实源关系
note: 格式整理版；保留原审计结论，不含代码审计
---

# ChatGPT 项目审计 — AI-OM-Platform

## 审计范围

已审阅仓库 [`lan-io/ai-om-platform`](https://github.com/lan-io/ai-om-platform)，基于项目实际结构给出规范分层建议（非通用 Cursor 模板套用）。

审阅对象：

- `AGENTS.md`
- `PROJECT.md`
- `PROGRESS.md`
- `docs/conventions.md`
- `docs/profiles.md`
- `docs/reporting.md`
- `.cursorignore`
- `.cursorindexingignore`
- `requirements.txt`
- `pyrightconfig.json`
- `src/`、`scripts/`、`tests/` 实际结构
- basic / standard、Huawei / H3C / DPtech LSW / ADX 实现与测试组织

## 现状判断

项目已具备较成熟的**项目级 AI 协作规范雏形**。`AGENTS.md`、`docs/conventions.md`、`docs/profiles.md`、`docs/reporting.md` 并非普通 README，而是对 AI 的工程行为约束；`AGENTS.md` 要求新会话读取这些文件。

## 核心结论（与上次审计的差异）

> **不要把现有约定全部搬进 Cursor Rules。**
>
> 应做「规范分层」：GitHub 中的项目事实源继续存在；Cursor Rules 仅承担「AI 应如何工作」。

复制 `docs/conventions.md` 全文到 Cursor Rule 不健康；Rule 应指向事实源，而非复制事实源。

# 1. 规范分层总览

```text
                    AI-OM-Platform
                           │
             ┌─────────────┴─────────────┐
             │                           │
       项目事实 / Source of Truth       AI行为规范
             │                           │
      ┌──────┼────────┐             ┌────┴─────┐
      │      │        │             │          │
 PROJECT   conventions profiles   AGENTS    Cursor Rules
      │      │        │             │          │
      │      │        │             │          │
      └──────┴────────┴─────────────┴──────────┘
```

| 内容                   | 最终放哪里                         |
| -------------------- | ----------------------------- |
| 用户必须中文               | Cursor Global Rule            |
| 通用 AI 编程习惯           | Cursor Global Rule            |
| 项目是什么                | `AGENTS.md` / `PROJECT.md`    |
| 当前项目架构               | `AGENTS.md`                   |
| 目录约定                 | `docs/conventions.md`         |
| Profile 命令真相         | `docs/profiles.md`            |
| 日报规则                 | `docs/reporting.md`           |
| 当前阶段/进度              | `PROGRESS.md`                 |
| AI 修改项目的行为           | Cursor Project Rules / AGENTS |
| 网络自动化安全边界            | Project Rule                  |
| Python/Paramiko 特殊规范 | Project Rule                  |
| 测试规范                 | Project Rule                  |
| 日报开发流程               | 专用 Rule / Skill               |
| Git 危险操作             | Project Rule + Hook/权限        |
| 强制执行的检查              | Hook / CI                     |

**尤其不要把 `PROGRESS.md` 这种动态状态文件复制到 Rule。**

动态状态文件（如 `PROGRESS.md`）复制进 Rule 会形成与 Git 并行的第二套状态，易过期。

---

# 2. `AGENTS.md` 作为 Cursor 项目级入口

```text
AGENTS.md
```

- 项目目标
- Windows 本机采集端 / Linux 平台端架构
- 日常巡检不调用模型
- 必须读取的项目文件
- 只读账号
- inventory 是唯一设备数据源
- raw/data 双保存
- 日期 + device-id 目录
- basic 冻结
- 不引入 Netmiko
- 不引入 ntc-templates
- Paramiko 3.x
- 开发顺序
- Session Start

上述内容为 **Agent 工作契约**，非普通说明文档。

**保留 `AGENTS.md`**，并做精简重构。

---

# 3. 多事实源问题与 Source of Truth 层级

多文档重复示例：

```text
AGENTS.md
    ↓
说 basic 已冻结
PROJECT.md
    ↓
也说 basic 已冻结
docs/conventions.md
    ↓
也说 basic 已冻结
docs/profiles.md
    ↓
又说 basic 已冻结
PROGRESS.md
    ↓
又说 basic 已冻结
```

当前项目规模可控，尚未暴露冲突。

但以后 Cursor、Grok Build、人工修改同时参与以后，很容易出现：

```text
A.md：
basic 已冻结
B.md：
basic 可以增加一个命令
C.md：
standard 已支持某设备
D.md：
standard 尚未支持某设备
```

冲突时的典型 Agent 行为：

> Agent 在冲突文档间自行推断，产生错误结论。

建议正式建立：

## Source of Truth Hierarchy

```text
代码
 ↓
特定领域单一事实源
 ↓
AGENTS.md
 ↓
PROJECT.md
 ↓
PROGRESS.md
```

### Profile

唯一事实源：

```text
docs/profiles.md
```

`PROJECT.md` 只做摘要。

### 日报

唯一事实源：

```text
docs/reporting.md
```

`PROJECT.md` 只描述存在日报模块。

### 编码规范

唯一事实源：

```text
docs/conventions.md
```

### 当前阶段

唯一事实源：

```text
PROGRESS.md
```

文档体系已隐含此设计，需正式化。

---

# 4. Cursor Global Rules（3 条）

**是。** Global Rules 仅 3 条。

---

## Global Rule 1：`language-and-communication`

现有 Global Rule 基础：

```text
必须中文。
```

建议扩充为：

---

description: "Global language and communication preferences"

alwaysApply: true

---

# Language and Communication

- 始终使用中文回复。
- 技术术语、API 名称、库名称、命令、代码、配置项保留原始英文。
- 解释技术问题时优先给出结论，再说明原因。
- 不要为了显得完整而重复用户已经明确知道的信息。
- 当存在不确定性时明确说明，不要把推测表述为事实。

---

# 5. Global Rule 2：`engineering-behavior`

建议新增此 Global Rule。

---

description: "General engineering behavior for AI-assisted development"

alwaysApply: true

---

# Engineering Behavior

## Understand Before Modifying

- 修改代码前先理解相关模块、调用关系和现有实现。
- 优先复用现有架构、工具函数、数据模型和代码模式。
- 不要为了完成局部需求而重构无关代码。
- 不要凭空假设不存在的 API、依赖、文件或配置。

## Scope Control

- 严格控制修改范围。
- 用户要求局部修改时，不要顺手进行大规模重构。
- 如果发现与当前任务无关的问题，可以指出，但不要擅自修改。

## Plan Before Large Changes

对于涉及多个文件、架构变化或行为变化的任务：

1. 先分析现状。

2. 明确影响范围。

3. 给出实施计划。

4. 用户确认或任务明确后再实施。

简单的局部修改不需要强制进入复杂规划流程。

## Verification

完成代码修改后：

- 检查修改后的代码。
- 检查 Git diff。
- 尽可能运行与修改相关的测试或静态检查。
- 不要声称执行了实际上没有执行的测试。
- 如果测试无法运行，明确说明原因。

## Existing Project Conventions

- 优先遵循项目已有的 AGENTS.md、项目 Rules 和领域文档。
- 不要用通用最佳实践覆盖项目已经明确确定的工程决策。
- 如果发现项目文档之间存在冲突，先识别并指出冲突，不要自行选择一个版本。

这条是**通用 AI 行为**，所以放 Global。

---

# 6. Global Rule 3：`git-safety`

建议独立为 Global Rule 3。

---

description: "Safe Git behavior for AI-assisted development"

alwaysApply: true

---

# Git Safety

- 修改代码前先了解当前工作区状态。
- 不得擅自执行会丢失用户修改的操作。
- 禁止未经明确授权执行：

  * git reset --hard

  * git clean -fd

  * 删除用户未提交的修改

  * 强制覆盖已有分支历史

  * git push --force

- 不修改历史提交，除非用户明确要求。
- 完成任务后优先检查 git status 和 git diff。
- 不要提交、推送或合并代码，除非用户明确要求。
- 不要为了“让工作区干净”而删除用户已有修改。

---

# 7. Global Rules 汇总

```text
Cursor Global Rules
│
├── 01-language-and-communication
├── 02-engineering-behavior
└── 03-git-safety
```

**不要把网络自动化规则放进去。**

网络自动化规则不应放入 Global Rule，否则非网络项目也会加载，例如：

> “设备列表必须从 docs/device-inventory.json 读取。”


---

# 8. Cursor Project Rules 结构

我```text
.cursor/
└── rules/
    ├── 01-project-context.mdc
    ├── 02-architecture.mdc
    ├── 03-network-automation.mdc
    ├── 04-python-paramiko.mdc
    ├── 05-testing.mdc
    ├── 06-data-and-output.mdc
    └── 07-reporting.mdc
```

**禁止**将 `docs/*.md` 全文复制进 Project Rules。

---

# 9. `01-project-context.mdc`

职责：

> “这是一个什么项目，以及遇到事实问题去哪里找。”

---

description: "AI-OM-Platform project context and source-of-truth map"

alwaysApply: true

---

# AI-OM-Platform Project Context

这是一个多厂商网络设备自动化运维平台。

当前支持：

- Huawei
- H3C
- DPtech

设备类型包括：

- switch
- firewall
- loadbalancer
- wlc

## Runtime Architecture

本机 Windows 环境负责：

- SSH 连接
- 网络设备数据采集
- 本地解析
- 文件落盘
- 定时任务
- 外部 AI 调用

后期平台负责：

- API 接收
- 数据存储
- Web 看板

日常定时巡检和日报生成必须保持为纯 Python 运行流程，不依赖模型实时调用。

## Source of Truth

遇到以下问题时必须优先读取对应文件：

- 项目目标与总体架构：`PROJECT.md`
- 当前阶段、已完成工作和历史决策：`PROGRESS.md`
- 编码、目录、CLI、依赖等约定：`docs/conventions.md`
- Profile 命令边界与成功标准：`docs/profiles.md`
- 日报和风险规则：`docs/reporting.md`
- 设备清单：`docs/device-inventory.json`

不要将这些文档中的摘要自行扩展为新的项目规则。

如果代码与文档不一致：

1. 识别冲突。

2. 检查是否存在更新的决策记录。

3. 不要静默修改代码以迎合猜测。

4. 必要时向用户报告冲突。

**“不要把我这个 Rule 当数据库，我只是告诉你数据库在哪里。”**

---

# 10. `02-architecture.mdc`（架构边界）

---

description: "AI-OM-Platform architecture and modification boundaries"

alwaysApply: true

---

# Architecture Rules

## Layering

保持以下职责边界：

- `src/aion/ssh/`：SSH 会话层
- `src/aion/profiles/`：采集 Profile 定义
- `src/aion/parsers/`：厂商/设备输出解析
- `src/aion/analysis/`：数据分析与风险计算
- `src/aion/report/`：报告渲染
- `src/aion/registration/`：设备登记表生成
- `scripts/`：命令行入口、调度包装和独立工具
- `tests/`：自动化测试与设备输出 fixtures

不要将厂商特有逻辑散落到公共业务层。

## Vendor Handling

厂商差异通过 vendor / device_type 和对应 parser/profile 处理。

禁止：

- 按 hostname 写死逻辑
- 按管理 IP 写死逻辑
- 为单台设备建立特殊分支来绕过通用架构

## Runtime Boundary

日常自动化运行流程不得依赖 AI 模型实时调用。

模型可以用于：

- 开发
- 代码生成
- 代码审查
- 复杂故障分析

但不得成为每日巡检、日报生成等无人值守运行链路的必要依赖。

---

# 11. `03-network-automation.mdc`（网络自动化安全）

---

description: "Network automation safety and device interaction rules"

globs:

- "src/aion/**/*.py"
- "scripts/**/*.py"
- "tests/**/*.py"

  alwaysApply: false

---

# Network Automation Rules

## Read-Only Principle

网络设备操作默认必须保持只读。

- 只使用只读账号。
- 禁止配置修改。
- 禁止 save / write memory 等写操作。
- 不得为了测试方便向设备发送配置命令。

## Inventory

设备列表唯一真实来源：

`docs/device-inventory.json`

禁止：

- 猜测设备
- 在代码中硬编码设备列表
- 使用 hostname/IP 替代 inventory 中的 device id

新增设备必须遵循现有 inventory schema。

## SSH

SSH 会话层使用项目现有的自研 Paramiko 实现：

`src/aion/ssh/`

禁止引入 Netmiko。

禁止因为某个设备连接问题而绕过现有 host key 校验机制。

## Vendor Separation

当前厂商：

- Huawei
- H3C
- DPtech

厂商命令和输出格式必须通过对应 profile/parser 处理。

不要将某一厂商的命令假设为其他厂商通用命令。

## Collection

采集必须：

- 支持超时和异常处理
- 正确处理分页
- 保留明确成功/失败状态
- 保留原始输出和结构化解析结果
- 遵循当前 Profile 定义

Profile 命令边界以 `docs/profiles.md` 为唯一事实源。

## Safety

涉及真实网络设备时：

- 优先使用单设备验证。
- 验证通过后再扩大范围。
- 不要未经用户明确要求执行批量设备操作。
- 不要擅自扩大并发。
- 不要绕过失败设备的错误状态。

---

# 12. `04-python-paramiko.mdc`（Python/Paramiko）

基于项目实际 Paramiko/类型检查问题设计，非通用模板。

`docs/conventions.md` 对 Paramiko 已有详细规定，包括：

- bytes/str 边界
- `_preferred_kex`
- `_preferred_keys`
- `_send_message`
- `_client_handler_table`
- `_get_key_type_and_bits`
- `_finalize_pubkey_algorithm`
- `_get_session_blob`
- `cast(Any)`
- `type: ignore[attr-defined]`
- 禁止全局关闭类型检查

详细内容保留在 conventions；Rule 中仅浓缩要点。

---

description: "Python, Paramiko and type-checking conventions"

globs:

- "src/**/*.py"
- "scripts/**/*.py"
- "tests/**/*.py"

  alwaysApply: false

---

# Python / Paramiko Rules

- Python runtime target is 3.11+.
- Paramiko must remain within the currently pinned 3.x range defined by `requirements.txt`.
- Do not upgrade Paramiko major version without an explicit architecture/compatibility decision.
- Do not introduce Netmiko.
- Do not introduce ntc-templates.

## Network I/O

- `socket` / `paramiko.Channel` I/O uses bytes.
- Explicitly encode `str` before sending when required.
- Avoid accidental bytes/str mixing.

## Third-party Internal APIs

If accessing Paramiko or another third-party library's internal/private API is unavoidable:

- keep the access local;
- use `cast(Any, ...)` or a local `# type: ignore[attr-defined]`;
- add a comment explaining why the private API is required;
- do not globally disable type checking.

Do not modify `pyrightconfig.json` merely to hide a local type error.

## Type Checking

- Follow the repository root `pyrightconfig.json`.
- Keep type-checking workarounds local.
- Do not disable type checking globally to silence a specific dependency issue.

For detailed historical rationale and examples, read:

`docs/conventions.md`

这就是**Rule 和原始规范文档之间正确的关系**。

Rule：

> “你必须这么做。”

conventions：

> “为什么这么做，以及详细怎么做。”

---

# 13. `05-testing.mdc`（测试）

项目已有较多测试与 fixtures；测试为必检项，非可选装饰。

---

description: "AI-OM-Platform testing conventions"

globs:

- "src/**/*.py"
- "scripts/**/*.py"
- "tests/**/*.py"

  alwaysApply: false

---

# Testing Rules

- 修改已有行为时，优先检查相关测试是否已经覆盖。
- 修复 bug 时，应优先增加能够复现问题的测试。
- 新增 parser 时，应优先使用现有 fixtures 模式进行验证。
- 不要修改测试以简单迎合错误实现。
- 不要删除已有测试来解决失败。
- 不要伪造设备输出。
- 对厂商 parser 的修改应检查对应 vendor fixture 和 regression tests。

## Regression

修改以下区域时，应主动检查相关回归范围：

- `src/aion/ssh/` → SSH client tests
- `src/aion/profiles/` → profile / collection tests
- `src/aion/parsers/` → 对应 vendor fixtures/tests
- `src/aion/analysis/` → analysis / report tests
- `src/aion/report/` → daily report tests
- `src/aion/registration/` → registration tests

测试命令和项目实际运行方式以仓库现有配置为准，不要凭空创建新的测试框架。

---

# 14. `06-data-and-output.mdc`（数据与产物）


`docs/conventions.md` 已定义：

```text
raw/
data/
reports/
backups/
logs/
temp/
```

定义得很清楚。

---

description: "AI-OM-Platform data and artifact handling"

globs:

- "src/**/*.py"
- "scripts/**/*.py"
- "tests/**/*.py"

  alwaysApply: false

---

# Data and Artifact Rules

- 遵循 `docs/conventions.md` 定义的目录结构。
- 不得自行发明新的运行时数据目录组织方式。
- 日期目录使用项目规定的日期优先结构。
- 设备目录使用 device id，不使用管理 IP 或 hostname。
- 采集结果必须同时考虑 raw 原始输出与 data 结构化结果。
- 不要将运行时数据提交到 Git。

以下目录默认视为运行时数据：

- `raw/`
- `data/`
- `logs/`
- `temp/`
- `backups/`
- `reports/`

修改这些目录相关逻辑时，优先阅读：

`docs/conventions.md`

---

# 15. `07-reporting.mdc`（日报）

项目日报链路：

```text
data
 ↓
load_day
 ↓
analyze_day
 ↓
analysis.json
 ↓
Jinja2
 ↓
daily_inspection.html
```

日报运行时**不得调用模型**（见 `docs/reporting.md`、`PROGRESS.md`）。

---

description: "Daily inspection reporting rules"

globs:

- "src/aion/analysis/**/*.py"
- "src/aion/report/**/*.py"
- "scripts/generate_daily_report.py"
- "tests/test_daily_report.py"

  alwaysApply: false

---

# Reporting Rules

- 日报运行时不得调用 AI 模型。
- 日报不得执行设备采集。
- 日报只分析已经落盘的数据。
- 正式交付为：

  * `reports/YYYY-MM-DD/analysis.json`

  * `reports/YYYY-MM-DD/daily_inspection.html`

- `daily_inspection.md` 是调试副本，不是唯一正式交付。
- 风险等级和健康分必须遵循 `docs/reporting.md`。
- 不得擅自改变 P0–P3 风险语义。
- 不得恢复已经明确废弃的 `active_count > 0 → P1` 简化规则。
- 计划内 shutdown、空光模块、接入半双工等过滤规则必须保持现有定义。
- 风险建议必须遵循当前报告规范，并保留主机名和管理地址等必要上下文。
- 报告生成不得新增 pandas、matplotlib、playwright、weasyprint 等未批准依赖。
- 修改日报规则前必须先阅读 `docs/reporting.md`。

日报为业务规则最密集模块之一。

---

# 16. 推荐 Cursor 项目目录结构

```text
ai-om-platform/
│
├── AGENTS.md
│
├── PROJECT.md
├── PROGRESS.md
│
├── .cursorignore
├── .cursorindexingignore
│
├── .cursor/
│   └── rules/
│       ├── 01-project-context.mdc
│       ├── 02-architecture.mdc
│       ├── 03-network-automation.mdc
│       ├── 04-python-paramiko.mdc
│       ├── 05-testing.mdc
│       ├── 06-data-and-output.mdc
│       └── 07-reporting.mdc
│
├── docs/
│   ├── conventions.md
│   ├── profiles.md
│   ├── reporting.md
│   └── ...
│
├── src/
├── scripts/
└── tests/
```

---

# 17. `AGENTS.md` 处理建议

**保留并精简。**

当前问题：

> **它同时承担了项目介绍、规则、技术决策、详细实现规范、Session Start 五种职责。**

以后再长下去就会开始膨胀。

建议将：

```text
AGENTS.md
```

变成一个**AI 项目入口 + 总原则文件**。

```text
1. 项目是什么
2. 架构是什么
3. 最重要的硬规则
4. Source of Truth
5. Agent 启动时需要知道什么
```

```text
docs/conventions.md
docs/profiles.md
docs/reporting.md
.cursor/rules/*.mdc
```

---

# 18. `AGENTS.md` Key Files 读取策略

当前写法：

> 每次新会话必须先读 AGENTS.md、PROJECT.md、PROGRESS.md、device-inventory、conventions、profiles。

对 Grok Build 合理。

在 Cursor Agent 中，**不应强制每次完整读取六个文件**。

原因很简单：

```text
每次修一个 typo
↓
读取 PROGRESS
↓
读取 22 台设备 inventory
↓
读取 conventions
↓
读取 profiles
↓
读取……
```

上下文白烧。

项目复杂度已上升，建议改为按需读取：

```text
Always:
AGENTS.md
PROJECT.md / project context
按任务读取：
PROGRESS.md
device-inventory.json
conventions.md
profiles.md
reporting.md
```

```text
修改 parser
→ conventions + profiles
修改日报
→ reporting + conventions
修改设备连接
→ conventions + ops-ssh-hostkeys
修改项目架构
→ PROJECT + PROGRESS
新增设备
→ device-inventory + conventions
```

---

# 19. `.cursorindexingignore` 与资料库矛盾

```text
raw/
data/
logs/
temp/
backups/
reports/
资料库/
```

```text
*.pdf
*.xlsx
*.html
```

全部不参与 Cursor indexing。

这个思路总体正确。

## `资料库/` 不应该永远完全从 AI 能力里消失

资料库包含：

- DPtech 官方手册
- Huawei 文档
- 设备配置资料

而 `AGENTS.md` 又明确说资料库可以作为采集和解析开发的参考。

所以现在实际上存在一个设计矛盾：

```text
AGENTS：
资料库可以作为参考
.cursorindexingignore：
资料库全部不参与索引
```

这不是安全问题，而是**AI 可用性问题**。

### 保持大型 PDF 不参与默认索引

合理。

但是未来如果 Cursor 的 MCP / 手工 `@` / 文档检索能够按需读取这些资料，就应该保持：

```text
默认不索引
        ↓
任务需要时
        ↓
主动读取对应手册
```

避免默认索引大型手册污染上下文。

---

# 20. `.cursorignore` 审查建议

当前 `.cursorignore` 内容：

```text
.venv/
venv/
__pycache__/
*.pyc
.git/
```

而 `.cursorindexingignore` 已经比它严格很多。

这两个文件的意义不同，所以**不要简单复制成一样**。

当前分层设计：

```text
.cursorignore
→ 永远不应该给 AI
.cursorindexingignore
→ 不参与默认索引，但需要时可以主动读取
```

如果未来 `data/`、`raw/`、`reports/` 里面出现真实生产数据，我会建议重新审查 `.cursorignore`，特别是：

```text
credentials
secrets
.env
*.key
*.pem
```

不要依赖 `.gitignore`。

---

# 21. `docs/profiles.md` 保留策略

应作为 AI-OM 项目核心**领域知识库**保留。

内容涵盖：

```text
basic
standard
deep
Huawei
H3C
DPtech LSW
DPtech ADX
命令
required/optional
成功标准
设备差异
probe 结果
禁止采集
实现历史
```

而且已经明确：

> `docs/profiles.md` 是单一事实源。

**不要把整个 profiles.md 搬进 Cursor Rule。**

```text
Rule：
“Profile 规则必须遵守 docs/profiles.md”
↓
Agent 需要修改 profile
↓
读取 docs/profiles.md
↓
读取对应 parser / fixtures
↓
修改代码
```

模式：**按需上下文**（Rule 指向 SSOT，修改时再读文档）。

---

# 22. `PROGRESS.md` 不迁入 Rule

`PROGRESS.md` 为动态工程状态，示例：

```text
阶段 3
P3T2 完成
P3T7.1 完成
02:30
03:30
04:00
04:15
```

它会不断变化。

```text
Rule ❌
PROGRESS.md ✅
```

Rule 只告诉 Agent：

> “做涉及当前阶段判断的任务时读取 PROGRESS.md。”

Rule 仅需上述指引。

---

# 23. AI Harness 雏形

```text
AGENTS.md
      ↓
PROJECT.md
      ↓
PROGRESS.md
      ↓
conventions.md
      ↓
profiles.md
      ↓
reporting.md
      ↓
tests / fixtures
      ↓
Git
```

计划引入：

```text
Cursor Rules
Skills
MCP
Hooks
```

就形成：

```text
                    AI Agent
                       │
          ┌────────────┼────────────┐
          ↓            ↓            ↓
       Context       Rules        Tools
          │            │            │
     docs/*.md      .mdc          MCP
     AGENTS         global        GitHub
     PROJECT        project       Grok
     PROGRESS                     ...
          │
          ↓
       Codebase
          │
          ↓
       Tests
          │
          ↓
       Hooks / CI
```

项目面向长期运行的网络自动化平台，适合 Harness 模式。

---

# 24. 约定文件迁移表

| 当前文件                       | 建议          | 原因                        |
| -------------------------- | ----------- | ------------------------- |
| `AGENTS.md`                | **保留 + 精简** | AI 总入口                    |
| `PROJECT.md`               | **保留**      | 项目事实                      |
| `PROGRESS.md`              | **保留**      | 动态项目状态                    |
| `docs/conventions.md`      | **保留**      | 详细工程规范                    |
| `docs/profiles.md`         | **保留**      | Profile 单一事实源             |
| `docs/reporting.md`        | **保留**      | 日报业务规则单一事实源               |
| `docs/ops-*.md`            | **保留**      | 运维操作说明                    |
| `docs/ops-ssh-hostkeys.md` | **保留**      | SSH 安全细节                  |
| `CHANGELOG.md`             | **保留**      | 历史决策                      |
| `.cursorignore`            | **保留并增强**   | AI 安全边界                   |
| `.cursorindexingignore`    | **保留**      | 控制索引                      |
| `.vscode/`                 | **逐步迁移**    | Cursor 基于 VS Code，很多设置可复用 |
| `.cursor/rules/`           | **新增**      | AI 行为规范                   |
| Skills                     | **后续新增**    | 特定任务流程                    |
| Hooks                      | **后续新增**    | 强制检查/安全                   |

---

# 25. Skills 创建时机

```text
Global Rules
\+
Project Rules
\+
AGENTS.md
```

把这三层跑稳定。

> “我每次让 AI 做日报都要重复解释这些东西。”

```text
reporting skill
```

> “执行日报相关开发流程”

Agent 按日报工作流执行。

```text
network-device skill
parser skill
security-review skill
release skill
```

---

# 26. 推荐 Agent 工作流

### 普通小修改

```text
Agent
 ↓
读取相关代码
 ↓
修改
 ↓
测试
 ↓
diff
```

### 中型功能

```text
Plan
 ↓
读取 AGENTS
 ↓
读取相关 Source of Truth
 ↓
制定方案
 ↓
实施
 ↓
测试
 ↓
diff
```

### 网络设备功能

```text
Plan
 ↓
读取 conventions
 ↓
读取 profiles
 ↓
读取对应 fixture
 ↓
确认 vendor/device_type
 ↓
单设备验证逻辑
 ↓
测试
 ↓
回归
```

### 日报功能

```text
Plan
 ↓
docs/reporting.md
 ↓
analysis
 ↓
renderer
 ↓
template
 ↓
tests/test_daily_report.py
 ↓
回归
```

### 危险操作

```text
Agent
 ↓
发现真实设备 / destructive operation
 ↓
停止自动执行
 ↓
人工确认
```

---

# 27. 生产运行时禁止 LLM 边界

`AGENTS.md` 规定：

> 日常定时巡检由纯 Python 脚本执行，不调用模型。

这个规则**一定保留**。

生产环境目标：

```text
无人 AI 干预
每日自动巡检
自动生成日报
```

现在仓库也已经实际形成：

```text
02:30 basic
 ↓
03:30 standard
 ↓
04:00 report
 ↓
04:15 registration
```

Cursor Agent 可能的越界行为：

> “这个日报可以用 LLM 总结得更漂亮。”

**不允许。**

架构边界：

```text
生产运行时
Python deterministic pipeline
        ↓
不要 LLM
开发阶段
Cursor / Grok / 其他 AI
        ↓
可以参与
```

这个边界应该成为项目最高级别的 AI 约束之一。

---

# 28. 最终推荐配置

```text
Cursor Global Rules
│
├── 01-language-and-communication
├── 02-engineering-behavior
└── 03-git-safety
```

项目：

```text
ai-om-platform/
│
├── AGENTS.md                    ← 精简，不删除
│
├── .cursor/
│   └── rules/
│       ├── 01-project-context.mdc
│       ├── 02-architecture.mdc
│       ├── 03-network-automation.mdc
│       ├── 04-python-paramiko.mdc
│       ├── 05-testing.mdc
│       ├── 06-data-and-output.mdc
│       └── 07-reporting.mdc
│
├── PROJECT.md                   ← 保留
├── PROGRESS.md                  ← 保留
│
└── docs/
    ├── conventions.md           ← 保留，详细事实
    ├── profiles.md              ← 保留，Profile SSOT
    ├── reporting.md             ← 保留，日报 SSOT
    └── ops-*.md                 ← 保留
```

**最核心的原则只有一句：**

> **Rule 负责告诉 Agent“必须怎么工作”；项目文档负责告诉 Agent“项目实际上是什么”。**

项目文档质量已足够；迁移 Cursor 时**不应砍掉重写**，应消除重复、建立 Source of Truth，并让 Rule 指向事实源。

**待处理项**：`.cursorindexingignore` 已排除 `资料库/`，而 `AGENTS.md` 允许以官方手册作为开发参考。资料库为网络自动化领域知识资产，应设计为「默认不索引、按需精准检索」，而非永久隔离。

**说明**：本次审计未直接修改 GitHub 仓库；规范确认后再落地，可直接用于 Cursor 迁移。
