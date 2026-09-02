---
description: >-
  Tests, fixtures, regression, parser verification, 测试, 回归, fixture, 审计测试覆盖 —
  apply when planning or auditing code changes, quality, or test gaps even without test files open.
globs: src/**/*.py,scripts/**/*.py,tests/**/*.py
alwaysApply: false
---

# Testing

改已有行为时先看相关测试是否已覆盖。修 bug 优先补能复现问题的测试。新 parser 走现有 fixtures 模式。

不要改测试去迎合错误实现。不要删测试来消除失败。不要伪造设备输出。改厂商 parser 时检查对应 vendor fixture 与回归测试。

回归范围按模块，不另造测试框架：

- `src/aion/ssh/` → SSH client tests
- `src/aion/profiles/` → profile / collection tests
- `src/aion/parsers/` → 对应 vendor fixtures/tests
- `src/aion/analysis/` → analysis / report tests
- `src/aion/report/` → daily report tests
- `src/aion/registration/` → registration tests
