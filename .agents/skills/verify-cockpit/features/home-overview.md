# 首页态势

态势首页让值班员看见今日清单台数，以及已尝试 / 已巡检 / 失败 / 未跑四条互不顶替的计数。缺日必须显示无数据，不能看起来像全员健康。

## Sub-features

- `home-url` 只从 `http://127.0.0.1:8766/` 打开，品牌为 `AI-OM`，标题为 `态势`。
- `home-inventory` 侧栏「清单 N 台」等于启用 inventory 数，也等于 `counts.inventory_total`。
- `home-four-counts` 「已采 / 已巡检 / 失败 / 未跑」对应
  `counts.attempted`、`inspected`、`failed`、`not_run`，四个字段独立，页面数字与 API 一致。
- `home-null-not-zero` 缺日时四个计数在 API 为 `null`，页面为 `—`，禁止显示 `0` 冒充已巡检。
- `home-missing-day` 缺日 `day_status=no_data`，可见「该日无巡检数据」，状态 chip 不是健康色。

## How to get to it (user POV)

- 浏览器打开 `http://127.0.0.1:8766/`。
- 侧栏点 `态势`。
- 侧栏日期控件改到有数据的一天，或改到确定无 `data/YYYY-MM-DD/` 的一天。

## Driving it with 本机浏览器与 HTTP

Preconditions:

- Doctor 已通过。
- 已从 `docs/device-inventory.json` 算出 `$ENABLED` = `enabled` 不为 `false` 的条数。
- 已选 `$HAS` = sqlite / `data/` 中存在的一天；`$MISS` = 两者都不存在的一天。

- **Open home.** 打开 `http://127.0.0.1:8766/`。可见 `AI-OM`、导航 `态势`、主标题 `态势`。地址栏不是
  8765，不是局域网 IP。
- **Inventory.** 读侧栏「清单 N 台」。`GET /api/overview`（可带 `?date=$HAS`）。`N ==
  counts.inventory_total == $ENABLED`。对不上则 `FAIL`。
- **Four counts on a data day.** 日期选 `$HAS`。页面 `今日概览` 出现 `已采 A / 已巡检 I / 失败 F /
  未跑 U`。与该日 `GET /api/overview?date=$HAS` 的
  `counts.attempted|inspected|failed|not_run` 逐项相等。四个值不得互相顶替：不得用 `inspected` 冒充
  `attempted`，不得用 `failed` 填
  `not_run`。契约：四字段语义不同；有采集日时它们可以数值碰巧相等，但字段必须都在且都不是用别的字段顶上。若当日 API 显示 `attempted
  != inspected` 而页面把两数显示成同一个，则 `FAIL`。
- **Missing day.** 日期改成 `$MISS`。`GET /api/overview?date=$MISS` 的 `day_status` 为
  `no_data`，`data_present` 为 `false`，四个计数均为 JSON `null`（`!==
  0`）。页面出现「该日无巡检数据」；四个计数显示 `—` 而不是 `0`；chip 文案为「无数据」，class 为
  `cell-status-no_data`，背景不是 `#7a9e7e`。
- **Proof.** 保存 overview JSON、侧栏清单数字、今日概览那一行、缺日 screenshot。证据里写
  `$ENABLED`、`$HAS`、`$MISS`、`HEAD`。

## Gotchas

- LAN-67 写「清单 22 台」是快照。启用台数变了仍以 inventory 与 `inventory_total` 为准。
- `inventory_total` 若把 `enabled: false` 也算进去，与「启用设备数」冲突 → `FAIL`，不要改断言去迎合 API。
- 缺日填 `0` 是假健康。`null`/`—` 才过。
- 「已采」对应 `attempted`，「已巡检」对应 `inspected`。不要把页面词改写成别的 API 字段。
- 站点·角色筛选不得改变这四个今日计数（它们来自 overview，不是矩阵过滤结果）。
