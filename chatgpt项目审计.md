# AI-OM-Platform 项目审计

我已检查当前仓库的项目事实源，并重点核对了 AGENTS.md、PROJECT.md、PROGRESS.md、docs/conventions.md、docs/profiles.md、docs/reporting.md、requirements.txt、pyrightconfig.json，以及当前 src/、scripts/、tests/ 的实际结构。

结论很明确：这个项目并不是缺少 AI 协作规范，而是“规则、事实源和工程状态的分层还不够清晰”。当前仓库已经具备较成熟的项目级 AI 协作雏形，但文档中同时混合了项目事实、AI 行为、实施细则和迁移建议，导致 Markdown 语法检查出现大量告警。

## 1. 结论摘要

这是一个已经具备工程骨架的项目，关键在于把“AI 规范”和“项目事实”分开管理。

| 内容 | 最终归属 |
| --- | --- |
| 用户必须使用中文 | Cursor Global Rule |
| 通用 AI 编程习惯 | Cursor Global Rule |
| 项目是什么 | AGENTS.md / PROJECT.md |
| 当前项目架构 | AGENTS.md |
| 目录约定 | docs/conventions.md |
| Profile 命令边界 | docs/profiles.md |
| 日报规则 | docs/reporting.md |
| 当前阶段和状态 | PROGRESS.md |
| AI 修改行为 | Cursor Project Rules |
| 网络自动化安全边界 | Project Rule |
| Python / Paramiko 规范 | Project Rule |
| 测试规范 | Project Rule |
| Git 安全约束 | Global Rule |
| 强制检查 | Hook / CI |

最关键的原则是：

> Rule 负责告诉 Agent “必须如何工作”；项目文档负责告诉 Agent “项目实际上是什么”。

因此，不建议把 PROGRESS.md、docs/profiles.md、docs/reporting.md 这类动态事实源复制到 Cursor Rule 中。它们应该保留为事实源，Rule 只保留“相关任务去哪里查”的指引。

## 2. AGENTS.md 已经非常接近项目级入口

当前仓库已存在 AGENTS.md，而且它已经写明：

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

这些内容并不是普通说明文档，而是 Agent 的工作契约。因此，AGENTS.md 不应删除，而应保留为“总入口 + 总原则”文件。

## 3. 当前最主要的问题不是缺 Rules，而是多个事实源混用

例如：

```text
AGENTS.md： basic 已冻结
PROJECT.md： basic 已冻结
docs/conventions.md： basic 已冻结
docs/profiles.md： basic 已冻结
PROGRESS.md： basic 已冻结
```

这在当前规模下还不明显，但一旦 Cursor、Grok Build、人工修改同时参与，就很容易出现冲突：

```text
A.md： basic 已冻结
B.md： basic 可以增加一个命令
C.md： standard 已支持某设备
D.md： standard 尚未支持某设备
```

这种冲突会直接干扰 Agent 判断。因此，必须建立“单一事实源”层级：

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

例如：

- Profile：docs/profiles.md
- 日报：docs/reporting.md
- 编码规范：docs/conventions.md
- 当前阶段：PROGRESS.md

PROJECT.md 只做摘要，不扩展新的规则。

## 4. 推荐的 Cursor Global Rules 只应分为 3 类

### 4.1 language-and-communication

```yaml
description: "Global language and communication preferences"
alwaysApply: true
```

- 始终使用中文回复。
- 技术术语、API 名称、库名称、命令、代码、配置项保留原始英文。
- 解释技术问题时，优先给出结论，再说明原因。
- 不要重复用户已经明确知道的信息。
- 当存在不确定性时，明确说明，不要把推测表述为事实。

### 4.2 engineering-behavior

```yaml
description: "General engineering behavior for AI-assisted development"
alwaysApply: true
```

- 修改代码前，先理解相关模块、调用关系和现有实现。
- 优先复用现有架构、工具函数、数据模型和代码模式。
- 不要为了完成局部需求而重构无关代码。
- 严格控制修改范围。
- 涉及多个文件、架构变化或行为变化的任务，应先分析现状、明确影响范围、给出实施计划。
- 完成修改后，检查代码和 diff，并尽可能运行相关测试或静态检查。
- 如果项目文档之间存在冲突，先识别并指出冲突，不要自行选择一个版本。

### 4.3 git-safety

```yaml
description: "Safe Git behavior for AI-assisted development"
alwaysApply: true
```

- 修改代码前先了解当前工作区状态。
- 不得擅自执行会丢失用户修改的操作。
- 禁止未获明确授权执行以下操作：
  - git reset --hard
  - git clean -fd
  - 删除未提交修改
  - 强制覆盖已有分支历史
  - git push --force
- 不修改历史提交，除非用户明确要求。
- 完成任务后，优先检查 git status 和 git diff。
- 不要提交、推送或合并代码，除非用户明确要求。

这三条足以覆盖全局行为，不需要把设备运维规则塞进 Global Rules。

## 5. Project Rules 建议拆分成 7 个文件

```text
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

其中：

- 01-project-context.mdc：项目上下文和事实源地图
- 02-architecture.mdc：架构边界和修改范围
- 03-network-automation.mdc：只读和设备安全边界
- 04-python-paramiko.mdc：Python / Paramiko / 类型检查要求
- 05-testing.mdc：测试和回归要求
- 06-data-and-output.mdc：raw、data、logs、reports 等产物管理
- 07-reporting.mdc：日报生成规则和风险语义

关键点是：这些 Rule 负责“必须遵守什么”，而原始事实文档负责“为什么和如何做”。

## 6. AGENTS.md 的定位应该保留，但要精简

AGENTS.md 仍然保留价值，但不应承担所有职责。更好的角色是：

1. 项目是什么
2. 架构是什么
3. 最重要的硬规则
4. Source of Truth
5. Agent 启动时需要知道什么

详细内容放到：

- docs/conventions.md
- docs/profiles.md
- docs/reporting.md
- .cursor/rules/*.mdc

这样可以避免 AGENTS.md 失控膨胀。

## 7. 最终建议

当前项目已经具备较成熟的 AI 协作骨架，真正需要做的不是“复制更多规则”，而是：

- 保留 AGENTS.md 作为总入口
- 保留 PROJECT.md 与 PROGRESS.md 做事实与状态管理
- 保留 docs/conventions.md、docs/profiles.md、docs/reporting.md 作为真正的单一事实源
- 把 Cursor Rule 做成简洁行为守则
- 将 docs/、src/、tests/、scripts/ 视为工程事实与执行入口，而不是重复的规则副本

这样最稳妥，也最适合长期维护网络自动化项目。

## 8. 结论

这份审计文档的核心价值不在于“多写几个规则”，而在于把项目工程中“行为约束”和“事实来源”明确分层。只要遵循这一原则，后续扩展 AI 协作能力时会明显更稳定，也更容易避免规则冲突和状态漂移。
