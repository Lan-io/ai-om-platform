---
description: >-
  Network collection, SSH, profiles, parsers, vendors, inventory, read-only ops,
  采集, 巡检, profile, parser, 厂商, 设备清单, 真机, 审计采集链路 — apply when discussing
  these topics even without Python files open.
globs: src/aion/**/*.py,scripts/**/*.py,tests/**/*.py
alwaysApply: false
---

# Network Automation

只读：只用只读账号；禁止配置修改、save / write memory；不得为测试向设备下发配置命令。

设备列表唯一来源：`docs/device-inventory.json`。禁止猜测设备、硬编码清单、用 hostname/IP 代替 device id。

SSH 使用现有 `src/aion/ssh/`。禁止引入 Netmiko。禁止绕过主机密钥校验。

命令边界以 `docs/profiles.md` 为唯一事实源。不要把某一厂商命令当成其他厂商通用命令。

真机：优先单设备验证；未经用户明确要求不要跑 `--all` 或扩大并发。采集须保留成功/失败状态，以及 raw 与结构化结果。
