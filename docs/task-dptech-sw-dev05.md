# Task: 迪普交换机最小验证（dev-05 / LSW6600）

## 当前状态

- Huawei 交换机 / 防火墙 / WLC、H3C 交换机 / 防火墙、DPtech 负载均衡 basic 已验证
- 全量 ssh_key 已补全
- 现在验证同厂商不同设备类型：DPtech 交换机

## 目标设备（固定）

- id: dev-05
- management_ip: 172.16.102.3
- vendor: DPtech
- model: LSW6600-24XGS2CQ
- hostname: JYFWZX-9F-Access-LSW6600-stack
- device_type: switch
- role: border
- site: JYFWZX
- ssh_key: nmclaw_rsa（已在 inventory）

## 任务要求

1. 保持现有公共框架不变（SSH、目录、退出码、只读、ssh_key）。
2. 优先尝试复用现有 DPtech basic 命令表与 `parsers/dptech_basic.py`（与 ADX3000 同源 show 体系）。
3. 若交换机命令或输出与负载均衡差异导致 required 失败，仅做最小扩展：
   - 允许在 profile 中按 vendor + device_type 增加可选/替代命令
   - 解析做最小兼容；失败字段允许 null；raw 必须完整落盘
4. 禁止按 hostname/IP 写死分支。
5. 如遇分页 / 提示符 / 算法差异，仅做 SSH 最小兼容。
6. 实机跑通后更新 PROGRESS.md、CHANGELOG.md，记录与 DPtech 负载均衡（dev-03）的主要差异。

## 禁止

- 一次处理多台设备
- 引入其他新厂商
- 重写公共采集编排
- 把高级交换特性深度解析塞进 basic
- 任何写配置操作

## 验证标准

- `python scripts/collect_basic.py --device-id dev-05` 退出码 0
- raw/data/backups 按 conventions 落盘
- 不破坏已有 DPtech LB 及其他厂商采集能力
