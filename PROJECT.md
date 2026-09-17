# AI-OM-Platform

## 目标

构建可长期运行的多厂商 AI 自动化运维平台，覆盖设备巡检、配置分析、故障检测与指导、配置备份、自动报告及本机驾驶舱。拓扑已移出 Phase 5，不在现行阶段表内。

## 当前支持

- 厂商：Huawei、H3C、DPtech（可扩展）
- 设备类型：switch、firewall、loadbalancer、wlc
- 权限：只读 SSH（公钥，账号 nmclaw）
- 站点：JYFWZX（主）、LT
- 设备数量：22

## 架构

**默认部署**：单台 Windows 一体——采集、文件真源（`raw/` `data/` `reports/` `backups/`）、本地 Web 驾驶舱在同一台机器上。不以独立平台服务器或麒麟 VM 为现行方案。

- **采集与文件真源**：SSH 只读登录、采集、本地解析、定时任务、落盘。日检 / 日报 / 登记表运行时不调用模型。
- **本机驾驶舱**（Phase 5）：规划范围仍是系统运行状态、当日巡检、巡检视角的网络概况、历史查询与导出。不做设备实时监控（Zabbix）。不含拓扑。**现状**：只读 SQLite 索引已落地（LAN-44）；**本机 Web 已撤回（LAN-47）**，等待 V2 规划票。
- **索引与安装包**：SQLite 索引已落地（`data/cockpit.sqlite`，派生、不提交）；MSI 推迟。授权钩子属 Phase 6。

历史「本机推 API → 后期 Linux/麒麟虚拟机收数据看板」双机方案已被 2026-09-15 决策取代。

**运行时原则**：日常巡检由独立 Python 脚本执行，不依赖模型实时调用。

## 阶段

0. 环境与规范、设备清单、核心文档（已完成）
1. 统一采集与解析引擎（basic 已冻结；Huawei + H3C + DPtech LSW + ADX standard 已通）
2. 分析、故障检测、配置备份（日报：分析引擎 + 管理级 HTML）
3. 报告与登记自动化
4. 调度与工作流
5. 本机驾驶舱（只读索引已落地；本机 Web 已撤回，等待 V2 规划票）
6. 硬化与授权
7. 手册库与模型适配

## 采集 Profile

完整定义见 **`docs/profiles.md`**。

| Profile | 状态 | 内容 |
| --- | --- | --- |
| **basic** | 已实现并冻结 | 身份、CPU/内存、接口概况、配置备份 |
| **standard** | Huawei + H3C + DPtech LSW + ADX 已实现 | 堆叠/主备、环境、活跃告警、近期日志采样、时钟/NTP |
| **deep** | 占位 | 邻居、路由、会话、光模块等专项 |

## 约束

- 只读原则；厂商逻辑可扩展；默认单机 Windows 一体（不以平台 VM 为现行方案）
- 设备清单是唯一真实数据源；目录与模块化遵守 conventions.md
- 会话层自研 Paramiko（钉死 3.x，见 `requirements.txt`）；**不引入 Netmiko**
- **不引入 ntc-templates**；解析自研（三厂商输出差异大，该库覆盖不了本机机型）

## 编码与类型约定

领域细节以 docs 为准，本文件只做摘要：Profile → `docs/profiles.md`；日报 → `docs/reporting.md`；目录/CLI/类型 → `docs/conventions.md`。依赖以 `requirements.txt` 为准（paramiko 3.x、jinja2、openpyxl）。
