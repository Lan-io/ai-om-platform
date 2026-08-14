# Huawei S12700E standard 命令点名结果（dev-02）

- 设备：`dev-02`（`docs/device-inventory.json`：JYFWZX-9F-Core-S12700E-stack / S12700E-8 / Huawei）
- 探测时间：2026-08-14 14:45（补试环境/告警语法约 14:50）
- 会话层：现有 `src/aion/ssh/`（Paramiko），只读账号 nmclaw，私钥 `nmclaw_ecdsa`
- 探测脚本：`scripts/probe_huawei_standard.py`（不改 basic，不实现 `profiles/standard.py`）
- basic 冒烟：`python scripts/collect.py --profile basic --device-id dev-02` → **exit 0**（本轮未改生产采集代码）

## 对照表

| name | 最终命令 | 结果 | 行数 / 字节 | 建议纳入首版 | required? | 依据 |
| --- | --- | --- | --- | --- | --- | --- |
| device | `display device` | success | 42 / 2807 | **是** | optional | 双框槽位/主备 MPU/电源风扇在位；机型差异大 |
| stack | `display css status` | success（主命令 reject） | 7 / 267 | **是** | optional | `display stack` unrecognized；本机是 CSS 不是 iStack |
| power | `display power` | success | 22 / 1228 | **是** | optional | 双框电源电流/电压/功率/主备清晰 |
| fan | `display fan` | success | 32 / 1381 | **是** | optional | 双框风扇转速/风向/AUTO |
| environment | `display temperature all` | success（主命令 incomplete） | 24 / 1143 | **是** | optional | `display environment` 在本机只补全到 `version`（CAN 总线版本）；温度用本命令 |
| health | `display health` | success | 330 / 19470 | 次优先 | optional | 电压+温度+电源+风扇+CPU/内存汇总，约 19KB，与上列重叠 |
| alarm_active | `display alarm active` | success（空输出） | 0 / 0 | **是** | optional | 命令接受；空 = 无活跃告警。`display alarm all` 回 `NO alarm` 印证 |
| trapbuffer | `display trapbuffer size 50` | success | 48 / 9879 | **是** | optional | size 语法可用；0.3s / ~10KB，限量可接受 |
| logbuffer | `display logbuffer size 50` | success | 74 / 7742 | **是** | optional | size 语法可用；0.3s / ~8KB；**无 starttime 参数** |
| clock | `display clock` | success | 3 / 59 | **是** | optional | `2026-08-14 14:45:11+08:00`，带时区 |
| ntp | `display ntp status` | success | 12 / 385 | **是** | optional | 本机无需 `display ntp-service status`；已 synchronized |

全部保持 **optional**（与 `docs/profiles.md` draft 一致）。本机无堆叠/无告警/无温度命令时不得拖垮整机。

## 每条尝试明细

### device

- `display device` → **success**（42 lines, 2807 bytes, 0.3s）
- 输出含 Chassis 1 Master + Chassis 2 Standby 槽位表（LPU/MPU/SFU/PWR/FAN/CMU）。

### stack

- `display stack` → **reject** — `Error: Unrecognized command found at '^' position.`
- `display css status` → **success**（7 lines, 267 bytes, 0.4s）
- CSS Enable On；Chassis 1 Master / Chassis 2 Standby；Priority 100 / 10。

### power

- `display power` → **success**（22 lines, 1228 bytes, 0.9s）
- 未再试 `display device power`（主命令已成功）。

### fan

- `display fan` → **success**（32 lines, 1381 bytes, 0.5s）

### environment

- `display environment` → **reject** — `Error: Incomplete command found at '^' position.`
- 补试 `slot` / `chassis` / `information` / `all` / 数字框号 / `fan` / `power` → 均为 unrecognized
- `display environment ?` 仅提示 `version`（SMS and CANbus version）
- `display environment version` → success，但是 CAN/SMS 版本，**不是温度**，不纳入 standard
- `display temperature` → incomplete；`display temperature ?` 提示 `all` / `slot`
- `display temperature all` → **success**（24 lines, 1143 bytes）← **本机环境/温度正式命令**
- `display temperature slot 9` → wrong parameter（CSS 槽位语法未再深挖；`all` 已够用）

### health

- `display health` → **success**（330 lines, 19470 bytes, 1.8s）
- 内容：逐槽电压轨、温度（与 `display temperature all` 同表）、电源、风扇、内存、CPU。
- 建议：首版解析优先用 power / fan / temperature；health 作兜底，避免重复解析。

### alarm_active

- `display alarm active` → **success**，**空输出**（两次确认）
- `display alarm` → incomplete；`?` 子命令：`active` / `all` / `history` / `information`
- `display alarm all` → success，正文 `NO alarm`（印证无告警）
- `display alarm history` → success，空
- `display alarm information` → success，**6308 行 / 174KB 告警字典**，不是当前告警。**禁止纳入 standard**

`alarm_active.txt` 故意留空，与设备原文一致。T2 须把空输出解析为 `active_count=0`，不得当失败。

### trapbuffer

- `display trapbuffer size 50` → **success**（48 lines, 9879 bytes, 0.3s）
- 缓冲：max 1024 / actual 256 / current 40；本次 40 条均落在 **2025-08-15 22:40**（约一年前冷启动/插拔 trap）
- 近 24h 解析过滤后很可能为 0 条——符合「不保证 buffer 覆盖满 24h」

### logbuffer

- `display logbuffer size 50` → **success**（74 lines, 7742 bytes, 0.3s）
- 缓冲：max 1024 / actual 512 / current 512 / overwritten 9437
- 样本时间均为 **2026-08-14** 当天（约 08:42–14:31），以 NTP 源丢失/层数抖动为主
- `display logbuffer size 50 starttime …` → **reject**（Too many parameters）
- `display logbuffer starttime …`（两种日期格式）→ **reject**（Too many parameters）
- `display logbuffer ?` 仅有 `level` / `module` / `order` / `security`，**无 starttime**
- 「近 24h」只能解析侧按行内时间戳过滤

### clock

- `display clock` → **success**（3 lines, 59 bytes, 0.3s）
- `2026-08-14 14:45:11+08:00` / Friday / `Time Zone(bj) : UTC+08:00`

### ntp

- `display ntp status` → **success**（12 lines, 385 bytes, 0.3s）
- `clock status: synchronized`；stratum 4；reference `172.16.2.245`
- 未再试 `display ntp-service status`

## 日志体量观感

| 命令 | 语法 | 体量 | 耗时 | 时间覆盖 |
| --- | --- | --- | --- | --- |
| `display trapbuffer size 50` | size 可用 | ~48 行 / 10KB | 0.3s | 本机 40 条全是约一年前启动 trap |
| `display logbuffer size 50` | size 可用；无 starttime | ~74 行 / 8KB | 0.3s | 当天 NTP 类日志；buffer 512 且大量 overwritten |

结论：限量 size 50 **体量与时延都可接受**，适合 optional。不要采无 size 的全量 buffer。不要采 `display alarm information`。

## 建议进入 standard 首版（Huawei，均 optional）

1. `display device`
2. `display stack`，失败再试 `display css status`（S12700E 走 CSS）
3. `display power`
4. `display fan`
5. `display environment`，失败再试 `display temperature all`（S12700E 走后者）
6. `display alarm active`（空输出 = 0 条告警）
7. `display trapbuffer size 50`
8. `display logbuffer size 50`（近 24h 解析侧过滤）
9. `display clock`
10. `display ntp status`，失败再试 `display ntp-service status`

次优先：`display health`（大、与 3–5 重叠，可作兜底）。

丢弃 / 不要采：

- `display environment version`（CAN 版本，不是环境）
- `display alarm information`（告警字典，体量过大）
- logbuffer `starttime`（本机 VRP 不支持）

## fixtures

成功原始输出（逻辑名）：

- `device.txt` — `display device`
- `stack.txt` — `display css status`（不是 display stack）
- `power.txt` — `display power`
- `fan.txt` — `display fan`
- `environment.txt` — `display temperature all`（不是 display environment）
- `health.txt` — `display health`
- `alarm_active.txt` — `display alarm active`（空文件）
- `trapbuffer.txt` — `display trapbuffer size 50`
- `logbuffer.txt` — `display logbuffer size 50`
- `clock.txt` — `display clock`
- `ntp.txt` — `display ntp status`
