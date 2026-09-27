---
description: >-
  raw/data/reports layout, device-id directories, artifacts, gitignore runtime data,
  目录结构, 落盘, 产物, 数据组织 — apply when planning storage, outputs, or auditing data flow.
globs: src/**/*.py,scripts/**/*.py,tests/**/*.py
alwaysApply: false
---

# Data and Artifacts

目录结构以 `docs/conventions.md` 为准。禁止自行发明运行时组织方式。日期优先；设备目录用 device id，不用管理 IP 或 hostname。

采集必须同时考虑 raw 原始输出与 data 结构化结果。不要把运行时数据提交到 Git。

默认视为运行时数据：`raw/`、`data/`、`logs/`、`temp/`、`backups/`、`reports/`。
