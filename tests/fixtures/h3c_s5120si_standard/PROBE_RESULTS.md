# H3C S5120-SI standard 输出样本（dev-17）

- 设备：`dev-17` / `dev-18`（`docs/device-inventory.json`：S5120-52P-SI / H3C）
- 采集账号只读；文件不含 hostname / 管理 IP。
- `environment.txt` 与 `standard_parse_baseline.json` 来自更早的票，本文件不重述。

## alarm（LAN-157）

- `alarm.txt` — `display alarm`，2026-11-01 例行只读采集 `raw/2026-11-01/dev-17/display_alarm.txt`
  逐字节复制（dev-18 内容相同）。内容只有 CLI 拒绝：`% Unrecognized command found at '^' position.`
- S5120-SI Release 1513P62 的官方命令手册（Release 1513 Fundamentals Command Reference，Device Management）里没有任何当前告警命令。
  带 alarm 的只有 `display transceiver alarm`（光模块），不是设备告警表。
- 该版本登记为 `ConfirmedUnsupported`（`profiles/capabilities.py`）。日报提示为
  `capability_unsupported`：活跃告警未评估，不得当作正常。规则见 `docs/profiles.md` H3C standard 一节。
