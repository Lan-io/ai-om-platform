# Task: 华为 WLC 最小验证（dev-16 / AC6005）

## 当前状态

- Huawei 交换机 / 防火墙、H3C 交换机 / 防火墙、DPtech 负载均衡 basic 已验证
- 全量 ssh_key 已补全
- 现在验证华为无线控制器（WLC）

## 目标设备（固定）

- id: dev-16
- management_ip: 172.16.106.125
- vendor: Huawei
- model: AC6005-8-PWR
- hostname: JYFWZX-9F-Access-WLC-AC6005
- device_type: wlc
- role: access
- site: JYFWZX
- ssh_key: nmclaw_rsa（已在 inventory）

## 任务要求

1. 保持现有公共框架不变（SSH、目录、退出码、只读、ssh_key）。
2. 优先尝试复用现有 Huawei basic 命令表与 `parsers/huawei_basic.py`。
3. 若 WLC 命令或输出与交换机/防火墙差异导致 required 失败，仅做最小扩展：
   - 允许在 profile 中按 vendor + device_type 增加可选/替代命令
   - 解析做最小兼容；失败字段允许 null；raw 必须完整落盘
4. 禁止按 hostname/IP 写死分支。
5. 实机跑通后更新 PROGRESS.md、CHANGELOG.md，记录与华为交换机/防火墙的主要差异。

## 禁止

- 一次处理多台设备
- 引入迪普交换机等其他新类型
- 重写公共采集编排
- 把 AP 列表、射频明细等深度无线内容塞进 basic（除非为通过身份/资源/接口所必需且仍属轻量）
- 任何写配置操作

## 验证标准

- `python scripts/collect_basic.py --device-id dev-16` 退出码 0
- raw/data/backups 按 conventions 落盘
- 不破坏已有 Huawei 交换机/防火墙及其他厂商采集能力
