# Cockpit verification map

本目录是 Phase 5 驾驶舱用户行为的验收源。先读本索引，再打开对应 feature 文件当配方。

技能写「应当如何」。真源顺序：Linear LAN-67 六项 → `docs/ops-windows-cockpit.md` →
`docs/conventions.md` 驾驶舱条款 → `tests/test_cockpit_behavior.py` 与
`tests/test_cockpit_quality.py`。页面/API 与真源冲突则该 feature `FAIL`，不要把错误现状写成标准。

## Baseline preconditions

- 入口只认 `http://127.0.0.1:8766/`。
- Launch / Doctor 已按 `../SKILL.md` 做完。Doctor 失败则六个 feature 全 `BLOCKED`。
- 无 `frontend/dist/index.html`：页面 Drive 全 `BLOCKED`；API Doctor 仍要做。不要在采集机跑 npm。
清单台数从 `docs/device-inventory.json` 现算启用设备数，并对照 `counts.inventory_total`。禁止写死 22。
- 用已有 `data/` 与 `reports/`。不要为凑数据跑 `--all`。
- 不要打开 `raw/`、`backups/`、`config/settings.yaml` 当证据。
- 8766 是单例。复用已在听的实例时，Cleanup 不准杀。

## Driving conventions

- 每个配方从态势首页 `/` 开始，除非 Preconditions 另写。
- 优先 ARIA 名、可见按钮文案、路由路径，不要点坐标。
- 站点·角色筛选只允许改变首页矩阵行数。当日页与详情页的名单不得被它过滤。
- 当日筛选只有六档：`all` / `p0` / `p1` / `p2` / `p3` / `collect_failed`。`parse_warning`
  是格子/设备状态，不是第七档按钮。
- 导出只允许 `/export/daily_inspection.html` 与
  `/export/registration.xlsx`。`/raw/`、`/backups/` 必须 404。
- `clock_unreliable=true` 时趋势横轴用采集日，不采信 `device_recorded_time`。
- 缺日 `day_status=no_data`，计数为 `null`/页面 `—`，格子不是健康色（`--status-healthy`
  `#7a9e7e`）。缺日格子应是 `--status-no_data` `#3a3f46`。

## Proof and skip reporting

- 同时记下用户动作、页面可见数字、对应 API JSON。
- 有 `reports/` 才比对高风险/失败名单；缺档 `SKIP` 并写原因。
- 「04:15 之后 sqlite 自动有今天」不是本次必过项，记在调度 feature 的 Gotchas，标次日人工观察。
- 不要把跳过的入口报成已通过另一条路径验证。

## Feature entry contract

每个 feature 文件：H1 + 一段用户可见行为，然后恰好四个 H2，顺序固定。

1. `Sub-features`
2. `How to get to it (user POV)`
3. `Driving it with 本机浏览器与 HTTP`
4. `Gotchas`

## Features

- [首页态势](./home-overview.md) 清单台数=启用 inventory；已巡检 / 已尝试 / 失败 / 未跑 四个独立计数且互不顶替。
- [14 日矩阵](./history-matrix.md) 缺日无健康色；点格进详情且 URL 带 `?date=`。
- [需关注对登记表与日报](./attention-vs-reports.md) 高风险 / 采集失败名单对得上当日 `reports/`（有文件才比对）。
- [设备详情](./device-detail.md) NTP/`clock_unreliable`、parse 提示、备份四态；趋势横轴是采集日。
- [当日巡检](./day-inspection.md) 六档筛选；导出仅 html/xlsx；打 raw/backups 必须失败。
- [调度边界](./schedule-boundary.md) 四个 AI-OM 日批、无驾驶舱任务、本次 8766 不是任务计划拉起；手动 rebuild
  后 sqlite 含最近已有日期。
