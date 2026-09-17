# Changelog

## Unreleased

### Changed

- **LAN-47：回退驾驶舱 Web（保留 LAN-44 索引）（2026-09-17）**
  - 撤回已合并的 LAN-45 / LAN-46 本机 Web（四块页、NOC 一屏、`scripts/run_cockpit.py`、`127.0.0.1:8765`）
  - 保留只读 SQLite 索引：`index.py` / 查询 / `cli.py` / `rebuild_cockpit_index.py` / `tests/test_cockpit_index.py` / `data/cockpit.sqlite`
  - 本机 Web 已撤回；V2 规划已锁定于 Linear《Phase 5 规划（工作台 V2，2026-09-17）》
  - 第一张实现票 **LAN-48 Data Contract / API** 已出（Todo）、代码未开始；T5–T8 仅占位未出票
  - 本票不实现前端 V2；未改采集 / parser / 扣分 / 日报 / 登记 / SSH / 日批

### Added（近期摘要）

- P5T0 / LAN-40 单机 Windows 一体（文档）
- P5T1 / LAN-44 驾驶舱只读 SQLite 索引
- P5T2 / LAN-45、P5T3 / LAN-46 本机 Web：已由 LAN-47 撤回
- Phase 2 / P2T1–T5、R1、P3/P4 日报与登记链：已合入

逐条历史以 `404a29f`（对齐前最后一份完整 CHANGELOG）为准；`PROGRESS.md` 为现行进度。
