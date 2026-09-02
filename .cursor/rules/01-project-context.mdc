---
description: Project source-of-truth map. Do not treat this rule as a database.
alwaysApply: true
---

# Project Context

这是多厂商网络设备只读运维平台。项目是什么、硬规则是什么，以 `AGENTS.md` 为准。本规则只说明事实源在哪。

## Source of Truth

- 项目目标与阶段摘要：`PROJECT.md`
- 当前阶段 / 已完成 / 历史决策：`PROGRESS.md`
- 目录、CLI、依赖、类型、ignore：`docs/conventions.md`
- Profile 命令边界与成功标准：`docs/profiles.md`
- 日报与风险规则：`docs/reporting.md`
- 设备清单：`docs/device-inventory.json`
- SSH 主机密钥 / legacy：`docs/ops-ssh-hostkeys.md`

不要把这些文档里的摘要扩展成新规则。不要把命令表、进度、阈值数字复制进 Rule。

代码与文档冲突时：识别冲突 → 查更新的决策记录 → 向用户报告。不要静默改代码去迎合猜测。

按任务读文档，不要每个会话都读齐 inventory 和全部 docs。读哪些见 `AGENTS.md` Session Start。
