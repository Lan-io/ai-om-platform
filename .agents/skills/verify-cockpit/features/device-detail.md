# 设备详情

设备详情展示该采集日的 NTP/时钟可信度、parse 提示、配置备份四态，以及资源趋势。时钟不可信时横轴只用采集日，不采信设备报时。

## Sub-features

- `detail-entry` 从矩阵格或当日表进入 `/device/:id?date=YYYY-MM-DD`。无 date 的详情 URL 不算过。
- `detail-clock` `clock_unreliable=true` 时可见「时钟不可信」；不展示该设备的
  `device_recorded_time` 当横轴或可信时间。
- `detail-parse` 有 parse 时「解析提示 N 条」N>0 且摘要可见；无 parse 时可见「无解析提示；解析提示不是 0 风险。」
- `detail-backup-four` 备份展示四态中文之一：有备份 / 缺当日 / 与上次相同 / 有变更。不要发明第五态当验收。
- `detail-trend-axis` 「近 14 日 CPU / 内存」写明「横轴为采集日」；轴数据是 history 的 `date`，不是
  `device_recorded_time`。

## How to get to it (user POV)

- 在 14 日矩阵点一格。
- 在当日巡检表点一台设备。
- 在「需关注」点一行。

## Driving it with 本机浏览器与 HTTP

Preconditions:

- `$DEV` 来自 inventory 启用 id。
- `GET /api/device/$DEV?date=$DAY` 与 `GET
  /api/device/$DEV/history?date=$DAY&days=14`。
- 在 day 设备列表里优先找一台 `clock_unreliable=true` 的 `$UNTRUST`；找不到则用 `$DEV` 并把 clock 条标
  SKIP（不要为制造 NTP 问题去采集）。
- 备份四态真源：`docs/reporting.md` /
  登记表约定。JSON：`present`→有备份，`missing_today`→缺当日，`unchanged`→与上次相同，`changed`→有变更。

- **URL.** 点矩阵格后地址含 `?date=`，与格子日期相同。
- **Clock.** 打开 `$UNTRUST`。页面有「时钟不可信」。`GET /api/device/$UNTRUST` 的
  `clock_unreliable` 为 true；payload
  不应把设备报时当可信横轴。可见文案含「趋势横轴只用采集日，不采信设备报时」或详情页「时钟不可信」。设备记录时间应是 `—`，不是 1999 之类设备时钟。
- **Parse.** 找 `parse_warning=true` 的设备。页面「解析提示 N 条」N 等于
  `parse_warnings.length`。找不到则 SKIP 本条。
- **Backup.** 「NTP / 备份 / 未恢复」里备份文本属于四态中文（或 `—` 当无字段）。对照该日 API `backup_status` /
  `backup_status_label`。不要打开 `backups/*.cfg`。
- **Trend axis.** 趋势图 `aria-label="CPU 与内存趋势"`。页脚「横轴为采集日」。用 CDP 读 ECharts option
  的 `xAxis.data`（或截图轴标签）：应为 `YYYY-MM-DD` 或 `MM-DD` 来自采集日，不得出现
  `device_recorded_time` 那种完整设备时钟字符串。`clock_unreliable=true` 时尤其不得用设备时钟。
- **Proof.** 详情 URL、device JSON 的 clock/parse/backup 字段、趋势轴截图或 `xAxis.data` 摘录。

## Gotchas

- 缺日详情 `status=no_data`，不是 healthy；风险计数为 `—` 不是 0。
- 未知 device id 是结构化 404 `unknown_device`，页面「未知设备」类文案，不得 500。
- `clock_unreliable` 字段缺省（旧日无 NTP 字段）不得 500；不要把缺字段当成「时钟可信」。
- 备份四态是产品语言。首页密度条可能把四态归成「正常/缺失/有变化/无字段」桶，那是摘要，详情仍应能看到四态原词。
- 不要把趋势空点画成 0；契约是缺值断开。
