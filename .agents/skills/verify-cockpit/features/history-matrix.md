# 14 日矩阵

近 14 日矩阵按设备×采集日着色。没有巡检的日子必须是无数据色，不能画成健康。点一个格子进入该设备详情，URL 必须带该格日期。

## Sub-features

- `matrix-window` 矩阵有 14 个日期列，与 `GET /api/history` 的 `days` 一致。
- `matrix-missing-color` 无 cell 或 `status=no_data` 的格子 class 为
  `cell-status-no_data`，不是 `cell-status-healthy`。
- `matrix-click-date` 点格导航到 `/device/:id?date=<该格日期>`，日期是格子那天，不是「今天」或矩阵右端。
- `matrix-filters` 侧栏站点·角色筛选只减少矩阵行；不改当日巡检名单，不改详情内容。
- `matrix-parse-is-status` 格子可以带 `parse_warning` 点，但没有第七档筛选叫 parse_warning。

## How to get to it (user POV)

- 打开态势首页，滚到 `近 14 日`。
- 用侧栏 `站点` / `角色` checkbox 过滤矩阵。
- 点某一设备某一天的色块。

## Driving it with 本机浏览器与 HTTP

Preconditions:

- 首页已打开且 history 200。
- 从 `GET /api/history` 记下 `days`（14 个 ISO 日）和至少一台 `device_id`。
- 在 `days` 里找一个该设备 `cells` 没有对应日或 `status=no_data` 的 `$GAP`；再找一个有数据的
  `$HIT`（若窗口内全缺或全有，记实际分布，缺哪种就 SKIP 哪种，不要造采集）。

- **Column count.** 表头日期列数 = `history.days.length` = 14。
- **Missing color.** 对 `$GAP` 格：`a.matrix-cell` 的 class 含
  `cell-status-no_data`，不含 `cell-status-healthy`。计算样式 `background-color` 不是
  `rgb(122, 158, 126)`（`#7a9e7e`）。`aria-label` 含该日与 `no_data` 或「无数据」。
- **Click cell.** 点 `$HIT` 格（无 $HIT 则点 `$GAP`）。地址变为
  `/device/<id>?date=<格子日期>`。详情页顶栏日期与 query 一致。不要接受缺 `date` 的详情 URL。
- **Site/role scope.** 勾一个站点。矩阵行数减少到该站点设备。再打开 `当日巡检`：名单仍是全日设备，不被站点过滤。回态势，取消勾选。
- **Proof.** snapshot 矩阵（含一格 `aria-label`）、点击后的详情 URL、筛选前后矩阵行数与当日页行数。

## Gotchas

- 未知状态必须当 `no_data`，绝不当 `healthy`。
- 点行首设备名链到 `history.end` 那天，点格必须用格子自己的日期。两条入口都要带 `?date=`。
- 站点·角色筛选是首页矩阵的，不是全局库存过滤。
- `parse_warning` 是状态/点标，不是筛选第七档。
- 窗口内若没有缺日格，缺日着色那条 `SKIP`，并写窗口内 `days` 与 sqlite 实际日期。不要为制造缺日去删数据。
