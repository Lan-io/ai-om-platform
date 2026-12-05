# 日报与风险规则 — AI-OM-Platform

正式交付：`reports/YYYY-MM-DD/analysis.json` + `reports/YYYY-MM-DD/daily_inspection.html`。日报显示名为「拂晓简报」，文件名不变。
`daily_inspection.md` 仅为调试副本，默认仍生成，不是唯一交付。

运行时不调用模型。不改采集命令表。

## 如何生成

```text
python scripts/generate_daily_report.py
python scripts/generate_daily_report.py --date YYYY-MM-DD
python scripts/generate_daily_report.py --date YYYY-MM-DD --no-markdown
```

只读 `data/YYYY-MM-DD/` 与 `docs/device-inventory.json`。
退出码：`0` 已写出正式文件（缺摘要/单机 JSON 则该段降级）/ `2` 参数错误或当日 `data/` 不存在。

`generate_daily_report.py --date` 只根据已经落盘的 `data/YYYY-MM-DD/` 重出那一天的日报，不登录设备。
采集入口 `scripts/collect.py` 的 `--date` 只能是采集机本机当天。不能用采集命令把此刻的设备状态写进过去或未来的日期目录。

浏览器打开 HTML，可用系统打印为 PDF（CSS 按 **A4 纵向**；打印对话框可改横向）。

## 流水线

`load_day` → `analyze_day`（含跨日趋势） → 写 `analysis.json` → Jinja2 渲染 HTML（及可选 MD）。

- `src/aion/analysis/load_day.py`
- `src/aion/analysis/risk_engine.py`
- `src/aion/report/renderer.py` + `templates/`

同一设备多条问题拆成多条 `risks`（不合并），按 P0→P3、主机名排序。

## 批次缺 summary

`summary_<profile>.json`（或旧式 `summary.json` 且 `profile` 对得上）在时，批次计数与「已采集」仍以该文件为准。

没有这份汇总，但当日已有 `meta_<profile>.json`：该剖面标成「批次未完成」，文案不是「未采集 / 无该批次」。
应采 / 成功 / 失败只数这些 meta（`success` 为 true 算成功，其余不算成功）。没有该剖面 meta 的设备不算成功，也不计入应采。
跳过记 0（meta 里没有跳过清单，不拿清单台数去填）。

设备行状态（LAN-125）：该剖面没有 summary 时，用该设备可读的 `meta_<profile>.json` 回填：`success` 为 true 记 `ok`，其余（false 或缺
bool）记 `fail`，并沿用下文「任一批次 status=fail」的采集失败规则（核心/关键 P0，其余 P1）。`inspected[]` 的
`basic_status_source` / `standard_status_source` 记 `summary` 或 `meta`，HTML 设备一览标「批次未完成 · meta」。summary 存在时仍以
summary 设备行为准（即使 meta 更新）。meta 的 `profile` 写明是别的剖面、或 JSON 损坏时不回填（损坏另有解析提示）。不补写 summary 文件。

summary 与该剖面的 `meta_<profile>.json` 都没有：仍是「未采集」，计数保持空（页面是破折号）。另一剖面的目录、`resources.json`，或最后一次的 `meta.json`，都不能证明这个剖面跑过。

登记表 meta 回退、索引缺 summary 时的 null，不在这条规则里改。

## 风险规则

判定用 inventory 的 `role` / `tags`，以及已有 JSON 字段。
**不再**把「`active_count>0` → 一律 P1 / −10」当作规则。告警按原文级别与类型计分。

| 等级 | 条件 | 扣分 |
| --- | --- | --- |
| **P0** | 任一批次 `status=fail`，且 `role=core` 或 `tags` 含 `critical` | 20 |
| **P1** | 其余采集失败 | 8 |
| **P1** | 机框故障 / 电源故障（ERROR） | 8 |
| **P1** | 环境表电源/风扇故障（environment power/fans items[].state 含 Fault/Fail/Abnormal/Error；Absent 不计；同设备已有告警「电源故障」时电源不重复计） | 8 |
| **P1** | 光模块失效（Critical） | 6 |
| **P1** | 其它告警，原文级别 Emergency / Alert / Critical / Fatal / Error（类型未单列时） | 6 |
| **P1** | 核心/关键设备备份缺失（JSON 未采集 **且** 当日 `backups/*.cfg` 不存在或空文件） | 6 |
| **P2** | 非计划端口 Down（日志/告警且非 shutdown）、收光过低 | 3 |
| **P2** | OSPF 接口状态变化（`ospfIfStateChange`）：变为 Down / Waiting / Loopback 或状态不明；变为 PointToPoint / DR / BDR / DROther（`IfState` 4–7）视为恢复，不记 | 3 |
| **P2** | 其它告警，原文级别 Major（类型未单列时） | 3 |
| **P2** | CPU≥`cpu_p2_percent`（默认 90）或 内存≥`mem_p2_percent`（默认 90）；`temperature.abnormal>0` | 5 |
| **P3** | 非接入设备半双工（Warning）及其它 Warning/INFO（含 Huawei Minor）；接入半双工、电源槽位空置见下文「计划内不记问题」 | 1 |
| **P3** | CPU≥`cpu_p3_percent`（默认 80）或 内存≥`mem_p3_percent`（默认 80）（未达 P2 线）；NTP 未同步 | 2 |
| **P3** | 非关键设备备份缺失（同样要求当日无 `.cfg`） | 2 |

备份：**`config_backup.collected=true` 或当日非空 `backups/YYYY-MM-DD/<device-id>.cfg` 即为已备份**。standard-only
目录只要盘上有当日 cfg，不算缺失。

告警 `影响`/`建议` 按类型写死。来源仅为 `alarms.active_sample` 与 `recent_log_events`（近 24h 全部日志行，按解析时间倒序，上限 200；旧
JSON 无该字段时回退 `recent_log_sample`），不用接口表/配置快照判断 Up/Down。`recent_log_sample` 是同一顺序的前 8 条，仅供展示（LAN-125）。

计划内不记问题：

- 手工 shutdown（`PortDownReason=SHUTDOWN`）的端口：该口 Down / 光模块拔出 / 失效一并忽略
- 无光模块（`optical module is removed`、`TRANSCEIVER_OFFLINE`）视为空口
- 接入交换机（`role=access`）半双工忽略；非接入角色仍记
- 电源槽位空置（INFO `Power N is absent`）视为冗余空槽，不记故障；仅电源故障（faulty/ERROR）记问题

同一设备同一类型多条告警合并为一条风险（扣一次该类型分；级别与扣分取组内最重一条，不取首条）。
同一设备同一端口当日多次 Up/Down 只计 **一条**、扣 **一次**，文案标明「当日 N 次 up/down」。
同一设备多个端口仍是该类型一行、扣一次。组级问题句写端口个数和这些端口的次数合计，并列出至多四个「端口×该端口次数」；不用第一个端口的「当日 N 次」充当整组次数。逐端口次数在该行的 `port_repeats`（`port` 与 `repeat_count`）。风险行上的 `repeat_count` 仍是组内最大次数，`sample_count` 仍是次数合计，两者都不是扣分。说不清合计时写「多个端口，次数见明细」，不写一个会当成整组次数的数字。
「网络健康」告警为通栏单列，展示完整原文。配置备份不单独成节、不做图，在「当日巡检成果」下用一句话说明覆盖情况。
运维建议每条带 **主机名** 与 **管理地址**。

未尝试采集、也无设备目录的清单行不参与备份缺失判定，也不列入「已巡检」。

## 阈值（settings）

CPU / 内存 / 温度线可在 `config/settings.yaml` 的 `thresholds:` 覆盖，日报与登记表走同一 `get_thresholds`。缺省与改前硬编码一致：

| 键 | 默认 | 含义 |
| --- | --- | --- |
| `cpu_p3_percent` | 80 | CPU 黄 / P3 |
| `cpu_p2_percent` | 90 | CPU 红 / P2 |
| `mem_p3_percent` | 80 | 内存黄 / P3 |
| `mem_p2_percent` | 90 | 内存红 / P2 |
| `temp_abnormal_c` | 70 | 登记表 `max_c` 达到该值标红。DPtech 解析器的 `abnormal` 计数用同一默认值，解析时不读 settings 文件。改 settings 不会重算已落盘 JSON，也不改变历史 P2 |

无 `thresholds` 段时行为不变。非法类型 → `ConfigError`（CLI exit 2）。不改风险 kind 分类与告警过滤白名单。示例见
`config/settings.example.yaml`。

## 配置备份连续性

对比当日与**上一个存在非空 `.cfg` 的备份日**（`backups/YYYY-MM-DD/<device-id>.cfg`），写入 `analysis.json` 的
`inspected[]`：

| `backup_status` | 展示 | 含义 |
| --- | --- | --- |
| `present` | 有备份 | 当日已备份（JSON `collected=true` 或当日非空 `.cfg`），无上一备份日可对比，或仅有 JSON 无 cfg |
| `missing_today` | 缺当日 | 适用判定但当日未备份（与既有备份缺失规则相同） |
| `unchanged` | 与上次相同 | 当日 `.cfg` 与上一备份日**业务语义**一致（对比前会丢掉行内时间戳、单独 `!`/空白行、显然 banner/密文重编码行） |
| `changed` | 有变更 | 归一化后仍有真变更（命令增删等）；`backup_change_summary` 为短摘要（行数增减 + 一句摘录），**不落全量 diff** |

HTML「巡检设备一览」备份列展示上述中文。登记表「配置备份」列读同一 `inspected[]` 字段（无 `analysis.json`
时才回退旧有/无）；缺当日仍标红，变更不改扣分。缺当日仍走既有 P1/P3 `backup_missing` 扣分，**不改扣分数字**。配置变更只可见、不另开风险行、不改健康设备率与设备分。空文件与非
`YYYY-MM-DD` 目录不参与「上一备份日」。对比在 `backup_continuity` 内归一化，**不改** `risk_engine` 扣分与登记表列映射。

## 计分

- 全网指标是**健康设备率**，不随设备总数变化（LAN-159，替代旧的全网累计扣分 `health_score`）：
  - `healthy_devices`：已巡检设备（`inspected[]`）中没有 P0–P2 风险行的台数。只有 P3 的设备算健康。
  - `healthy_rate`：`healthy_devices / inspected_count` 的整数百分比（向下取整，0–100）；当日无已巡检设备时为 `null`。
  - `inspected[].device_score`：100 减去**该设备自身**风险行的 `deduction` 之和，最低 0。用于设备档案与排序，不跨设备求和。
  - 实现在 `aion.health`，日报与驾驶舱共用。LAN-159 之前的 `analysis.json` 不改写；驾驶舱按同一定义从其
    `inspected[]` 与 `risks[]` 推算（缺 `inspected[]` 的早期文件显示为空）。新日报不再写 `health_score`。
- `risk_level`：有 P0 → `CRITICAL`；否则有 P1 → `HIGH`；否则有 P2 → `MEDIUM`；否则 `LOW`（含仅 P3 或无风险）。
- `parse_warnings`：JSON 损坏、缺关键文件、日志时间戳全部解析失败、环境段（温度/电源/风扇）有命令输出但解析为 0 项（`environment_unparsed`），或
  standard 成功但某分区（告警/Trap 缓冲/近期日志/电源/风扇/温度/NTP）未被实际读到（`command_failed`；分区读取哪些命令由
  parser 写在各 JSON 的 `inputs` 里，且必须是该分区实际读取的命令，含已经实现的回退）时的提示；**不参与 P0–P2 扣分**，也不影响健康设备率与设备分。
  输入命令全部 `ok=false` 会提示。回退链上，前面的命令若被解析器当成空，不能挡住后面的失败：解析器会改读下一条，下一条失败则该分区未评估。新采集的 meta 用 `nonblank`（`bool(text.strip())`）表示有没有非空白输出；只有空白时 `nonblank` 为 false，即使 `bytes` 大于 0。`bytes` 仍是实际 UTF-8 字节数，含义不变。旧 meta 没有 `nonblank` 时不按空白重解释，仍只看 `bytes`（为 0 才算空）；没有 `bytes` 时 `ok` 仍视为可用输入。
  解析器实际读到的命令若成功，即使输出为空或只有空白，也不提示（日志为空即无日志；空成功、仅空白，或 “There is no … information” 仍是无信息，不是失败）。
  环境段已经写了 `source` 时只发 `environment_unparsed`，不重复发 `command_failed`。
  H3C 风扇只读 `fan`（`environment` 是温度表，不是风扇回退）。H3C 电源在 `power` 为空时读 `power_supply`。Huawei 温度在
  `temperature` 为空、且 `health` 含温度行时读 `health`。只有 CPU/内存、没有温度行的 `health` 不是温度来源，也不写入该分区的
  `inputs`，因此不能挡住失败的 `temperature`。DPtech 电源/风扇在各自命令为空时读 `environment`。Huawei `trapbuffer` 单独记为
  `inputs.traps`，不是 `logbuffer` 或 `alarm_active` 的回退：这两条成功（包括输出为空）不能压掉 `trapbuffer` 失败；
  `trapbuffer` 本身成功但输出为空或只有空白时不提示。未读取的命令不得写入 `inputs`，否则一条成功的无关命令会压掉
  `command_failed`。HTML 以 P3 提示列出。登记表单独一列「解析提示」展示当日 `analysis.json` 中按 `device_id` 的短摘要；有内容标黄，无则空；**不并入风险/异常摘要，不改
  `risk_engine`**。仅有解析提示、无风险项的设备在 `inspected[].outcome` 记为 `parse_warning`（HTML 显示「解析待确认」），计入
  `counts.parse_warning_devices` 与 `charts.outcome` 的 `parse_warning` 切片，不计入 `ok_devices`；
  `ok` / `parse_warning` / `risk` 三者互斥（有风险即 `risk`），仍不扣分。
- 系列选择和 H3C 告警表布局以 `docs/profiles.md` 为准。这里只记未评估提示：被拒绝或空白的候选仍写入
  `inputs`。成功但不是告警表的输出不写入 `inputs`，记在 `foreign_commands`，不能当成 0 条告警。整条链都没有
  告警表时，拒绝或空白的候选与这些无效输出合成一条 `command_failed`：写明哪个候选执行失败、哪个成功但为空、
  哪个成功但不是告警表，不另发第二条，也不把仍有成功候选的链写成「全部失败」。
  H3C 告警 JSON 带 `alarm_outcome`。`rows` 是有数据行的告警表。`empty` 是明确无告警（`NO alarm` /
  `No alarm information.`）或有合法表头但没有数据行，这两种都是有效 0 条，不提示。`unevaluated` 表示整条链
  没有接受告警表：只有空白的成功候选，或主命令失败后回退也只有空白，都保留这一条未评估提示。没有该字段的
  旧数据和 Huawei / DPtech 仍用原来的覆盖规则，Huawei 空白 `alarm_active` 成功不提示。
- `capability_unsupported`（LAN-157）：某分区本应发 `command_failed`，但该分区读取的命令在 meta 里全都是
  `ok=false` 且 `unsupported: true` 时，改发这一条。`unsupported` 由采集写入，只用于被 CLI 拒绝、且型号系列与
  软件版本已登记为不支持的命令（登记见 `docs/profiles.md`）。文案写明「已确认不支持此项查询」、未评估、
  不得当作正常，并注明重采不会改变结果。超时、SSH 错误、未登记的版本，以及没有该字段的旧 meta，都仍是
  `command_failed`。链中还有成功但不是告警表的输出时，也仍是 `command_failed`。两种提示同属 P3 解析提示：
  不扣分，不影响健康设备率与设备分，设备 `outcome` 仍是 `parse_warning`，不计入正常。

## 跨日风险与资源趋势

对比**昨日** `reports/YYYY-MM-DD/analysis.json`（日历日 −1 天）。写入当日 `analysis.json` 的 `trend`，并给当日 `risks[]`
/ `inspected[]` 打标。运行时不调用模型。**不改**阈值与扣分公式。

| 情况 | 行为 |
| --- | --- |
| 昨日文件不存在、损坏或非对象 | `trend.available=false`，不做分类，**不失败**，仍写出正式日报 |
| 有昨日分析 | 按设备 + risk `code` 分类；端口类（`alarm_port_down` 等）再加口名（`ports` / `port`，口名经 `normalize_ifname`） |

分类写入 `trend.new` / `trend.continuing` / `trend.resolved`（中文标签：新增 / 历史未恢复 / 今日消失）：

- **新增**：今日有、昨日无同一键；风险表标「新增」
- **历史未恢复**（持续）：两侧都有；标「历史未恢复」或「连续 N 天」。`consecutive_days` = 昨日该行的 `consecutive_days` + 1，昨日无该字段则从 2
  起。年龄**只读**该字段与日报日期链，不读设备时钟、不写 `first_seen`
- **今日消失**：昨日有、今日无
- 端口 Down 按口拆开后，每一行的 `problem` 只写该行 `port` 和 `port_repeats` 里该口自己的次数，不复制带有其它端口的组级句子。昨日分析没有逐端口次数、又列了多个端口时，该行写「次数见明细」，不沿用组级句子里的数字。只有一个端口且原句没有其它端口时，保留原句。

CPU / 内存：当日 `inspected[]` 写 `cpu_percent` / `memory_percent`；昨日同设备有数值则写 `cpu_delta` /
`memory_delta`（百分点，保留 1 位）。昨日优先读 `inspected[]`，缺则回退 `top_cpu` / `top_memory`。无昨日数值则 delta 为空，不编造。有
delta 的设备列入 `trend.resources`。

HTML「跨日趋势」节展示三类风险与资源变化；风险表可有「趋势」列。登记表本项不增列。不做多日折线图，不改历史告警消除策略。

## 历史未恢复与设备记录时间

持续风险标「历史未恢复」或「连续 N 天」；新增仍标「新增」。年龄以采集机日报链为准（LAN-38 `consecutive_days`），**不采信**设备 NTP。

告警原文若能解出时间，仅展示为「设备记录时间」，不得用它当 first_seen 或改分类。

当日该设备有 `ntp_unsync`（或 `clock.json` `ntp_synchronized=false`）：不写出 `device_recorded_time`；HTML
注明「时钟不可靠（NTP 未对齐，不采信设备时间）」。未对齐**不影响** `consecutive_days`。

不改 `risk_engine` 扣分数字与等级，不消除历史告警，不改采集命令。

## HTML 呈现

主列：主机名、管理地址、厂商、角色。`device_id` 仅作主机名下小字，不作表头主列。
含：当日成果饼图/柱状图（inline SVG）、全部已巡检设备一览、跨日趋势（无昨日则说明跳过）、风险表（新增 / 历史未恢复 / 连续 N
天；设备记录时间或时钟不可靠）、网络健康（告警原文+扣分）。抬头 KPI 为健康设备率（「N/M 台无 P0–P2 风险」），设备一览带设备分列。
