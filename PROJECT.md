# AI-OM-Platform

## 目标

构建可长期稳定运行的多厂商网络设备 AI 自动化运维平台，覆盖设备巡检、配置分析、故障检测与指导、配置备份、自动报告及本地驾驶舱工作台。

## 当前支持

- **厂商**：Huawei、H3C、DPtech（保持可扩展架构）
- **设备类型**：交换机（switch）、防火墙（firewall）、负载均衡（loadbalancer）、无线控制器（wlc）
- **接入权限**：只读 SSH（基于 ED25519/ECDSA 公钥认证，账号 `nmclaw`）
- **站点**：JYFWZX（主中心）、LT
- **纳入清单设备数**：22 台（以 `docs/device-inventory.json` 为准）

## 系统架构

- **默认部署形态**：单台 Windows 采集机一体化运行——采集引擎、文件真源（`raw/` `data/` `reports/` `backups/` `logs/`）、驾驶舱只读 SQLite 索引及 Web 宿主运行在同一台机器上。现行生产机为 aiom（Windows Server 2022 虚拟机），驾驶舱经 nginx 443 + 门禁码对内网提供，见 `docs/ops-migrate-gw-to-vm.md`。无需独立 Linux/麒麟服务器，无外部云端 SaaS 依赖；云端演示机只放脱敏数据，不是生产部署。
- **数据流与真源模型**：
  - 本地采集（`scripts/run_*`）→ 写入 `raw/` 原始报文与 `data/` 结构化 JSON；
  - 数据分析引擎（`src/aion/analysis/`）根据 `data/` 产出当日分析报告（`analysis.json` 与 `daily_inspection.html`）；
  - 登记模块（`src/aion/registration/`）输出资产登记表（`registration.xlsx`）；
  - 驾驶舱索引（`data/cockpit.sqlite`）纯属**只读派生缓存**，由日批末尾自动根据当日文件重建，支持 `--all-days` 离线全量重建。
- **本地驾驶舱（LAN-155 重构）**：
  - **产品定位**：离线、只读、桌面优先的数据工作台。入口页 → 首页 → 总览 / 设备群 / 风险台账 / 历史时间线 / 采集作业，任一设备可下钻到设备档案，并导出当日日报与登记表。不做实时轮询（Zabbix），不含拓扑绘制。
  - **技术边界**：开发态采用 React + TypeScript + Vite（图表自绘 SVG，字体随包离线）构建至 `frontend/dist`；生产运行时仅由 Python 标准库 HTTP 进程托管（`scripts/serve_cockpit_api.py`，只绑 `127.0.0.1`，默认 8766）；aiom 与云端演示机在前面加 nginx 443 与门禁服务。
  - **生产零依赖**：采集机无需安装 Node.js、不访问公网、不触发实时采集、不调用大语言模型。
  - **跨设备**：桌面、2K / 4K 与手机共用一套前端，按屏幕重新排布（手机独立导航）。
  - **云端演示**：同一前端与服务读取脱敏数据根（`scripts/build_demo_dataset.py`），每页标明演示数据；不采集、不放凭据；公网访问需开屏门禁码（LAN-156）。见 `docs/ops-cloud-demo.md`。
- **运行时原则**：日常巡检由纯 Python 确定性脚本执行，不依赖模型实时推理。模型仅用于代码研发、迭代及偶发疑难日志离线分析。

## 阶段演进

0. **环境与规范**：环境初始化、规范体系、设备清单、核心文档架构（已完成）
1. **统一采集与解析**：引擎打通，basic profile 冻结，三厂商 standard 命令与解析支持（已完成）
2. **分析与故障检测**：健康评分、风险引擎、配置自动备份（已完成）
3. **报告与登记自动化**：每日管理级巡检报告 HTML/JSON 与 Excel 登记表自动生成（已完成）
4. **调度与工作流**：Windows 任务计划自动化无人值守日批工作流（已完成）
5. **本机驾驶舱**：SQLite 派生索引、Read Model 契约、API 服务、前端界面打进交付物与采集机实机验收（已完成收口）
6. **系统硬化与授权**：换机迁移方案、程序与数据目录分离、离线许可校验、日批容错、SSH 健壮性与稳定性优化（进行中，当前阶段）
7. **知识库与模型增强**：本地网络运维手册集成与离线模型辅助（规划中）

## 采集 Profile

详细命令定义见 **`docs/profiles.md`**。

| Profile | 状态 | 内容要点 |
| :--- | :--- | :--- |
| **basic** | 已实现并冻结 | 设备身份、系统版本、CPU/内存基准利用率、接口状态概览、基础配置备份 |
| **standard** | Huawei + H3C + DPtech LSW + ADX 已支持 | 堆叠/主备状态、电源/风扇/温度环境、活跃告警提取、系统日志采样、时钟/NTP 状态 |
| **deep** | 规划预留 | 路由表深度比对、OSPF/BGP 邻居、NAT/安全会话、光模块收发光功率等专项 |

## 核心架构约束

1. **只读安全原则**：使用只读账号，严禁任何配置写入、保存（`save`）或非只读命令。
2. **设备清单唯一事实源**：以 `docs/device-inventory.json` 为准，严禁代码硬编码或推测设备参数。
3. **严格主机密钥安全**：Paramiko 客户端使用 TOFU 首次信任或失配拒绝，严禁自动忽略主机密钥校验。
4. **依赖极简控制**：严禁引入 Netmiko、ntc-templates、pandas、matplotlib、playwright 等庞大第三方依赖；SSH 客户端基于 Paramiko（`>=3.5,<4`）自研。
5. **单一事实源指引**：
   - 规则与约定：`AGENTS.md`
   - 当前阶段与动态进展：`PROGRESS.md`
   - 命令边界与成功定义：`docs/profiles.md`
   - 风险分级与日报算法：`docs/reporting.md`
   - 目录与编码规范：`docs/conventions.md`
