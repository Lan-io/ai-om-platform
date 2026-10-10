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
