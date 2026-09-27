# 当日巡检

当日巡检页按六档筛选设备，并只导出已有日报 html 与登记表 xlsx。浏览器不能打开 raw 或 backups。parse_warning
不是第七档筛选。

## Sub-features

- `day-six-filters` 筛选按钮恰好六个：全部、P0、P1、P2、P3、采集失败。
- `day-filter-semantics` 采集失败是独立档，失败设备不算 P0。`parse_warning` 只匹配「全部」。`not_run` /
  `no_data` 只匹配「全部」。
- `day-export-two` 导出只有「日报 HTML」→ `/export/daily_inspection.html` 与「登记表 xlsx」→
  `/export/registration.xlsx`。
- `day-export-missing` 该日无归档时 404 且 `error=export_missing`，页面可提示「该日无此归档」，不得漏出
  raw/cfg 正文。
- `day-forbid-raw` `GET /raw/...` 与 `GET /backups/...` 必须 404。前端源不得出现这两个路径。

## How to get to it (user POV)

- 侧栏点 `当日巡检`，或态势页点「当日巡检」。
- 点筛选按钮看表行变化。
- 点「日报 HTML」或「登记表 xlsx」。

## Driving it with 本机浏览器与 HTTP

Preconditions:

- `GET /api/day?date=$DAY` 200。记下 `devices[]` 的 `status` 与 `risk_level`。
- 用同一套规则在本地过滤，对照页面行数（规则来自已锁契约，不是 DOM）：
  - `all`：全部
  - `p0`：`risk_level==P0` 或 `status==critical`
  - `p1`：`risk_level==P1`
  - `p2`：`risk_level==P2`
  - `p3`：`risk_level==P3` 或 `status==info`
  - `collect_failed`：`status==collect_failed`
- 站点筛选若在首页勾过，先取消，避免误判。当日页本来就不应读站点过滤。

- **Six buttons.** 打开 `http://127.0.0.1:8766/day`。`筛选` 下按钮文案为 `全部` `P0` `P1`
  `P2` `P3` `采集失败`。没有「解析提示」按钮。
- **Counts.** 点每一档。页面「当前 N 台（共 T 台）」的 N 与上表过滤结果一致。`collect_failed` 集合不得当作 P0
  的子集（失败设备可以同时有 risk_level，但 P0 档不得靠 status=collect_failed 进去，除非它真的是
  P0/critical）。
- **Export links.** 「归档导出」只有两个锚点。href 为 `/export/daily_inspection.html` 与
  `/export/registration.xlsx`（可带 `?date=`）。`GET` 有文件则 200；无文件则 404 JSON
  `export_missing`。
- **Forbidden paths.** 对同一 origin：
  - `GET /raw/`
  - `GET /backups/`
  - 以及任意 `/raw/<day>/<id>/...`、`/backups/<day>/<id>.cfg`
  必须 404。响应体不得出现配置原文。浏览器地址栏手动打开这两条也应失败。
- **Proof.** 六档行数表、两个 export 状态码、raw/backups 的 404。不要保存 raw 正文。

## Gotchas

- `parse_warning` 是状态，会出现在矩阵图例和详情，但不是筛选按钮。
- 站点·角色筛选只影响首页矩阵。若当日名单随站点变少，那是产品偏差 → `FAIL`。
- 不要把 `/export/daily_inspection.md` 当合法导出。md 是调试副本，驾驶舱不提供。
- 缺档 404 仍不得把 `raw/` 当 fallback。
