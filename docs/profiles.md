# Profiles — AI-OM-Platform

**单一事实源**：采集 profile 的目标、命令边界、成功标准、解析策略。  
实现以代码为准；本文锁定约定。变更同步 CHANGELOG / PROGRESS。

## 决策摘要（2026-08-14；ntc / 会话层于 2026-08-17 P3T1 书面关闭）

| 项 | 结论 |
| --- | --- |
| basic | **冻结**当前实现，不再扩命令 |
| standard | Huawei + H3C + DPtech LSW + ADX 已实现 |
| deep | 占位，不实现 |
| Netmiko | **不引入**；会话层自研 Paramiko |
| ntc-templates | **不引入**；basic / standard / deep 均不采用。三厂商（含 DPtech）输出差异大，现有解析已自研覆盖 |
| 厂商分发 | **R1 注册表**：`src/aion/vendors/`（`supports` / `commands` / `parse`）；命令表仍在 `profiles/`，不新增厂商 |
| Nornir | 暂缓 |
| 日志 | 活跃告警 + 限量 trap/log 采样；近 24h **解析侧**过滤；不做全量日志 |

资料：`资料库/迪普LSW6600交换机/` 已含 LSW 命令手册 v6.2.3 等；ADX 运维手册 v5.0 在 `资料库/`。

---

## 三层划分

| 维度 | basic | standard | deep |
| --- | --- | --- | --- |
| 目标 | 每日保底：存活、身份、资源、配置备份 | 堆叠/主备、环境、告警、近期日志采样、时钟 | 专项深度 |
| 调度 | 每日默认 | 每日或工作日 | 按需 |
| required | 高 | **首版全部 optional**（避免机型差异拖垮） | 低 |
| 解析产物 | identity / resources / interfaces / config_backup | stack / environment / alarms / clock | 按场景 |
| 状态 | **已实现并冻结** | **Huawei + H3C + DPtech LSW + ADX 已实现** | 未实现 |

### 成功标准（共用）

1. 单设备成功 = 该 profile 全部 `required=True` 命令成功。
2. optional 失败只记 `meta.commands[].error`，不拉低成功标志。
3. **空输出但 CLI 接受**（如 `display alarm active` 无告警）= **成功**，解析为 count=0，禁止当失败。
4. basic 禁止再扩命令；能力差异用 optional 放在 standard。
5. 同一天可跑多 profile；目录 `data/YYYY-MM-DD/<device-id>/`，文件名区分 profile 产物。meta 真源为 `meta_<profile>.json`，batch 为 `summary_<profile>.json`。

---

## basic（冻结）

与 `src/aion/profiles/basic.py` 一致。**禁止再增加命令。**  
解析：`parsers/*_basic.py`（自研）。厂商分发走 `src/aion/vendors/` 注册表，不改命令表。

（命令表略，见代码与历史版本；Huawei / H3C / DPtech 已全量跑通。）

---

## standard

### 覆盖目标

堆叠/主备、电源/风扇/温度、活跃告警、限量 log/trap 采样、时钟与 NTP。

### 不做

全量 logfile、`display alarm information`（告警字典）、邻居/路由/光模块（deep）。

### 日志策略

- 采：`display trapbuffer size 50`、`display logbuffer size 50`（无 size 则回退无参，仍 optional）
- 近 24h：解析侧按行内时间戳过滤；无时间戳则 `time_filter: none`
- 不保证 buffer 覆盖满 24h

### 输出文件（实现时）

`stack.json` / `environment.json` / `alarms.json` / `clock.json` / `meta_standard.json`（真源）+
`meta.json`（本次兼容）

### Huawei（dev-02 S12700E + dev-08 S5720 点名锁定）

对照表与 raw：

- CSS：`tests/fixtures/huawei_s12700e_standard/PROBE_RESULTS.md`
- 接入 iStack：`tests/fixtures/huawei_s5720_standard/PROBE_RESULTS.md`

**全部 `required=no`。** 禁止按 hostname/IP 写死；主命令 + 回退命令均为 optional，解析优先主命令，仅在主命令为空时才读回退命令（Huawei 温度另需回退输出含温度行，见 `docs/reporting.md`）。

| name | command（首版应采集） | required | 说明 |
| --- | --- | --- | --- |
| device | `display device` | no | 板卡/槽位 |
| stack | `display stack` | no | **S5720 iStack 可用**；S12700E unrecognized |
| css_status | `display css status` | no | **S12700E CSS 有效**；S5720 unrecognized |
| power | `display power` | no | S5720 LI 可能仅回 `no power information` |
| fan | `display fan` | no | S12700E：`FAN1`；S5720：Slot/FanID |
| environment | `display environment` | no | 两台均不可用（incomplete / unrecognized） |
| temperature | `display temperature all` | no | 两台参考交换机可用；S5720 sensor 列为 NA。USG9560 见下方系列替换 |
| health | `display health` | no | S12700E 可用；S5720 unrecognized；温度回退，仅当输出含温度行 |
| alarm_active | `display alarm active` | no | **空输出 = 0 条 = 成功**；S5720 可有结构化告警行 |
| trapbuffer | `display trapbuffer size 50` | no | size 可用；勿无全量 |
| logbuffer | `display logbuffer size 50` | no | **无 starttime**；近 24h 解析侧过滤 |
| clock | `display clock` | no | |
| ntp | `display ntp status` | no | |
| ntp_service | `display ntp-service status` | no | 回退；两台均可用 |

USG9560 软件 V500R001C60SPC500 不接受 `display temperature all`
（too many parameters）。只有同一天 basic `identity.json` 的 `software_version`
含有令牌 `V500R001C60SPC500` 时，该系列才采集 `display temperature`（无 `all`）。
现场身份串是 `5.160 (USG9560 V500R001C60SPC500)`。没有身份文件、空版本或其他版本
保持 `display temperature all`。输出为槽位传感器表，当前温度在 Temp 列。
`display health` 在该系列仍是 CPU/内存表，不是温度来源。`display environment`
仍为 unrecognized。选择依据是厂商、库存型号里的系列词（`USG9560`，也匹配
`Secospace USG9560`）和该软件令牌，不是 device id、主机名或地址。
未登记型号继续使用 `display temperature all`；该命令失败且没有温度行时，温度仍报未评估。
`verified_software` 为空时不匹配任何软件版本，缺少身份或版本对不上时也不换成系列命令。
系列配置里的 `replaces` 只替换该分区已声明 `section` 的逻辑命令。目标写错、目标不存在，
或目标属于别的分区（例如告警配置去替换 `logbuffer`）时，命令表保持原样，不追加这条命令。
新逻辑名如果已经是另一条命令的名字（例如把 `alarm` 改名为 `logbuffer`），命令表同样保持原样，
不会出现两个同名逻辑命令。只有解析器声明会读取改名后候选的分区才允许把逻辑名改成另一个名字。这张表的主人是
`h3c_plumbed_inputs()`，当前只有 H3C 活跃告警。采集侧向厂商插件要这张表，不再另存一份。
解析器读不到的分区如果被写进这张表，选命令时直接报错，不会先把原命令换掉。
其他分区的 `replaces` 只能更换 CLI 字符串，逻辑名必须保持不变；改名会被拒绝，原命令和该分区的未评估提示都还在。
错误的系列登记因此不能删掉另一分区的采集，也不能压掉该分区的未评估提示。
回归夹具 `tests/fixtures/huawei_usg9560_standard/temperature.txt` 是 2026-10-22 14:11:27
只读探测保存的 `display temperature` 全文。Git 对象为 120 行 LF，61 条 NORMAL 传感器，`abnormal` 为 0。
检出可能改写行尾，回归比较的是换行归一化后的文本，不要求原始 CRLF 字节相同。
没有删节，也不是按解析器手写的。当日定时采集里只有被拒绝的 `display temperature all`。
Slot1/4/5/9/10/11 是宽表头加 63 个减号；SlotID18/19 是窄表头加 65 个减号；SlotID16/17 只有槽位标题。
这些差异都在原文里。之后落盘的同命令文本只改了时间戳和少数 Temp 数值，表头、分隔线和列间距不变。

### 禁止采集

- `display environment version`（CAN 版本，非环境）
- `display alarm information`（告警字典，体量过大）

### required/optional 同步结论

- 首版 **全部 optional**：跨 switch/FW/WLC、有无 CSS/iStack、有无温度命令时不得拖垮整机成功标志。
- 后续若对「仅堆叠核心」单独收紧 required，须另开决策，不得在 T2 擅自把上述改为 required=yes。

### H3C（dev-01 S10506 已实现，2026-08-14）

对照表与 raw：`tests/fixtures/h3c_s10506_standard/PROBE_RESULTS.md`。  
代码：`src/aion/profiles/standard.py` + `src/aion/parsers/h3c_standard.py`。  
**全部 optional**。禁止按 hostname/IP 写死。IRF 映射到 `stack.json`（`stack_type=irf`）。

| name | command（点名锁定） | required | 说明 |
| --- | --- | --- | --- |
| device | `display device` | no | 槽位/MPU 主备 |
| irf | `display irf configuration` | no | `display irf` 本机 incomplete，仅补全 `configuration`；topology/link/member unrecognized |
| power | `display power` | no | 本机可用；回退 `display power-supply`（T5 实机亦可用） |
| fan | `display fan` | no | 本机一行 `Fan Frame 0 State: Normal`；S5120-EI / S5130S 为多行块 `FAN n` + `State : X` |
| environment | `display environment` | no | **温度表直接可用**（与 Huawei 两台均不可用不同） |
| alarm | `display alarm` | no | 短表/INFO；空或仅 INFO = 成功。**禁止** `display alarm information` |
| logbuffer | `display logbuffer size 50` | no | size 可用；**无 starttime**；近 24h 解析侧过滤 |
| clock | `display clock` | no | `HH:MM:SS bj Fri MM/DD/YYYY` |
| ntp | `display ntp status` | no | 本机可用；回退 `display ntp-service status`（T5 实机亦可用） |

**禁止采集**：全量 logfile、告警字典。  
**trapbuffer**：P2T5 再点 `display trapbuffer` / `size 50` → unrecognized，**不纳入**命令表。

S5120-EI Comware 5.20 Release 2202P06、S5120-SI Release 1513P62、S5130S-HI Release 6113
对 `display alarm` 返回 unrecognized。S5120-EI Release 2210 手册里的 `display alarm`
是当前告警，但不适用于 2202。Release 2208 信息中心的 `display trapbuffer` 是历史 Trap
缓冲，不是当前告警，不作为回退。这三族的活跃告警因此保持未评估。只有再登记并核对过的
系列，才可以在 `alarm` 之后追加当前告警候选。被拒绝或空白的候选仍写入 `inputs`。

**已确认不支持（LAN-157）**：这三个版本的官方命令手册里没有任何当前告警命令：S5120-EI
Release 2202 和 S5120-SI Release 1513 的 Fundamentals Command Reference（Device Management），
以及 S5130S-HI R612x / R63xx 的 Command Index。手册里带 alarm 的只有两条，都不是设备告警表，不作为候选：
`display transceiver alarm`（光模块）和 `display rmon alarm`（用户配置的 RMON 阈值）。
`display alarm current`、`display current-alarm` 不在任何手册中。三族登记在
`profiles/capabilities.py` 的 `ConfirmedUnsupported`（型号系列 token + 软件版本 token：
`S5120` + `2202P06`、`S5120` + `1513P62`、`S5130S` + `6113`；逻辑命令 `alarm`）。
登记**不改命令表**：采集照常执行 `display alarm`，raw 每天保留拒绝原文。只有命令被 CLI 拒绝、
且命中登记时，`meta_standard.json` 中该行才写 `unsupported: true`。超时或 SSH 错误不打标。
版本变化后登记不再命中。拒绝原文 fixture：三族目录下的 `alarm.txt`。
没有 `Slot … Level Info` 表头（含多机框 `Chassis Slot CPU Level Info`）、也不是
`NO alarm` 的成功输出不是告警表：不写入 `inputs`，并在整条链都没有告警表时保持未评估。
单条生产 `alarm` 命令也走同一判定。表头行本身不记成告警。`Info:`、`Info.` 这类标点后缀不是
表头词：该输出不是告警表，保持未评估，不让整台 Standard 解析失败。数据行按该表头的列读取
（`Slot Level Info` 三列、`Slot CPU Level Info` 四列、`Chassis Slot CPU Level Info` 五列），
级别词位置随表头确定，多机框 `max_severity` 正常赋值。多机框夹具是 2026-10-22
S9810 `display alarm` 的脱敏原文（`tests/fixtures/h3c_s9810_standard/alarm.txt`）：
表头不计入，数据行 1 条，级别 `ERROR`（`Chassis 2 power 4 is faulty.`）。
行必须填满全部列，级别列之前的字段必须是
机框号（数字）或槽位 / CPU（数字或 `-`），且级别是已知严重级别词，才计入。普通 Info 续行即使含
`ERROR`、`WARNING`、`CRITICAL` 也不计入，不增加条数，也不抬高 `max_severity`。有表头但没有一行能对上列、
又有其他文本时，视为行无法解析：不写入 `inputs`，不当成 0 条，后续候选仍可提供告警表。
`No alarm information.` 是有效的 0 条。

### DPtech LSW（dev-05 LSW6600 已实现，2026-08-16）

对照表与 raw：`tests/fixtures/dptech_lsw6600_standard/PROBE_RESULTS.md`。  
代码：`src/aion/profiles/standard.py` + `src/aion/parsers/dptech_standard.py`。  
**仅 `device_type=switch`**。ADX 见下方独立段，禁止把 ADX 并入本表。  
**全部 optional**。禁止按 hostname/IP 写死。VSM 映射到 `stack.json`（`stack_type=vsm`）。

| name | command（点名锁定） | required | 说明 |
| --- | --- | --- | --- |
| device | `show device` | no | 双框槽位 |
| stack | `show vsm` | no | VSM master/slave |
| power | `show environment power` | no | 无独立 `show power` |
| fan | `show environment fan` | no | 无独立 `show fan` |
| environment | `show environment` | no | 温度+风扇+电源综合；亦可 `show environment temperature` |
| log | `show logging syslog recent 50` | no | 手册限量（缺省 25）。**勿** `show logging`（仅统计）；禁止 TFTP 导出 |
| clock | `show clock` | no | `Sun Aug 16 20:52:44 2026 GMT +8:00` |
| ntp | `show ntp status` | no | |

**不纳入**：独立 `show alarm`（手册无、实机 Unknown command）。近期异常从 syslog recent 的 Critical/Warnings 采样。

### DPtech ADX（dev-03 ADX3000 已实现，2026-08-17）

对照表与 raw：`tests/fixtures/dptech_adx3000_standard/PROBE_RESULTS.md`。  
代码：`src/aion/profiles/standard.py` + `src/aion/parsers/dptech_standard.py`。  
**`device_type=loadbalancer`**。`supports_standard_profile` 为 True。  
**全部 optional**。禁止按 hostname/IP 写死。**禁止**把下表并入 LSW 命令表。

主备是 **静默双机 hotbackup**，不是 VSM。映射到 `stack.json`（`stack_type=hotbackup`）。  
无独立 alarm：`active_count=0`。NTP 允许 unsynchronized。

| name | command（点名锁定） | required | 说明 |
| --- | --- | --- | --- |
| device | `show device` | no | Slot 0 DP1GEXM / Slot 1 SEC-SSD。`show slot information` 本机 unknown |
| ha | `show hotbackup state` | no | silence / master；后续实现勿套 LSW `show vsm` |
| ha_config | `show hotbackup configuration` | no | 心跳/同步口、静默口、trackip |
| power | `show environment power` | no | 无独立 `show power` |
| fan | `show environment fan` | no | 无独立 `show fan` |
| environment | `show environment` | no | 温度+风扇+电源+CF-card |
| log | `show logging syslog recent 50` | no | 手册限量（缺省 25）。**勿** `show logging`（仅统计）；禁止 TFTP 导出 |
| clock | `show clock` | no | `Sun Aug 16 23:35:20 2026 GMT +8:00` |
| ntp | `show ntp status` | no | 命令可用；本机 unsynchronized / stratum 16。`show ntp` unknown |

**不纳入**：`show vsm` / `show stack`；独立 `show alarm`（手册无、实机 Unknown command）。近期异常从 syslog recent 的
Critical/Warnings 采样。

### 实现顺序

1. ~~dev-02 点名~~（完成）
2. ~~**T2**：Huawei standard 最小闭环~~（完成）
3. ~~同厂商第二台（dev-08 S5720）~~（完成）
4. ~~H3C standard 点名（dev-01）~~（完成）
5. ~~H3C standard 实现（dev-01）~~（P2T5 完成）
6. ~~DPtech LSW standard 点名（dev-05）~~（完成）
7. ~~DPtech LSW standard 实现（dev-05）~~（P2T7 完成；仅 switch）
8. ~~ADX standard 点名（dev-03）~~（P2T8 完成）
9. ~~ADX standard 实现（dev-03）~~（P2T9 完成；独立表，勿并入 LSW）

---

## deep（占位）

不实现。

---

## 解析策略

**纯自研**解析（`parsers/*_basic.py` / `parsers/*_standard.py`）。**不引入 ntc-templates**：Huawei / H3C /
DPtech（含 ADX）输出格式差异大，该库覆盖不了本机机型，引入后仍要做 schema 映射并增加依赖。

---

## 会话层

不引入 Netmiko。保持 `src/aion/ssh/`。

---

## 相关路径

- `src/aion/profiles/basic.py` / `src/aion/profiles/standard.py`
- `src/aion/parsers/huawei_standard.py` / `src/aion/parsers/h3c_standard.py` /
  `src/aion/parsers/dptech_standard.py`
- `tests/fixtures/huawei_s12700e_standard/` / `tests/fixtures/huawei_s5720_standard/` /
  `tests/fixtures/h3c_s10506_standard/` / `tests/fixtures/dptech_lsw6600_standard/` /
  `tests/fixtures/dptech_adx3000_standard/`
- `scripts/probe_dptech_adx_standard.py`（ADX 点名；不改 collect）
- `scripts/generate_daily_report.py`（日报；只读 data/；正式产物 HTML + analysis.json）
- `docs/reporting.md`（风险规则与计分）
- `docs/conventions.md` / `PROGRESS.md`
