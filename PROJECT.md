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
1. 统一采集与解析引擎（basic 已冻结；standard 进行中）
2. 分析、故障检测、配置备份
3. 报告与登记自动化
4. 调度与工作流
5. 拓扑 + 领导驾驶舱
6. 完善与硬化

## 采集 Profile

完整命令表、成功标准与解析策略见 **`docs/profiles.md`**（单一事实源）。

| Profile | 状态 | 每日默认内容 |
| --- | --- | --- |
| **basic**（冻结） | 已实现 | 身份、CPU/内存、接口概况、配置备份 |
| **standard** | 命令表 draft | 堆叠/主备、环境（电源/风扇/温度）、告警摘要 |
| **deep** | 占位 | 专项深度采集 |

basic **不再扩展命令**。有运维价值的堆叠/环境/告警归 standard。

## 约束

- 只读原则
- 厂商逻辑可扩展
- 本机与平台解耦（API）
- 设备清单是唯一真实数据源
- 目录结构与脚本模块化必须遵守 conventions.md
- 会话层：自研 Paramiko；**不引入 Netmiko**

## 编码与类型约定

- 采集相关代码须遵守 `docs/conventions.md` 中「类型、编码与第三方库」一节
- 网络 I/O 使用 bytes
- **硬规则**：访问第三方内部属性/方法（Pylance `reportAttributeAccessIssue`）必须用 `cast(Any, ...)` / `# type: ignore[attr-defined]` 并注释原因；禁止留红线，禁止全局关检查
- 依赖版本以 `requirements.txt` 为准（当前 paramiko 3.x）
- VSCode / Pylance 使用工作区 Python 解释器（见 `.vscode/settings.json`）
- pyright **CI 门禁**仍为建议增强项，不阻塞阶段 1 采集功能落地；与上条不冲突：写代码时仍须消掉已知内部属性告警
