# H3C S5120-EI standard 输出样本（dev-14）

- 设备：`dev-14`（`docs/device-inventory.json`：S5120-28C-EI / H3C）
- 来源：2026-10-10 例行只读采集 `raw/2026-10-10/dev-14/`，**逐字节复制**，未改动。
- 采集账号只读；文件不含 hostname / 管理 IP。

## 说明

该机型的 `display fan` / `display power` 是**多行键值块**，不是
`Fan n State: X` 单行表：

```text
 Slot 1
      FAN    1
      State    : Fault
```

```text
 Slot 1
      Power    1
      State    : Normal
      Type     : AC
```

旧单行正则解析为 0 项，导致 `fans.count=0`（LAN-124）。
`State : Fault` 在 dev-14 / dev-15 实机上为真故障，此前无下游消费。

## fixtures

- `fan.txt` — `display fan`（Slot 1 / FAN 1 / State : Fault）
- `power.txt` — `display power`（Slot 1 / Power 1 / State : Normal / Type : AC）

## alarm（LAN-157）

- `alarm.txt` — `display alarm`，2026-11-01 例行只读采集 `raw/2026-11-01/dev-14/display_alarm.txt`
  逐字节复制（dev-15 内容相同）。内容只有 CLI 拒绝：`% Unrecognized command found at '^' position.`
- S5120-EI Release 2202P06 的官方命令手册（Release 2202 Fundamentals Command Reference，Device Management）里没有任何当前告警命令。
  带 alarm 的只有 `display transceiver alarm`（光模块），不是设备告警表。
- 该版本登记为 `ConfirmedUnsupported`（`profiles/capabilities.py`）。日报提示为
  `capability_unsupported`：活跃告警未评估，不得当作正常。规则见 `docs/profiles.md` H3C standard 一节。
