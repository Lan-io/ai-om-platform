# Changelog

## Unreleased

### Added

- **LAN-48 / P5T4：Cockpit Data Contract / API（2026-09-17）**
  - 在 LAN-44 只读索引之上加 Read Model：`DaySummary` / `DeviceDay` / `RiskEvent` + 状态枚举（不引 Pydantic）
  - 只读 API：`scripts/serve_cockpit_api.py`，绑 `127.0.0.1`（默认 8766，无 `--host`）
  - `GET /api/overview|day|history`、`GET /api/device/{id}`、`GET /api/device/{id}/history`；export 仅已有 html/xlsx
  - 采集失败 ≠ 设备风险；无 analysis 时风险计数为 `null`；缺日 `no_data`；不改索引 schema
  - 单测 `tests/test_cockpit_api.py`（临时目录 + `rebuild_index`）；未做页面 / 未改采集端

### Changed

- **LAN-47：回退驾驶舱 Web（保留 LAN-44 索引）（2026-09-17）**
  - 撤回已合并的 LAN-45 / LAN-46 本机 Web（四块页、NOC 一屏、`scripts/run_cockpit.py`、`127.0.0.1:8765`）
  - 保留只读 SQLite 索引：`index.py` / 查询 / `cli.py` / `rebuild_cockpit_index.py` / `tests/test_cockpit_index.py` / `data/cockpit.sqlite`
  - 本机页面 Web 已撤回；V2 规划已锁定于 Linear《Phase 5 规划（工作台 V2，2026-09-17）》
  - 本票不实现前端 V2；未改采集 / parser / 扣分 / 日报 / 登记 / SSH / 日批

### Added（近期摘要）

- P5T0 / LAN-40 单机 Windows 一体（文档）
- P5T1 / LAN-44 驾驶舱只读 SQLite 索引
- P5T2 / LAN-45、P5T3 / LAN-46 本机 Web：已由 LAN-47 撤回
- Phase 2 / P2T1–T5、R1、P3/P4 日报与登记链：已合入

逐条历史以 `404a29f`（对齐前最后一份完整 CHANGELOG）为准；`PROGRESS.md` 为现行进度。
