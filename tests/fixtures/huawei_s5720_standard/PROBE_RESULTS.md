# Huawei S5720 standard 命令点名结果（dev-08）

- 设备：`dev-08`（`docs/device-inventory.json`：JYFWZX-9F-Access-S5720-52X-2 / S5720 / Huawei）
- 探测时间：2026-08-14 16:17
- 会话层：现有 `src/aion/ssh/`（Paramiko），只读账号 nmclaw，私钥 `nmclaw_rsa`
- 探测：`python scripts/probe_huawei_standard.py --device-id dev-08 --fixture-dir
  tests/fixtures/huawei_s5720_standard`
- 命令表与 dev-02 **同一张** Huawei standard 表（不按 hostname/IP 分流）

## 对照表

| name | 最终命令 | 结果 | 行数 / 字节 | vs S12700E | 建议 |
| --- | --- | --- | --- | --- | --- |
| device | `display device` | success | 4 / 247 | 单槽位 Master，无双框 | 纳入，optional |
| stack | `display stack` | success | 9 / 347 | **本机 iStack 可用**（单成员 Master）；S12700E 是 CSS | 纳入，optional |
| css_status | （collect 会跑；点名因 stack 已成功未试） | 预期 reject | — | S12700E 主命令 | 保持 optional |
| power | `display power` | success | 1 / 37 | **无电源表**：`Info: There is no power information.`（LI 内置电源） | 纳入，optional；解析 count=0 |
| fan | `display fan` | success | 4 / 278 | 格式为 Slot/FanID，不是 `FAN1` | 纳入，optional |
| environment | `display environment` | **reject** unrecognized | 2 / 54 | 与 S12700E 一样不可用 | optional 失败即可 |
| temperature | `display temperature all` | success | 5 / 306 | sensor 列为 `NA` | 纳入，optional |
| health | `display health` | **reject** unrecognized | 2 / 54 | S12700E 有 19KB health | 保持 optional，本机不采到 |
| alarm_active | `display alarm active` | success | 8 / 627 | **有 1 条**半双工告警；S12700E 空输出 | 纳入；空或有行都是成功 |
| trapbuffer | `display trapbuffer size 50` | success | 58 / 13642 | 当天 trap 较多 | 纳入，optional |
| logbuffer | `display logbuffer size 50` | success | 66 / 9811 | 当天日志；无 starttime | 纳入，optional |
| clock | `display clock` | success | 3 / 59 | 同格式 | 纳入 |
| ntp | `display ntp status` | success | 12 / 385 | synchronized，stratum 4 | 纳入 |

全部保持 **optional**。

## 与 S12700E 关键差异

1. **堆叠**：接入机是 iStack（`display stack`），不是 CSS。
2. **电源**：LI 无 `PWR*` 表，命令接受但无数值。
3. **风扇 / 温度**：列布局不同（FanID 数字、Sensor=`NA`），parser 已兼容。
4. **health**：本机无此命令。
5. **告警**：有结构化 `seq/Independent/time/.../Warning/Start/` 行，不是空输出。
6. **trap**：本机 buffer 有当天邻居/ARP/光模块类 trap（与核心冷启动 trap 不同）。

## fixtures

- `device.txt` — `display device`
- `stack.txt` — `display stack`（iStack，单成员）
- `power.txt` — `display power`（Info 无表）
- `fan.txt` — `display fan`
- `environment.txt` — **`display temperature all`**（与 s12700e 逻辑名约定一致：environment 探测名下的胜出命令）
- `alarm_active.txt` — `display alarm active`（1 条）
- `trapbuffer.txt` / `logbuffer.txt` / `clock.txt` / `ntp.txt`
- 无 `health.txt`（reject，不假装成功）
