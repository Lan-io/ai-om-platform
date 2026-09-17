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
  - 首屏四块：今日健康环、告警设备（仅 P0–P2 或采集 fail）、近 14 日趋势、等级分布；顶栏一句健康 + 当日导出
  - 历史 HTML/xlsx 放到 `/history`；删掉 eligible 英文卡、产物有/无表、全绿设备表、首屏长下载表
  - 暗色色板；仅内嵌阿里巴巴普惠体 Regular/Medium woff2 与一份 Apache ECharts；`/static/...`、`/api/day?date=`
  - 仍是 stdlib `http.server`、`127.0.0.1:8765`、`scripts/run_cockpit.py`；不改索引 schema / 采集 / parser / 扣分 / 日批
  - 单测临时目录：四块标题、健康设备不进告警列表、`/export` 仍只 HTML/xlsx；未跑真机 / `--all`
- **P5T2 / LAN-45：本机驾驶舱 Web（四块页 + 导出）（2026-09-16）**（已由 LAN-47 撤回）
  - CLI `python scripts/run_cockpit.py [--port N] [--root PATH]`；绑 `127.0.0.1`，默认 8765
  - 一页四块：系统运行状态、当日巡检、网络概况（索引近 7 日）、历史与导出；顶栏日期选择
  - 缺日「无当日数据」；导出已有 HTML/xlsx 原文件，不重新生成
  - stdlib `http.server`；复用日报 `styles.css` 变量；不返回 raw/备份正文
  - 启动时索引缺失可调用 LAN-44 `rebuild_index`；不 SSH、不调模型、不在请求里采集
  - 单测临时目录 + HTTP 四块标题与下载；未改命令表 / parser / 扣分 / 日批；未跑真机 / `--all`
- **P5T1 / LAN-44：驾驶舱只读 SQLite 索引（不含 Web）（2026-09-15）**
  - `src/aion/cockpit/`；CLI `python scripts/rebuild_cockpit_index.py [--date YYYY-MM-DD] [--all-days]`
  - 索引 `data/cockpit.sqlite`（gitignore）；按日 basic/standard summary、报告文件是否存在、设备成败与 analysis 风险等级
  - 不入库 raw 全文与备份正文；缺日不崩溃；同日幂等；损坏库可重建
  - 只用 stdlib `sqlite3`；无 FastAPI / Flask / pandas / SQLAlchemy
  - 单测临时目录；未改命令表 / parser / 扣分 / 日批；未跑真机 / `--all`
- **P5T0 / LAN-40：架构改写为单机 Windows 一体（2026-09-15）**
  - 默认部署：采集 + 文件真源 + 本地 Web 驾驶舱，同一台 Windows；不再以平台服务器 / 麒麟 VM 为现行方案
  - 阶段表：5 本机驾驶舱 → 6 硬化与授权 → 7 手册库与模型适配；拓扑移出 Phase 5
  - 驾驶舱规划范围：系统运行状态、当日巡检、巡检视角网络概况、历史查询与导出；不做 Zabbix 式实时监控
  - 日检 / 日报 / 登记运行时仍零模型；MSI 推迟；授权钩子属 Phase 6；SQLite 本票不实现
  - 仅文档：`PROJECT.md` / `AGENTS.md` / `PROGRESS.md` / `CHANGELOG.md` / `.cursor/rules/02-architecture.mdc`；未改业务代码、命令表、日批
