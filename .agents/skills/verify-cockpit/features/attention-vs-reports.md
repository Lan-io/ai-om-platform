# 需关注对登记表与日报

首页「需关注」列出当日高风险与采集失败设备。有当日日报和登记表时，名单必须对得上这些归档，不能另编一套。没有归档则 SKIP，不要去 `raw/` 翻。

## Sub-features

- `attention-source` 「需关注」来自 overview `attention[]`：`status` 为
  `critical`、`warning` 或 `collect_failed`。
- `attention-vs-html` 有 `reports/<date>/daily_inspection.html` 时，P0–P2
  与采集失败设备能在日报里对上。
- `attention-vs-xlsx` 有 `reports/<date>/registration.xlsx` 时，同一批设备能在登记表风险/巡检列对上。
`attention-missing-reports` 该日没有 html 或没有 xlsx 时，对应比对 `SKIP` 并写缺哪个文件。不要读 `raw/`。
- `attention-missing-day` 缺日名单为空，文案为「该日无巡检数据」，不是「无 P0–P2 或采集失败设备」装成已巡检。

## How to get to it (user POV)

- 态势首页看 `需关注`。
- 点名单行进入该设备详情（URL 带日期）。
- 当日巡检页的高风险/失败行应能与这份名单对上（站点筛选不影响当日页）。

## Driving it with 本机浏览器与 HTTP

Preconditions:

- 选 `$DAY` = 有 overview 的一天。看仓库是否存在：
  - `reports/$DAY/daily_inspection.html`
  - `reports/$DAY/registration.xlsx`
  - `reports/$DAY/analysis.json`（日报真源，允许只读对照；不要把全文贴进证据）
- 不要打开 `raw/` 或 `backups/*.cfg`。

- **Read attention.** `GET /api/overview?date=$DAY`。记下
  `attention[].device_id`、`status`、`risk_level`。页面 `需关注` 列表主机名/id 与之一致。
- **HTML compare.** 若 html 不存在 → 本条 `SKIP`（原因：无日报 html）。若存在：用已有 Python
  读文本（不要新依赖）。日报里的 P0/P1/P2 与采集失败设备集合应覆盖 attention 里对应项；对不上的 id 记 `FAIL`。
- **XLSX compare.** 若 xlsx 不存在 → 本条 `SKIP`。若存在：用已安装的 `openpyxl`
  读「风险」/巡检相关列（列名以登记表为准，不要发明）。高风险与采集失败行应能对上 attention。不要为比对去读 `raw/`。
- **analysis.json assist.** 若 html/xlsx 都缺但 `analysis.json` 在：仍可把
  `risks[].severity` 为 P0–P2 的 `device_id` 与 `summary_basic` 失败设备当作对照，并在证据写「只对了
  analysis，归档文件缺」。html 与 xlsx 两条仍分别 SKIP。
- **Missing day copy.** `$MISS` 日「需关注」为空且文案「该日无巡检数据」。
- **Proof.** 保存 attention id 列表、reports 路径存在与否、对上/对不上的 id。不要保存 raw 正文，不要保存 xlsx
  二进制。

## Gotchas

- 采集失败不是 P0。失败设备走 `collect_failed`，不要因为失败就当成高风险。
- `parse_warning` 单独出现不应进入「需关注」（attention 状态集不含它）。
- 缺档不要用矩阵色块或 sqlite 冒充「已对上日报」。
- 登记表是全量清单行；比对的是风险/失败标注，不是行数等于 attention 长度。
