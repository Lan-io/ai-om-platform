# Changelog

## Unreleased

### Added

- **standard 命令表修订（2026-08-14）**
  - `docs/profiles.md`：纳入活跃告警 + **限量 log/trap 采样**（近 24h 解析侧过滤）+ **display clock / ntp status**
  - 明确不做：全量日志导出、邻居/路由/光模块（归 deep）
  - 资料库已含迪普 LSW6600 命令手册 v6.2.3、典型配置手册 v7.0、用户手册 v6.1
- **Profile 约定冻结与初稿（2026-08-14）**
  - `docs/profiles.md`；basic 冻结；不引入 Netmiko；ntc 仅 standard/deep 可试点
  - PROJECT / conventions / AGENTS / PROGRESS 对齐
- **统一采集入口 + basic 顺序批量（2026-08-13）** 及阶段 1 各厂商最小验证（见既有条目与 PROGRESS）

### Changed

- standard 范围：由「仅堆叠/环境/告警」扩展为含日志采样与时钟；日志为限量采样而非全量
- 文档：basic 与代码对齐；PROGRESS 压缩差异表；AGENTS 去掉 netmiko 优先表述
