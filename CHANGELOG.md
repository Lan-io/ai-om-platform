# Changelog

## Unreleased

### Changed

- **LAN-47：回退驾驶舱 Web（保留 LAN-44 索引）（2026-09-17）**
  - 撤回已合并的 LAN-45 / LAN-46 本机 Web（四块页、NOC 一屏、`scripts/run_cockpit.py`、`127.0.0.1:8765`）
  - 删除 `web.py` / `day_payload.py` / cockpit `static/` / `tests/test_cockpit_web.py`；`__init__.py` 不再导出 Web server
  - 保留只读 SQLite 索引：`index.py`、索引查询、`cli.py`、`rebuild_cockpit_index.py`、`tests/test_cockpit_index.py`、`data/cockpit.sqlite` 约定
  - 本机 Web 已撤回；V2 规划已锁定于 Linear《Phase 5 规划（工作台 V2，2026-09-17）》；第一张实现票 LAN-48 Data Contract 已出、代码未开始；本票不实现前端 V2
  - 未改命令表 / parser / 扣分 / 日报模板 / 登记表 / SSH / 日批；未跑真机 / `--all`

- **进度对齐（2026-09-17）**：去掉「等待 V2 规划票」。与 `PROGRESS.md` / `PROJECT.md` / Linear 一致：V2 规划已锁定；第一张实现票 LAN-48 Todo；T5–T8 仅占位未出票。

### Added

- **P5T3 / LAN-46：驾驶舱 UI 重构（NOC 一屏 + 图表）（2026-09-16）**（已由 LAN-47 撤回）
- **P5T2 / LAN-45：本机驾驶舱 Web（四块页 + 导出）（2026-09-16）**（已由 LAN-47 撤回）
- **P5T1 / LAN-44：驾驶舱只读 SQLite 索引（不含 Web）（2026-09-15）**
- **P5T0 / LAN-40：架构改写为单机 Windows 一体（2026-09-15）**
- **P2T5 / LAN-39 至 P2T1 / LAN-35**、**R1**、**K3-P2**、**P4 T2 / T1**、**Cursor 规范分层**、**R3 / R2**、**P3 T9–T1**、**P2 T12–T1** 等历史条目以 main `404a29f` 为准；本次仅修 Unreleased 与 V2 状态句。完整逐条历史仍在该 commit，不在此处展开重复。
