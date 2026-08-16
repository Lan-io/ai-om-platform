# DPtech LSW6600 standard 命令点名结果（dev-05）

- 设备：`dev-05`（`docs/device-inventory.json`：JYFWZX-9F-Access-LSW6600-stack / LSW6600-24XGS2CQ / DPtech / switch）
- 探测时间：2026-08-16 20:52
- 会话层：现有 `src/aion/ssh/`（Paramiko），只读账号 nmclaw，私钥 `nmclaw_rsa`
- 手册：`资料库/迪普LSW6600交换机/` 命令手册 v6.2.3
- 探测：`python scripts/probe_dptech_standard.py --device-id dev-05`
- **本轮不实现** DPtech standard 采集/解析；`collect.py --profile standard --device-id dev-05` 仍为未实现（exit 2）

## 对照表

| name | 最终命令 | 结果 | 行数 / 字节 | 建议纳入首版 | required? | 依据 |
| --- | --- | --- | --- | --- | --- | --- |
| device | `show device` | success | 6 / 254 | **是** | optional | 双框 Chassis 0/1 各一块 LSW6600，Status Normal |
| stack | `show vsm` | success | 18 / 579 | **是** | optional | VSM master/slave（ID 0/1）；`show stack` 未试（vsm 已成功） |
| power | `show environment power` | success | 6 / 221 | **是** | optional | 手册无独立 `show power`；双框各 2 路 Normal |
| fan | `show environment fan` | success | 12 / 616 | **是** | optional | 手册无独立 `show fan`；双框各 2 风扇 Low/Normal |
| environment | `show environment` | success | 33 / 1343 | **是** | optional | **一条命令含温度+风扇+电源**；温度 Board/CPU/Switch-chip |
| alarm | `show alarm` 等 | **reject** `% Unknown command.` | 1 / 20 | 否 | optional | 手册无 show alarm；补试 current-alarm / event / warning 均 unknown |
| log | `show logging syslog recent 50` | success | 50 / 5588 | **是** | optional | 手册限量；缺省 25、可指定条数。**勿** `show logging`（仅缓存统计） |
| clock | `show clock` | success | 1 / 35 | **是** | optional | `Sun Aug 16 20:52:44 2026 GMT +8:00` |
| ntp | `show ntp status` | success | 10 / 337 | **是** | optional | synchronized，stratum 4，ref 172.16.2.245 |

全部保持 **optional**。未采全量 logfile / `logging syslog put`（TFTP 导出）。

## 每条尝试明细

### device

- `show device` → **success**
- Chassis 0 Slot 0 Present Normal；Chassis 1 Slot 0 Present Normal。

### stack

- `show vsm` → **success**
- VSM ID 0 master（uplink tengige0_0_22/23）；VSM ID 1 slave。

### power / fan / environment

- `show environment power` / `fan` / 无参 `show environment` 均 success
- `show environment` 已覆盖温+风扇+电源；实现时可只采综合，或三分命令便于解析

### alarm

- `show alarm` / `show current-alarm` / `show alarm current` / `show event` / `show warning` → **Unknown command**
- `show logging system-status` 仅为开关配置（disable），不是活跃告警
- 近期异常可从 syslog recent 的 Critical/Warnings 行采样

### log

- `show logging syslog recent 50` → **success**（50 行 / 5.6KB / 0.9s）
- 行格式：`| YYYY-MM-DD HH:MM:SS  | Severity | module | 中文正文`
- 手册：`show logging` 只显示 buffer 占用；`show logging syslog` 是远端 syslog 配置；内容用 **recent [number]**
- 禁止 `logging syslog put ... tftp`（导出）

### clock / ntp

- `show clock` → `Sun Aug 16 20:52:44 2026 GMT +8:00`
- `show ntp status` → synchronized / stratum 4

## 建议进入 DPtech LSW standard 首版（仍全部 optional）

1. `show device`
2. `show vsm`（无则 optional 失败；ADX 另表，禁止按 hostname 写死）
3. `show environment power`
4. `show environment fan`
5. `show environment`（或仅 `show environment temperature`）
6. `show logging syslog recent 50`（近 24h 解析侧过滤）
7. `show clock`
8. `show ntp status`

不纳入：独立 `show alarm`（本机/手册均无）；`show logging` 统计；全量 time-range / TFTP 导出。

## 与 Huawei / H3C 差异要点

| 点 | DPtech LSW6600 | Huawei | H3C |
| --- | --- | --- | --- |
| CLI | **`show`** | `display` | `display` |
| 堆叠 | **VSM**（`show vsm`） | CSS / iStack | IRF |
| 环境 | `show environment [temperature\|fan\|power]` 一套 | 分命令 + temperature all | `display environment` |
| 告警 | **无独立 show alarm** | `display alarm active` | `display alarm` |
| 日志 | `show logging syslog recent N`；ISO 时间 + 级别列 | trapbuffer/logbuffer size | logbuffer size |
| 时钟 | `show clock`（ctime + GMT +8） | ISO +08:00 | `HH:MM:SS bj MM/DD/YYYY` |

## fixtures

- `device.txt` — `show device`
- `stack.txt` — `show vsm`
- `power.txt` — `show environment power`
- `fan.txt` — `show environment fan`
- `environment.txt` — `show environment`
- `log.txt` — `show logging syslog recent 50`
- `clock.txt` — `show clock`
- `ntp.txt` — `show ntp status`
- 无 `alarm.txt`（reject，不假装成功）
