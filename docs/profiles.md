# Profiles — AI-OM-Platform

**单一事实源**：采集 profile 的目标、命令边界、成功标准、解析策略。  
实现以代码为准；本文锁定约定。变更同步 CHANGELOG / PROGRESS。

## 决策摘要（2026-08-14）

| 项 | 结论 |
| --- | --- |
| basic | **冻结**当前实现，不再扩命令 |
| standard | 下一阶段主跑；命令表见下文（实机验证前均为 draft） |
| deep | 占位，不实现 |
| Netmiko | **不引入**；会话层自研 Paramiko |
| ntc-templates | 仅 standard/deep 表格式命令可试点；basic 禁止 |
| Nornir | 暂缓 |
| 日志 | standard **纳入**「活跃告警 + 近期日志采样」；**不做**全量日志导出；近 1 天用解析侧时间戳过滤（见下） |

资料：`资料库/迪普LSW6600交换机/` 已含命令手册 v6.2.3、典型配置手册 v7.0、用户手册 v6.1，DPtech 命令以手册 + 实机为准。

---

## 三层划分

| 维度 | basic | standard | deep |
| --- | --- | --- | --- |
| 目标 | 每日保底：存活、身份、资源、配置备份 | 日常可行动：堆叠/主备、环境、告警、近期日志采样、时钟 | 专项深度（邻居/路由/会话/光模块等） |
| 调度 | 每日默认 | 每日或工作日（可与 basic 同跑） | 按需 |
| 命令规模 | 已冻结 6～8 条 | 约 8～14 条（vendor + 可选 device_type） | 不设上限 |
| required | 高 | 低～中（多数 optional，避免拖垮） | 低 |
| 解析产物 | identity / resources / interfaces / config_backup | stack / environment / alarms（含 log 采样）/ clock | 按场景 |
| 状态 | **已实现并冻结** | **Huawei S12700E 已点名；代码未实现** | 未实现 |

### 成功标准（共用）

1. 单设备成功 = 该 profile 全部 `required=True` 命令成功。
2. optional 失败只记 `meta.commands[].error`，不拉低成功标志。
3. 批量成功 = 所有应采设备该 profile 均成功。
4. basic **禁止**再增加「设备支持时」类模糊 required；能力差异用 optional，放在 standard。
5. 同一天可跑多 profile；JSON 文件名区分，目录仍为 `data/YYYY-MM-DD/<device-id>/`。

---

## basic（冻结）

与 `src/aion/profiles/basic.py` 一致。**禁止再增加命令。**

覆盖：身份、CPU/内存、接口概况、配置备份。  
**不含**：告警、堆叠、环境、日志、时钟（归 standard）。

### 命令（已锁定）

#### Huawei（switch / firewall / wlc 共用）

| name | command | required |
| --- | --- | --- |
| version | display version | yes |
| esn | display esn | no |
| cpu | display cpu-usage | yes |
| memory | display memory-usage | yes |
| interface_brief | display interface brief | yes |
| current_configuration | display current-configuration | yes（is_config） |

#### H3C

| name | command | required |
| --- | --- | --- |
| version | display version | yes |
| device_manuinfo | display device manuinfo | no |
| cpu | display cpu-usage | yes |
| memory | display memory | yes |
| interface_brief | display interface brief | no（CMW7） |
| brief_interface | display brief interface | no（CMW5；解析择优） |
| current_configuration | display current-configuration | yes（is_config） |

#### DPtech

| name | command | required |
| --- | --- | --- |
| version | show version | yes |
| device_manuinfo | show device manuinfo | no |
| cpu | show cpu-usage | yes |
| memory | show memory | yes |
| interface_brief | show ip interface brief | yes |
| interface_status | show interface status | no（仅 switch） |
| current_configuration | show running-config | yes（is_config） |

解析：`parsers/*_basic.py`。basic **禁止** ntc-templates。

---

## standard（修订 draft）

### 覆盖目标

1. **堆叠 / 主备 / 成员**（stack）
2. **环境**：电源、风扇、温度（environment）
3. **告警**：当前活跃告警摘要（alarms.active）
4. **近期日志采样**：限量 buffer/trap 输出 + 尽量按时间戳筛近 24h（alarms.recent_logs）
5. **时钟**：设备时间 / NTP 是否同步（clock）——与日志时间可信度直接相关

### 刻意不纳入 standard（放 deep 或永不做）

- 全量日志文件导出、按模块拉几天日志（体积大、超时、厂商命令不一致）
- LLDP/邻居全表、路由表、会话表、光模块诊断、无线 AP 列表
- 接口逐端口详细 counters（brief 已在 basic；深挖归 deep）

### 日志策略（硬规则）

| 原则 | 说明 |
| --- | --- |
| 采集什么 | **活跃告警命令** + **日志/trap 缓冲区限量采样**（如 size 50～100，以实机可接受为准） |
| 「近 1 天」如何实现 | **优先**用设备支持的时间/条数参数；**否则**采集限量 raw 后，在解析侧按行内时间戳过滤 `now-24h`；滤不出则保留采样条数与原文摘要，字段标 `time_filter: none` |
| 不做 | 不拉 flash 上全部 logfile、不 FTP 下日志包、不保证 buffer 一定覆盖满 24h（高流量设备会冲刷） |
| 超时 | 日志类命令使用与 config 类似或略短的超时；失败为 optional |
| 输出 | `alarms.json`：`active_count` / `max_severity` / `active_sample[]` / `recent_log_count` / `recent_log_last_24h_count` / `recent_log_sample[]` |

难度：**可控**。采集低～中；「严格日历日」全覆盖不可承诺；解析侧过滤中等，按厂商时间戳格式迭代即可。

### 输出文件（实现时）

- `stack.json`
- `environment.json`
- `alarms.json`（含 recent log 采样）
- `clock.json`
- `meta.json`（`profile: standard`）

### Huawei draft

| name | command | required | 说明 |
| --- | --- | --- | --- |
| device | display device | no | 板卡/槽位 |
| stack | display stack | no | 无堆叠则 reject，保持 optional。**S12700E CSS**：`display stack` unrecognized，改用 `display css status` |
| power | display power | no | 部分机型 `display device power`。S12700E：`display power` 可用 |
| fan | display fan | no | S12700E 可用 |
| environment | display environment | no | 温度。**S12700E**：`display environment` 仅补全到 `version`（CAN 版本，勿采）；改用 `display temperature all` |
| health | display health | no | 部分机型综合健康。S12700E 可用（电压+温+电+风扇+CPU/内存，约 20KB，与上列重叠，次优先） |
| alarm_active | display alarm active | no | **活跃告警，优先**。S12700E：命令接受，空输出 = 无告警（勿当失败）。勿采 `display alarm information`（告警字典，体量过大） |
| trapbuffer | display trapbuffer size 50 | no | 条数可调；无 size 语法则 `display trapbuffer`。S12700E：size 50 可用 |
| logbuffer | display logbuffer size 50 | no | 部分版本支持 starttime；无则 size/默认。**S12700E 无 starttime**，近 24h 走解析侧过滤 |
| clock | display clock | no | 设备当前时间。S12700E：`YYYY-MM-DD HH:MM:SS+08:00` |
| ntp | display ntp status | no | 或 `display ntp-service status`；无则 optional 失败。S12700E：`display ntp status` 可用 |

#### dev-02（S12700E-8 CSS）点名 2026-08-14

对照表与 raw：`tests/fixtures/huawei_s12700e_standard/PROBE_RESULTS.md`。T2 实现时按上表分流，禁止按 hostname 写死。

### H3C draft

| name | command | required | 说明 |
| --- | --- | --- | --- |
| device | display device | no | |
| irf | display irf | no | 非 IRF 则 optional |
| power | display power | no | 或 `display power-supply` |
| fan | display fan | no | |
| environment | display environment | no | |
| alarm | display alarm | no | 活跃/告警摘要 |
| logbuffer | display logbuffer | no | 可加 size（视版本） |
| clock | display clock | no | |
| ntp | display ntp status | no | 语法以实机为准 |

CMW5/7 可用性可能不同；双命令 optional、解析择优（与 basic 同一策略）。

### DPtech draft

以 `资料库/迪普LSW6600交换机/` 手册为准，**全部 optional**，点名验证后收紧。候选名（实机/手册最终裁定）：

| name | command（候选） | 说明 |
| --- | --- | --- |
| device | show device | 板卡/框/VSM |
| power | show power | |
| fan | show fan | |
| environment | show environment | 或手册中的温度命令 |
| alarm | show alarm | 以手册为准 |
| log | show log | 或 `show logging` / 手册等价；**必须限量** |
| clock | show clock | |
| ntp | show ntp status | 若存在 |

ADX 与 LSW 命令可能不一致，按 `device_type` 分表，禁止按 hostname 写死。

### standard 是否「够用」

对**每日可行动巡检**够用：堆叠异常、电源风扇、活跃告警、近期异常日志采样、时间不同步，已覆盖运维高频点。  
再加邻居/路由/光模块会膨胀 standard，且与 deep 边界模糊——**不加**。

### 实现顺序

1. ~~dev-02 点名验证 Huawei 表 → fixtures~~（2026-08-14 完成，见 `tests/fixtures/huawei_s12700e_standard/`）  
2. `profiles/standard.py` + `parsers/huawei_standard.py` 最小 schema  
3. CLI `--profile standard`；basic 回归  
4. 同厂商第二台 → H3C → DPtech（对照 LSW 手册）  
5. 日志时间过滤与 ntp/clock 字段在解析中迭代，不阻塞首版落地  

---

## deep（占位）

不实现。候选：LLDP、路由/ARP/MAC 规模、会话与策略、光模块、无线 AP 列表、接口详细 counters。

---

## 解析与 ntc-templates

**可用 ntc 的条件（同时满足）**：表格式、模板可用或自建 fixtures 绿、仅 standard/deep、结果经项目 schema 映射。  
**必须自研**：basic 全部、DPtech、叙述型/跨命令拼装、模板匹配差。  
入口：`parse_<vendor>_<profile>` 内部可选 ntc，失败回退；`collect.py` 不直接依赖 ntc。basic 零依赖。

---

## 会话层

不引入 Netmiko。保持 `src/aion/ssh/`。

---

## 相关路径

- 代码：`src/aion/profiles/basic.py`（standard 待建）
- 解析：`src/aion/parsers/*_basic.py`
- CLI/目录/密钥：`docs/conventions.md`
- 进度：`PROGRESS.md`
- 迪普手册：`资料库/迪普LSW6600交换机/`
