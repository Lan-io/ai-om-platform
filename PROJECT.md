# AI-OM-Platform

## 目标

构建可长期运行的多厂商 AI 自动化运维平台，覆盖设备巡检、配置分析、故障检测与指导、配置备份、拓扑生成、自动报告及领导驾驶舱。

## 当前支持

- 厂商：Huawei、H3C、DPtech（可扩展）
- 设备类型：switch、firewall、loadbalancer、wlc
- 权限：只读 SSH（公钥，账号 nmclaw）
- 站点：JYFWZX（主）、LT
- 设备数量：22

## 架构

- **本机（Windows）**：采集执行端（SSH、采集、本地解析、外部 AI 调用、定时任务、文件存储），通过 API 向平台推送结果
- **平台（后期虚拟机）**：Linux / 麒麟等，负责 API 接收、存储与看板展示。虚拟机参数待采集模块稳定后再申请

**运行时原则**：日常巡检由独立 Python 脚本执行，不依赖模型实时调用。

## 阶段

0. 环境与规范、设备清单、核心文档（已完成）
1. 统一采集与解析引擎（basic 已冻结；Huawei + H3C + DPtech LSW + ADX standard 已通）
2. 分析、故障检测、配置备份（日报：分析引擎 + 管理级 HTML）
3. 报告与登记自动化
4. 调度与工作流
5. 拓扑 + 领导驾驶舱
6. 完善与硬化

## 采集 Profile

完整定义见 **`docs/profiles.md`**。

| Profile | 状态 | 内容 |
| --- | --- | --- |
| **basic** | 已实现并冻结 | 身份、CPU/内存、接口概况、配置备份 |
| **standard** | Huawei + H3C + DPtech LSW + ADX 已实现 | 堆叠/主备、环境、活跃告警、近期日志采样、时钟/NTP |
| **deep** | 占位 | 邻居、路由、会话、光模块等专项 |

## 约束

- 只读原则；厂商逻辑可扩展；本机与平台解耦（API）
- 设备清单是唯一真实数据源；目录与模块化遵守 conventions.md
- 会话层自研 Paramiko（钉死 3.x，见 `requirements.txt`）；**不引入 Netmiko**
- **不引入 ntc-templates**；解析自研（三厂商输出差异大，该库覆盖不了本机机型）

## 编码与类型约定

领域细节以 docs 为准，本文件只做摘要：Profile → `docs/profiles.md`；日报 → `docs/reporting.md`；目录/CLI/类型 → `docs/conventions.md`。依赖以 `requirements.txt` 为准（paramiko 3.x、jinja2、openpyxl）。
