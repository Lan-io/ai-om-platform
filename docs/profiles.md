# Profiles — AI-OM-Platform

单一事实源：采集 profile 的目标、命令边界、成功标准与解析策略。  
实现以代码为准；本文锁定约定。变更须同步 CHANGELOG / PROGRESS。

**决策锁定（2026-08-14）**

- **basic**：以当前实现冻结，不再扩命令。
- **standard**：下一阶段主跑；命令表见下文初稿（实机验证前均为 draft）。
- **deep**：仅占位，不实现。
- **Netmiko**：放弃引入；会话层保持自研 Paramiko 客户端。
- **ntc-templates**：允许在 standard/deep 的表格式命令上试点；basic 路径禁止依赖。分流规则见下文。
- **Nornir**：暂不考虑并行，后续再评估。

---

## 三层划分（硬规则）

| 维度 | basic | standard | deep |
| --- | --- | --- | --- |
| 目标 | 每日保底：存活、身份、资源、配置备份 | 日常可行动：堆叠/主备、环境、告警摘要 | 专项：邻居、路由、会话、光模块等 |
| 调度 | 每日默认 | 每日或工作日（可与 basic 同跑） | 按需 / 周 / 故障 |
| 命令规模 | 已冻结 6～8 条 | 约 8～15 条（按 vendor + 可选 device_type） | 不设上限 |
| required | 高（身份/资源/配置） | 中（核心 optional 居多，避免拖垮） | 低 |
| 解析 | 轻量 identity / resources / interfaces + config 落盘 | stack / environment / alarms 等结构化摘要 | 深度结构化或原样保留 |
| 实现状态 | **已实现并冻结** | **命令表 draft，代码未实现** | 未实现 |

### 成功标准（所有 profile 共用）

1. **单设备 profile 成功** = 该 profile 下所有 `required=True` 命令均成功（CLI 未 reject、有有效输出）。
2. `required=False` 失败只写入 `meta.commands[].error`，不拉低设备成功标志。
3. **批量成功** = 所有应采设备该 profile 均成功。
4. 禁止在 basic 命令表中增加「设备支持时」的模糊 required 项；能力差异用 optional 表达，且放在 standard。
5. 同一天可先后跑多个 profile；结构化结果用不同 json 文件名区分，目录仍为 `data/YYYY-MM-DD/<device-id>/`。

---

## basic（冻结）

与 `src/aion/profiles/basic.py` 一致，**禁止再增加命令**。

### 覆盖内容

- 设备身份：主机名、型号、软件版本、序列号、uptime
- 资源状态：CPU、内存使用率
- 接口概况：总数 / up / down / admin_down 等摘要
- 配置备份：当前运行配置 → `backups/` + `config_backup.json`

**明确不包含**（已从旧文档移除）：告警、堆叠、环境（电源/风扇/温度）。这些属 standard。

### 命令（实现已锁定）

**Huawei**（switch / firewall / wlc 共用，不按 hostname/IP 分叉）

| name | command | required | 备注 |
| --- | --- | --- | --- |
| version | display version | yes | |
| esn | display esn | no | |
| cpu | display cpu-usage | yes | |
| memory | display memory-usage | yes | |
| interface_brief | display interface brief | yes | |
| current_configuration | display current-configuration | yes | is_config |

**H3C**

| name | command | required | 备注 |
| --- | --- | --- | --- |
| version | display version | yes | |
| device_manuinfo | display device manuinfo | no | |
| cpu | display cpu-usage | yes | |
| memory | display memory | yes | |
| interface_brief | display interface brief | no | CMW7 |
| brief_interface | display brief interface | no | CMW5；解析择优 |
| current_configuration | display current-configuration | yes | is_config |

**DPtech**

| name | command | required | 备注 |
| --- | --- | --- | --- |
| version | show version | yes | |
| device_manuinfo | show device manuinfo | no | |
| cpu | show cpu-usage | yes | |
| memory | show memory | yes | |
| interface_brief | show ip interface brief | yes | |
| interface_status | show interface status | no | 仅 `device_type=switch` |
| current_configuration | show running-config | yes | is_config |

解析：`parsers/{huawei,h3c,dptech}_basic.py`。basic **禁止**依赖 ntc-templates。

---

## standard（命令表初稿）

目标：堆叠/成员、环境（电源/风扇/温度）、告警摘要。  
**全部命令在写入 `profiles/standard.py` 前须实机点名验证**；下列为 draft，required 以验证结果再定（初稿默认多为 optional，避免未支持命令拖垮采集）。

输出建议（实现时）：

- `stack.json` — 堆叠/IRF/VSM/主备成员
- `environment.json` — power / fan / temperature 摘要
- `alarms.json` — 活跃告警条数、最高级别、采样若干条
- `meta.json` — 与 basic 相同结构，`profile: standard`

### Huawei draft

| name | command | required (draft) | 适用 | 说明 |
| --- | --- | --- | --- | --- |
| device | display device | no | 多数 | 板卡/槽位一览 |
| stack | display stack | no | 堆叠交换机 | 无堆叠时 CLI reject → optional |
| power | display power | no | 多数 | 部分机型为 display device power |
| fan | display fan | no | 多数 | |
| environment | display environment | no | 部分 | 温度传感器 |
| health | display health | no | 部分 AR/AC | 综合健康（若存在可优先） |
| alarm_active | display alarm active | no | 多数 | 活跃告警 |
| trapbuffer | display trapbuffer | no | 补充 | 缓冲区告警采样 |

说明：交换机核心（如 S12700E）优先验证 `display stack` / `display device` / `display power` / `display fan` / `display alarm active`。防火墙、WLC 无堆叠命令时保持 optional。不同 VRP 文案差异大，解析以自研 + 可选 ntc 模板映射到统一 schema。

### H3C draft

| name | command | required (draft) | 适用 | 说明 |
| --- | --- | --- | --- | --- |
| device | display device | no | 多数 | |
| irf | display irf | no | IRF 成员 | 非 IRF reject → optional |
| power | display power | no | 视版本 | 或 display power-supply |
| fan | display fan | no | 多数 | |
| environment | display environment | no | 多数 | 温度 |
| alarm | display alarm | no | 多数 | |

CMW5 与 CMW7 命令可用性可能不同；与 basic 一样允许双命令 optional、解析择优。

### DPtech draft

资料与实机命令差异大，**初稿全部 optional**，验证前不设 required。

| name | command | required (draft) | 说明 |
| --- | --- | --- | --- |
| device | show device | no | 板卡/框 |
| power | show power | no | 若 unrecognized 保持失败可观测 |
| fan | show fan | no | |
| environment | show environment | no | 或厂商等价温度命令 |
| alarm | show alarm | no | 需手册确认真实命令名 |

LSW VSM、ADX 分别点名验证后再收紧。

### standard 实现顺序建议

1. 选 1 台华为堆叠核心（dev-02）点名验证命令可用性，写入 fixtures。
2. 实现 `profiles/standard.py` + `parsers/huawei_standard.py` 最小字段。
3. 同厂商第二台 → H3C → DPtech。
4. CLI 放开 `--profile standard`（当前仅 basic 会 exit 2）。

---

## deep（占位）

不实现。候选方向（仅记录，不写命令表）：

- LLDP / 邻居
- 路由摘要、ARP/MAC 规模
- 会话表、策略命中（防火墙）
- 光模块诊断
- 无线 AP 列表（WLC）

---

## 解析与 ntc-templates

### 分流硬规则

**可走 ntc-templates / TextFSM 的条件（同时满足）**

1. 表格式输出，且多台/多版本格式相对稳定；
2. 社区模板可用，或自建模板 + fixtures 稳定通过；
3. 仅用于 **standard 或 deep**；
4. 结果必须经项目 schema 映射，禁止把模板原始字段直接写入 `data/`。

**必须自研 parser 的条件（满足任一）**

1. basic 已实现命令（零依赖、行为锁定）；
2. DPtech 全系列（模板几乎空白）；
3. 叙述型/多段混合输出（version、部分告警摘要）；
4. 需跨命令拼装；
5. 现网 fixtures 上模板匹配率不足或字段大量缺失。

### 统一入口

```text
raw_outputs
  → parse_<vendor>_<profile>(...)
       ├─ 单命令可调用 ntc_templates.parse
       ├─ 空/失败 → 回退自研或记 null
       └─ 输出符合项目 schema；meta 可记 parser: ntc|native|fallback
```

禁止在 `collect.py` 直接依赖 ntc-templates。basic 路径禁止引入该依赖。

---

## 会话层（Netmiko）

**放弃引入 Netmiko。**  
原因：现网含 SHA-1 KEX、HUAWEI-1.5 两步公钥、迪普 More 等边角，自研 Paramiko 客户端已覆盖且已全量冒烟；换库回归成本高于收益。  
AGENTS / conventions 中不再将 netmiko 列为优先技术。

---

## 相关代码与文档

- 实现：`src/aion/profiles/basic.py`（standard 待建）
- 解析：`src/aion/parsers/*_basic.py`
- CLI / 目录 / 密钥：`docs/conventions.md`
- 进度：`PROGRESS.md`
