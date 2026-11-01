# H3C S5130S standard 输出样本（dev-19）

- 设备：`dev-19`（`docs/device-inventory.json`：S5130S-52S-HI / H3C）
- 来源：2026-10-10 例行只读采集 `raw/2026-10-10/dev-19/`，**逐字节复制**，未改动。
- 采集账号只读；文件不含 hostname / 管理 IP。

## 说明

该机型 `display fan` 同样是多行键值块（行尾带冒号）：

```text
 Slot 1:

 Fan 1:

 State    : Normal
```

`display power` 本机为 `PowerID State Mode ...` 表，当前不解析（F-4
遗留，会触发 `environment_unparsed` 提示）。

## fixtures

- `fan.txt` — `display fan`（Slot 1: / Fan 1: / State : Normal）

## alarm（LAN-157）

- `alarm.txt` — `display alarm`，2026-11-01 例行只读采集 `raw/2026-11-01/dev-19/display_alarm.txt`
  逐字节复制（单台）。内容只有 CLI 拒绝：`% Unrecognized command found at '^' position.`
- S5130S-HI Release 6113 的官方命令手册（R612x / R63xx Command Index）里没有任何当前告警命令。
  带 alarm 的只有 `display transceiver alarm`（光模块），`display rmon alarm`（用户配置的 RMON 阈值），都不是设备告警表。
- 该版本登记为 `ConfirmedUnsupported`（`profiles/capabilities.py`）。日报提示为
  `capability_unsupported`：活跃告警未评估，不得当作正常。规则见 `docs/profiles.md` H3C standard 一节。
