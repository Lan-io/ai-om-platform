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

SEE_LOCAL_TMP