---
description: Architecture boundaries and runtime no-LLM rule
alwaysApply: true
---

# Architecture

保持职责边界，不要把厂商特有逻辑散落到公共业务层：

- `src/aion/ssh/`：SSH 会话层
- `src/aion/vendors/`：厂商插件注册表（`supports` / `commands` / `parse`）；collect 只查表
- `src/aion/profiles/`：采集 Profile 定义（命令表仍在此，不按 hostname/IP 分叉）
- `src/aion/parsers/`：厂商输出解析
- `src/aion/analysis/`：数据分析与风险计算
- `src/aion/report/`：报告渲染
- `src/aion/registration/`：设备登记表
- `scripts/`：CLI 入口、调度包装、独立工具
- `tests/`：测试与设备输出 fixtures

厂商差异走 `vendor` / `device_type` 与 `src/aion/vendors/` 注册表。禁止按 hostname 或管理 IP 写死特例。禁止在 collect 公共层堆厂商 if/elif。

日常巡检、日报、登记表运行时不得调用模型。模型只用于开发、审查和复杂故障分析，不能成为无人值守链路的依赖。

默认部署见 `PROJECT.md`：单台 Windows 一体，不以独立平台服务器 / 麒麟 VM 为现行方案。不要把驾驶舱范围或 Linear 里程碑写进本 Rule。
