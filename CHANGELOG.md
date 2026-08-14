# Changelog

## Unreleased

### Added

- **Profile 约定冻结与 standard 初稿（2026-08-14）**
  - 新增 `docs/profiles.md`：basic / standard / deep 硬规则、成功标准、ntc-templates 分流、Netmiko 放弃说明
  - **basic 冻结**：以当前实现命令集为准，不再扩告警/堆叠/环境
  - **standard 命令表 draft**（Huawei / H3C / DPtech）：堆叠·环境·告警；实现前须实机点名验证
  - `PROJECT.md` / `docs/conventions.md` / `AGENTS.md` / `PROGRESS.md` 对齐；消除 basic 文档与代码矛盾
  - 决策：不引入 Netmiko；ntc-templates 仅 standard/deep 可试点；Nornir 暂缓
- **统一采集入口 + basic 顺序批量（2026-08-13）**
  - 主入口：`python scripts/collect.py --profile basic --device-id <id>` / `--all`
  - 批量按 inventory 数组顺序、单进程；单台失败默认继续；可选 `--fail-fast`
  - 应采条件：`enabled` + 非空文件名 `ssh_key` + vendor 已实现 basic（Huawei / H3C / DPtech）
  - 退出码：0 全部成功 / 1 至少一台采集失败 / 2 参数或清单 / 不支持的 profile
  - 批量汇总写入 `data/YYYY-MM-DD/summary.json`；结束打印成功/失败设备与原因
  - `scripts/collect_basic.py` 改为转调统一入口的兼容封装
  - 未实现 standard/deep 代码，未配置 Windows 任务计划程序
  - 测试：`tests/test_collect_cli.py`
  - 实机：`--device-id dev-02` 退出码 0；`--all` 22/22 成功（约 4 分钟），退出码 0
- **DPtech 交换机最小验证（dev-05 / LSW6600-24XGS2CQ，2026-08-13）**
- **Huawei WLC 最小验证（dev-16 / AC6005-8-PWR，2026-08-13）**
- **H3C 防火墙最小验证（dev-09 / SecPath M9006，2026-08-12）**
- **全量补全 inventory `ssh_key`（2026-08-12）**
- **Huawei 防火墙最小验证（dev-07 / USG9560，2026-08-12）**
- 项目初始化与阶段 1 basic 框架（详见既有条目与 PROGRESS）

### Changed

- 文档：basic 描述与代码对齐（移除「告警/堆叠/环境」出 basic）
- `AGENTS.md`：Tech Preferences 去掉 netmiko；Key Files 增加 `docs/profiles.md`
- `PROGRESS.md`：压缩长差异表正文，决策与 Next 指向 standard；完整对比仍可从 git 历史取回
- `collect_batch`：单台结果与批量结果不再复用同一变量名 `result`（Pylance）；运行时逻辑不变
- 文档硬规则：访问 paramiko 等第三方内部属性/方法时必须 `cast(Any, ...)` 或 `# type: ignore[attr-defined]`
- SSH 兼容与依赖：`paramiko>=3.5,<4`；设备级 `ssh_key`；H3C/DPtech/HUAWEI-1.5 等最小兼容（见既有条目）
