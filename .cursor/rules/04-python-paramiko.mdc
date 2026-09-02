---
description: >-
  Python, Paramiko 3.x, bytes/str, pyright, type ignore, SSH client internals,
  类型检查, 编码, paramiko 升级 — apply when planning or auditing SSH/session-layer code.
globs: src/**/*.py,scripts/**/*.py,tests/**/*.py
alwaysApply: false
---

# Python / Paramiko

Python 目标 3.11+。Paramiko 保持 `requirements.txt` 的 3.x 范围；未经明确架构决策不要升主版本。禁止引入 Netmiko 和 ntc-templates。

`socket` / `paramiko.Channel` I/O 用 bytes；发送前对 `str` 显式 encode，避免 bytes/str 混用。

必须访问第三方库内部 API 时：保持局部；用 `cast(Any, ...)` 或 `# type: ignore[attr-defined]` 并注释原因；禁止全局关闭类型检查；禁止为消红线改 `pyrightconfig.json`。

细则与示例：`docs/conventions.md`「类型、编码与第三方库」。
