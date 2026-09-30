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

**默认部署**：单台 Windows 一体——采集、文件真源（`raw/` `data/` `reports/` `backups/`）、驾驶舱只读 SQLite
索引在同一台机器上。不以独立平台服务器或麒麟 VM 为现行方案。本机页面 Web 属 Phase 5 V2：LAN-48 Read Model / API 已落地；LAN-49
前端壳已落地；LAN-50 态势首页已落地；LAN-51 设备详情已落地；LAN-52 当日巡检已落地；LAN-53 前端修正已落地；LAN-54 态势密度已落地；LAN-68
离线运行时交付已落地；LAN-70 索引进日批已落地；LAN-71 数据质量字段进契约已落地；LAN-69 工作台行为与契约测试已落地；LAN-79 工作台页面打进交付物已落地；LAN-67
采集机验收已落地；LAN-73 换机迁移说明已落地；LAN-72 程序与数据目录分离已落地；LAN-74 离线许可校验钩子已落地。
LAN-112 日批包装已落地（PR #37）。LAN-107 SSH 读循环已落地（#38）。LAN-108 日报缺 summary 已落地（#39）。
LAN-109 空闲超时缓冲落盘已落地（main `81baa58`）。当前记录票是 LAN-121。
采集机不在办公网时不要采集。2026-09-25 回办公网后只补日报再登记。
2026-09-26 至 2026-09-28 按 basic、standard、日报、登记顺序重跑。

- **采集与文件真源**：SSH 只读登录、采集、本地解析、定时任务、落盘。日检 / 日报 / 登记表运行时不调用模型。
- **本机驾驶舱**（Phase 5）
**现状（LAN-48–55 已落地；LAN-68 离线运行时交付已落地；LAN-70 索引进日批已落地；LAN-71 数据质量字段进契约已落地；LAN-69
工作台行为与契约测试已落地；LAN-79 工作台页面打进交付物已落地；LAN-67 采集机验收已落地；LAN-73 换机迁移说明已落地；LAN-72
程序与数据目录分离已落地；LAN-74 离线许可校验钩子已落地）**：只读
    SQLite 索引已落地（LAN-44，`data/cockpit.sqlite`，派生、不提交）。LAN-45/46 本机 Web（四块页 / NOC 一屏 /
    `run_cockpit.py` / 8765）已撤回。Read Model / API：`scripts/serve_cockpit_api.py` 绑 `127.0.0.1`（默认
    8766），同进程托管仓库内 `frontend/dist`。采集机启动见 `docs/ops-windows-cockpit.md`（拉代码 + `.venv` +
    `run_cockpit_api.ps1`，不注册任务计划，不装 Node）。换机见 `docs/ops-windows-migrate.md`。日批 04:15
    登记表之后自动 rebuild。`/` 为今日态势 + 14 日矩阵 + 六个小模块。`/device/:id`
    为单设备钻取（含时钟 / parse / basic·standard）。`/day` 为当日筛选 + 已有归档导出。日期贯穿三页；矩阵为首页主体。行为由
    `tests/test_cockpit_behavior.py` 锁住（无 Playwright）。
  - **V2 产品定位**（已锁定；第一票 LAN-48）：离线、只读、桌面优先的运维数据工作台。首页=态势；设备×日期健康矩阵=趋势；当日巡检=明细；设备详情=钻取；正式日报 HTML /
    登记表 xlsx=归档导出。不做 Zabbix 实时监控，不含拓扑。
  - **V2 技术边界**：开发可用 React + TypeScript + Vite + ECharts；生产只跑 Python stdlib HTTP + 构建好的
    `frontend/dist`。运行时无 Node、无外网、无 SSH 采集、无模型、无业务写入。前端不直接读 `analysis.json` 字段，走 Cockpit Read Model
    / API。
- **索引与安装包**：SQLite 索引已落地。MSI 推迟。离线许可钩子 LAN-74 已落地（默认不强制；无在线激活 / 无硬件绑定 / 无签名）。

历史「本机推 API → 后期 Linux/麒麟虚拟机收数据看板」双机方案已被 2026-09-15 决策取代。

**运行时原则**：日常巡检由独立 Python 脚本执行，不依赖模型实时调用。

## 阶段

0. 环境与规范、设备清单、核心文档（已完成）
1. 统一采集与解析引擎（basic 已冻结；Huawei + H3C + DPtech LSW + ADX standard 已通）
2. 分析、故障检测、配置备份（日报：分析引擎 + 管理级 HTML）
3. 报告与登记自动化
4. 调度与工作流
5. 本机驾驶舱（索引已落地；LAN-48 API 已落地；LAN-49 前端壳已落地；LAN-50 态势首页已落地；LAN-51 设备详情已落地；LAN-52 当日巡检已落地；LAN-53
   前端修正已落地；LAN-54 态势密度已落地；LAN-68 离线运行时交付已落地；LAN-70 索引进日批已落地；LAN-71 数据质量字段进契约已落地；LAN-69 工作台行为与契约测试已落地；LAN-79
   工作台页面打进交付物已落地；LAN-67 采集机验收已落地）
6. 硬化与授权（LAN-73 换机迁移说明已落地；LAN-72 程序与数据目录分离已落地；LAN-74 离线许可校验钩子已落地）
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

领域细节以 docs 为准，本文件只做摘要：Profile → `docs/profiles.md`；日报 → `docs/reporting.md`；目录/CLI/类型 →
`docs/conventions.md`。依赖以 `requirements.txt` 为准（paramiko 3.x、jinja2、openpyxl）。
