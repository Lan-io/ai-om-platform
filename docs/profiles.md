# Profiles — AI-OM-Platform

**单一事实源**：采集 profile 的目标、命令边界、成功标准、解析策略。  
实现以代码为准；本文锁定约定。变更同步 CHANGELOG / PROGRESS。

## 决策摘要（2026-08-14）

| 项 | 结论 |
| --- | --- |
| basic | **冻结**当前实现，不再扩命令 |
| standard | Huawei 已实现（dev-02 CSS + dev-08 S5720）；H3C/DPtech 未实现 |
| deep | 占位，不实现 |
| Netmiko | **不引入**；会话层自研 Paramiko |
| ntc-templates | 仅 standard/deep 表格式可试点；basic 禁止；**T2 首版不引入** |
| Nornir | 暂缓 |
| 日志 | 活跃告警 + 限量 trap/log 采样；近 24h **解析侧**过滤；不做全量日志 |

资料：`资料库/迪普LSW6600交换机/` 已含 LSW 命令手册 v6.2.3 等。

---

## 三层划分

| 维度 | basic | standard | deep |
| --- | --- | --- | --- |
| 目标 | 每日保底：存活、身份、资源、配置备份 | 堆叠/主备、环境、告警、近期日志采样、时钟 | 专项深度 |
| 调度 | 每日默认 | 每日或工作日 | 按需 |
| required | 高 | **首版全部 optional**（避免机型差异拖垮） | 低 |
| 解析产物 | identity / resources / interfaces / config_backup | stack / environment / alarms / clock | 按场景 |
| 状态 | **已实现并冻结** | **Huawei 已实现（dev-02 CSS + dev-08 S5720）** | 未实现 |

### 成功标准（共用）

1. 单设备成功 = 该 profile 全部 `required=True` 命令成功。
2. optional 失败只记 `meta.commands[].error`，不拉低成功标志。
3. **空输出但 CLI 接受**（如 `display alarm active` 无告警）= **成功**，解析为 count=0，禁止当失败。
4. basic 禁止再扩命令；能力差异用 optional 放在 standard。
5. 同一天可跑多 profile；目录 `data/YYYY-MM-DD/<device-id>/`，文件名区分 profile 产物。meta 真源为 `meta_<profile>.json`，batch 为 `summary_<profile>.json`。

---

## basic（冻结）

与 `src/aion/profiles/basic.py` 一致。**禁止再增加命令。**  
解析：`parsers/*_basic.py`。basic **禁止** ntc-templates。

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

`stack.json` / `environment.json` / `alarms.json` / `clock.json` / `meta_standard.json`（真源）+ `meta.json`（本次兼容）

### Huawei（dev-02 S12700E + dev-08 S5720 点名锁定）

对照表与 raw：

- CSS：`tests/fixtures/huawei_s12700e_standard/PROBE_RESULTS.md`
- 接入 iStack：`tests/fixtures/huawei_s5720_standard/PROBE_RESULTS.md`

**全部 `required=no`。** 禁止按 hostname/IP 写死；主命令 + 回退命令均为 optional，解析择优。

| name | command（首版应采集） | required | 说明 |
| --- | --- | --- | --- |
| device | `display device` | no | 板卡/槽位 |
| stack | `display stack` | no | **S5720 iStack 可用**；S12700E unrecognized |
| css_status | `display css status` | no | **S12700E CSS 有效**；S5720 unrecognized |
| power | `display power` | no | S5720 LI 可能仅回 `no power information` |
| fan | `display fan` | no | S12700E：`FAN1`；S5720：Slot/FanID |
| environment | `display environment` | no | 两台均不可用（incomplete / unrecognized） |
| temperature | `display temperature all` | no | 两台均可用；S5720 sensor 列为 NA |
| health | `display health` | no | S12700E 可用；S5720 unrecognized |
| alarm_active | `display alarm active` | no | **空输出 = 0 条 = 成功**；S5720 可有结构化告警行 |
| trapbuffer | `display trapbuffer size 50` | no | size 可用；勿无全量 |
| logbuffer | `display logbuffer size 50` | no | **无 starttime**；近 24h 解析侧过滤 |
| clock | `display clock` | no | |
| ntp | `display ntp status` | no | |
| ntp_service | `display ntp-service status` | no | 回退；两台均可用 |

### 禁止采集

- `display environment version`（CAN 版本，非环境）
- `display alarm information`（告警字典，体量过大）

### required/optional 同步结论

- 首版 **全部 optional**：跨 switch/FW/WLC、有无 CSS/iStack、有无温度命令时不得拖垮整机成功标志。
- 后续若对「仅堆叠核心」单独收紧 required，须另开决策，不得在 T2 擅自把上述改为 required=yes。

### H3C / DPtech draft

仍为 draft，**本轮不实现**。点名后再收紧。命令候选见历史；DPtech 对照 `资料库/迪普LSW6600交换机/`。

### 实现顺序

1. ~~dev-02 点名~~（完成）
2. ~~**T2**：`profiles/standard.py` + `parsers/huawei_standard.py` + CLI + fixtures 单测 + dev-02 实机~~（2026-08-14 完成）
3. ~~同厂商第二台（dev-08 S5720）~~（2026-08-14 完成，见 `tests/fixtures/huawei_s5720_standard/`）
4. H3C → DPtech standard 点名

---

## deep（占位）

不实现。

---

## 解析与 ntc-templates

T2 首版：**纯自研**解析，不引入 ntc。后续仅表格式稳定命令可试点。

---

## 会话层

不引入 Netmiko。保持 `src/aion/ssh/`。

---

## 相关路径

- `src/aion/profiles/basic.py` / `src/aion/profiles/standard.py`
- `src/aion/parsers/huawei_standard.py`
- `tests/fixtures/huawei_s12700e_standard/` / `tests/fixtures/huawei_s5720_standard/`
- `docs/conventions.md` / `PROGRESS.md`
