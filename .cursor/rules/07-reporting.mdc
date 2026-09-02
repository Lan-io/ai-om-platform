---
description: >-
  Daily report, risk_engine, registration.xlsx, P0-P3, analysis.json, daily_inspection.html,
  日报, 登记表, 风险规则, 健康分, 报告规划, 审计日报链路 — apply when discussing reporting even
  without Python files open. Read docs/reporting.md first.
globs: src/aion/analysis/**/*.py,src/aion/report/**/*.py,src/aion/registration/**/*.py,scripts/generate_daily_report.py,scripts/generate_registration.py,tests/test_daily_report.py,tests/test_registration.py
alwaysApply: false
---

# Reporting

日报与登记表运行时不得调用模型，不得执行设备采集；只分析已经落盘的数据。

正式日报交付：`reports/YYYY-MM-DD/analysis.json` 与 `daily_inspection.html`。`daily_inspection.md` 只是调试副本。登记表正式产物：`reports/YYYY-MM-DD/registration.xlsx`。

风险等级和健康分以 `docs/reporting.md` 为准。不得擅自改变 P0–P3 语义。不得恢复 `active_count > 0 → P1`。计划内 shutdown、空光模块、接入半双工等过滤保持现有定义。建议须带主机名与管理地址。

不得新增 pandas、matplotlib、playwright、weasyprint。改规则前先读 `docs/reporting.md`。
