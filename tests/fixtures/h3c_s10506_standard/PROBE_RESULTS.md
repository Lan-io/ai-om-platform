# H3C S10506 standard 命令点名结果（dev-01）

- 设备：`dev-01`（`docs/device-inventory.json`：JYFWZX-9F-BG-Agg-S10506 / S10506 / H3C）
- 探测时间：2026-08-14 16:38
- 会话层：现有 `src/aion/ssh/`（Paramiko），只读账号 nmclaw，私钥 `nmclaw_rsa`
- 探测：`python scripts/probe_h3c_standard.py --device-id dev-01`
- T4 仅点名；**T5 已实现**采集/解析（`collect.py --profile standard --device-id dev-01` exit 0）
- T5 再点 `display trapbuffer` / `size 50`：unrecognized，未纳入命令表

## 对照表

| name | 最终命令 | 结果 | 行数 / 字节 | 建议纳入首版 | required? | 依据 |
| --- | --- | --- | --- | --- | --- | --- |
| device | `display device` | success | 21 / 648 | **是** | optional | 槽位/MPU 主备/板卡状态 |
| irf | `display irf configuration` | success（主命令 incomplete） | 3 / 62 | **是** | optional | `display irf` 仅补全到 `configuration`；本机单成员、IRF 口 disable |
| power | `display power` | success | 7 / 95 | **是** | optional | Power 0/1 Normal，2/3 Absent；未再试 power-supply |
| fan | `display fan` | success | 1 / 28 | **是** | optional | `Fan Frame 0 State: Normal` |
| environment | `display environment` | success | 33 / 931 | **是** | optional | 温度表（hotspot/inflow/outflow），本机可用 |
| alarm | `display alarm` | success | 5 / 109 | **是** | optional | 2 条 INFO（电源缺席）；不是空、也不是字典 |
| logbuffer | `display logbuffer size 50` | success | 119 / 7471 | **是** | optional | size 50 可用；**无 starttime** |
| clock | `display clock` | success | 3 / 56 | **是** | optional | `16:38:34 bj Fri 08/14/2026` |
| ntp | `display ntp status` | success | 25 / 385 | **是** | optional | synchronized，stratum 4 |

全部保持 **optional**。未采 `display alarm information` 一类告警字典。

## 每条尝试明细

### device

- `display device` → **success**（21 lines, 648 bytes, 1.1s）
- Slot 0/1 线卡 Normal；Slot 6 MPU Master / Slot 7 MPU Standby；Slot 8/9 交换网板。

### irf

- `display irf` → **reject** — `% Incomplete command found at '^' position.`
- `display irf topology` → **reject** — unrecognized
- `display irf configuration` → **success**
- 补试：`display irf link` / `display irf member` unrecognized
- `display irf ?` 仅提示 `configuration`（reboot 后生效的 IRF 配置）

### power

- `display power` → **success**（未再试 `display power-supply`）

### fan

- `display fan` → **success**

### environment

- `display environment` → **success**（温度，无需 `display temperature`）

### alarm

- `display alarm` → **success**
- 正文为 INFO：Power 2/3 absent。空告警机型仍按成功、count 由解析定。

### logbuffer

- `display logbuffer size 50` → **success**（~7.5KB / 1.1s）
- `display logbuffer starttime` → **reject**（Too many parameters）
- 行格式：`%Aug 14 08:43:20:084 2026 hostname ...`（年份在时间后，与华为不同）

### clock

- `display clock` → **success**（H3C 时分秒 + 星期 + `MM/DD/YYYY`，不是 ISO）

### ntp

- `display ntp status` → **success**（未再试 `display ntp-service status`）

## 建议进入 H3C standard 首版（仍全部 optional）

1. `display device`
2. `display irf`，失败/incomplete 再试 `display irf configuration`
3. `display power`，失败再试 `display power-supply`
4. `display fan`
5. `display environment`
6. `display alarm`（空或 INFO 都算成功；勿采 information 字典）
7. `display logbuffer size 50`（近 24h 解析侧过滤；无 starttime）
8. `display clock`
9. `display ntp status`，失败再试 `display ntp-service status`

禁止：全量 logfile、`display alarm information`。

## 与 Huawei standard 差异要点

| 点 | H3C S10506 | Huawei（S12700E / S5720） |
| --- | --- | --- |
| 堆叠 | IRF：`display irf configuration` | CSS 或 iStack |
| 温度 | `display environment` 直接可用 | 两台均需 `display temperature all` |
| 告警 | `display alarm` 短表 | `display alarm active` |
| 日志时间戳 | `%Mon DD HH:MM:SS:mmm YYYY` | `Mon DD YYYY HH:MM:SS+tz` 或 `#` trap |
| 时钟 | `HH:MM:SS bj Fri MM/DD/YYYY` | `YYYY-MM-DD HH:MM:SS+08:00` |
| trapbuffer | 本轮未点（H3C draft 未列） | `display trapbuffer size 50` |
| health | 未点（非 H3C draft） | 仅框式 S12700E 有 |

## fixtures

- `device.txt` — `display device`
- `irf.txt` — `display irf configuration`
- `power.txt` — `display power`
- `fan.txt` — `display fan`
- `environment.txt` — `display environment`
- `alarm.txt` — `display alarm`
- `logbuffer.txt` — `display logbuffer size 50`
- `clock.txt` — `display clock`
- `ntp.txt` — `display ntp status`
