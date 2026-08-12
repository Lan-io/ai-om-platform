# Task: H3C 单设备最小验证（dev-01）

## 当前状态

- 阶段 1 华为侧公共框架已在 dev-02、dev-08 验证通过
- 现在进入同阶段的下一个最小可验证单元：引入 H3C

## 目标设备（固定）

- id: dev-01
- management_ip: 172.16.102.254
- vendor: H3C
- model: S10506
- hostname: JYFWZX-9F-BG-Agg-S10506

## 任务要求

1. 保持现有公共框架（SSH 封装、目录结构、退出码、只读）不变，只扩展厂商能力。
2. 在 profiles 中增加 H3C 的 basic 命令表（只读 display 类命令）。
3. 实现 H3C 轻量解析（identity / resources / interfaces），解析失败字段允许为 null，raw 必须完整落盘。
4. 密钥继续通过配置指定，不要硬编码。
5. 如遇分页符、提示符、算法差异，在现有 SSH 客户端上做最小兼容，避免大改。
6. 实机跑通后，更新 PROGRESS.md 和 CHANGELOG.md，记录与华为侧的主要差异。

## 禁止

- 一次处理多台设备
- 引入 DPtech 或其他厂商
- 重写已验证的公共采集流程
- 任何写配置操作
