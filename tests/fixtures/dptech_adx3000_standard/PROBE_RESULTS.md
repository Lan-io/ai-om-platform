# DPtech ADX3000 standard 命令点名结果（dev-03）

- 设备：`dev-03`（`docs/device-inventory.json`：JYFWZX-9F-Access-ADX3000-1-M / ADX3000-TS-XI / DPtech /
  loadbalancer / master）
- 探测时间：2026-08-16 23:35
- 会话层：现有 `src/aion/ssh/`（Paramiko），只读账号 nmclaw，私钥 `nmclaw_rsa`
- 手册：`资料库/DPtech ADX3000系列应用交付平台运维手册v5.0（适用于C012软件版本）.pdf`（v5.0 / C012）
- 探测：`python scripts/probe_dptech_adx_standard.py --device-id dev-03`
- T8 **仅点名**；**未实现** ADX collect/parser；`collect.py --profile standard --device-id dev-03` 仍 exit 2
- 未把任何 ADX 命令并入 LSW 表；未改 basic
- 关键命令均在 dev-03 成功，**未**再点 dev-04

## 对照表

| name | 最终命令 | 结果 | 行数 / 字节 | 建议纳入首版 | required? | 依据 |
| --- | --- | --- | --- | --- | --- | --- |
| device | `show device` | success | 5 / 191 | **是** | optional | Slot 0 DP1GEXM / Slot 1 SEC-SSD Present Normal；`show slot information` unknown |
| ha | `show hotbackup state` | success | 8 / 221 | **是** | optional | 静默双机 **master**；手册 1.6.1 / 8.9 |
| ha_config | `show hotbackup configuration` | success | 22 / 643 | **是** | optional | 额外成功：silence、heartbeat/sync=`bond0`、trackip=`hx` |
| stack | `show vsm` / `show stack` | **reject** `% Unknown command.` | 1 / 20 | **否** | — | 盒式 ADX **无 VSM**；禁止套用 LSW `show vsm` |
| power | `show environment power` | success | 4 / 131 | **是** | optional | Power[0]/[1] Normal；无独立 `show power` |
| fan | `show environment fan` | success | 12 / 580 | **是** | optional | Fan[0–3] Normal / Low |
| environment | `show environment` | success | 30 / 1169 | **是** | optional | 一条命令含温度+风扇+电源+CF-card |
| alarm | `show alarm` 等 | **reject** `% Unknown command.` | 1 / 20 | **否** | — | 手册无 show alarm；补试 current/event/warning 均 unknown |
| log | `show logging syslog recent 50` | success | 60 / 6148 | **是** | optional | 手册限量（缺省 25）。**勿** `show logging`（仅缓存统计） |
| clock | `show clock` | success | 1 / 35 | **是** | optional | `Sun Aug 16 23:35:20 2026 GMT +8:00` |
| ntp | `show ntp status` | success | 10 / 311 | **是** | optional | 命令可用；本机 **unsynchronized / stratum 16**。`show ntp` unknown |

全部保持 **optional**。未采全量 logfile / `show tech-support` / TFTP 导出。

## 每条尝试明细

### device

- `show device` → **success**
- Slot 0 `DP1GEXM` Present Normal；Slot 1 `SEC-SSD` Present Normal；Slot 2 Offline Forbidden。
- `show slot information` → **Unknown command**（手册框式示例，本盒式机无此命令）。

### ha（主备，不是堆叠）

- `show hotbackup state` → **success**
  - `hotbackup : enable` / `mode : silence` / `state : master`
  - local/neighbor priority 均为 255；最近切换 `2026-05-29 13:34:25`
- `show hotbackup configuration` → **success**
  - `hotb type : silence`；sync/heartbeat 口 `bond0`；peer `1.1.1.2`
  - 静默口：tengige0_0/0_1/0_4/0_5/0_6；listen `bond1`/`bond2` priority 10
  - `trackip sync port : hx`
主备用 **hotbackup（静默双机）**，不是 VSM。后续实现应映射独立 HA 产物（或 `stack_type=hotbackup`），**禁止**复用 LSW 的 `show vsm`。

### stack

- `show vsm` / `show stack` → **Unknown command**
- 本机无虚拟交换矩阵。inventory 的 master/slave 对应双机热备，不是堆叠。

### power / fan / environment

- `show environment power` / `fan` / 无参 `show environment` 均 success
- `show environment` 已覆盖温+风扇+电源+CF-card
- 语法与 LSW 相同，但是 **ADX 手册第 8.1 节独立锁定**，不得因此把 ADX 并进 LSW 命令表

### alarm

- `show alarm` / `show current-alarm` / `show alarm current` / `show event` / `show warning` →
  **Unknown command**
- 手册无 show alarm；告警阈值仅出现在 SNMP Trap 描述（CPU/内存/风扇/电源）
- 不伪造活跃告警。近期异常从 syslog recent 的 Critical/Warnings 采样

### log

- `show logging syslog recent 50` → **success**（60 行 / 6.1KB / 0.5s）
- 行格式：`| YYYY-MM-DD HH:MM:SS  | Severity | module | PublicSystem | 中文正文`
- 本机样本含 LLB 链路调度、Trackip 健康检查 Critical、空日志文件清理 Warnings
- 部分行夹杂控制字符/SQL 碎片（设备日志缓冲泄漏），解析侧需容错，不因此判失败
- `show logging` → success，但是 **buffer 占用统计**（与 LSW 相同），不是日志内容
- `show logging syslog` → success，但是 **远端 syslog 配置**，不是内容
- 禁止 `show tech-support send … tftp`（手册导出）

### clock / ntp

- `show clock` → `Sun Aug 16 23:35:20 2026 GMT +8:00`
- `show ntp status` → **命令成功**，但 `Clock is unsynchronized, stratum 16, no reference clock` / `Last
  update is never updated`
- `show ntp` → Unknown command。运维手册目录未列 NTP，以实机 `show ntp status` 为准

## 建议进入 DPtech ADX standard 首版（仍全部 optional，尚未实现）

1. `show device`
2. `show hotbackup state`
3. `show hotbackup configuration`
4. `show environment power`
5. `show environment fan`
6. `show environment`
7. `show logging syslog recent 50`（近 24h 解析侧过滤）
8. `show clock`
9. `show ntp status`（允许 unsynchronized）

不纳入：`show vsm` / `show stack`；独立 `show alarm`；`show slot information`；`show logging` 统计；全量 / TFTP
导出。

## 与 DPtech LSW / Huawei / H3C 差异要点

| 点 | DPtech ADX3000 | DPtech LSW6600 | Huawei | H3C |
| --- | --- | --- | --- | --- |
| CLI | **`show`** | **`show`** | `display` | `display` |
| 主备/堆叠 | **静默双机 `hotbackup`**；无 VSM | **VSM**（`show vsm`） | CSS / iStack | IRF |
| 环境 | `show environment [temperature\|fan\|power]` | 同左（LSW 另表） | 分命令 + temperature all | `display environment` |
| 告警 | **无独立 show alarm** | **无独立 show alarm** | `display alarm active` | `display alarm` |
| 日志 | `show logging syslog recent N` | 同左 | trapbuffer/logbuffer size | logbuffer size |
| 时钟 | `show clock`（ctime + GMT +8） | 同左 | ISO +08:00 | `HH:MM:SS bj MM/DD/YYYY` |
| NTP | `show ntp status`（本机未同步） | `show ntp status`（已同步） | ntp / ntp-service | ntp / ntp-service |

## fixtures

- `device.txt` — `show device`
- `ha.txt` — `show hotbackup state`
- `ha_config.txt` — `show hotbackup configuration`
- `power.txt` — `show environment power`
- `fan.txt` — `show environment fan`
- `environment.txt` — `show environment`
- `log.txt` — `show logging syslog recent 50`
- `clock.txt` — `show clock`
- `ntp.txt` — `show ntp status`
- 无 `stack.txt` / `alarm.txt`（reject，不假装成功）
