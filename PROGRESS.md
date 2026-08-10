# Progress — AI-OM-Platform

**Last Updated**: 2026-08-10

## Current Phase
阶段 1（统一采集与解析引擎）— 单设备公共框架已打通

## Done
- [x] 项目目录与 Git 初始化
- [x] 设备清单完善（22 台，Huawei / H3C / DPtech）
- [x] 架构确认：本机采集 + 后期虚拟机平台（API 交互）
- [x] 定时任务思路确认（本机 Windows 任务计划程序驱动纯 Python 脚本）
- [x] 开发顺序确认：先单设备打通公共框架，再扩展同厂商，最后引入新厂商
- [x] 基础巡检内容（basic profile）确认
- [x] 目录结构约定确认（日期优先 + 设备 id）
- [x] 阶段 1 最小可验证单元：`dev-02`（172.16.102.8 / Huawei S12700E）完整链路
  - [x] 可复用 SSH 封装（paramiko：超时、重试、华为 `---- More ----` 自动处理、可选 `screen-length 0 temporary`）
  - [x] 私钥路径可配置（`AION_SSH_KEY` / `config/settings.yaml` / 回退候选）
  - [x] basic profile 采集：version / esn / cpu / memory / interface brief / current-configuration
  - [x] raw 落盘：`raw/YYYY-MM-DD/dev-02/*.txt`
  - [x] 结构化 JSON：`data/YYYY-MM-DD/dev-02/{meta,identity,resources,interfaces,config_backup}.json`
  - [x] 配置备份副本：`backups/YYYY-MM-DD/dev-02.cfg`
  - [x] CLI：`python scripts/collect_basic.py --device-id dev-02`（退出码 0/1/2）
  - [x] 实机验证通过（2026-08-10，全部 required 命令成功）

## Next
1. 用同厂商第二台设备（建议 `dev-08` S5720 或 `dev-21` S5735S）验证框架通用性（密钥/算法/命令差异）
2. 完善华为解析插件（堆叠、告警摘要、环境状态等）
3. 再引入 H3C 解析与命令 profile
4. 批量入口与 Windows 任务计划程序调度（仍保持纯 Python、不调模型）

## Notes
- 统一只读账号：nmclaw
- `dev-02` OpenSSH 配置使用 `~/.ssh/nmclaw_ecdsa`；本机 `config/settings.yaml` 已指向该密钥（该文件 gitignore）
- 部分老旧网元需要允许 legacy SSH 算法（`ssh.allow_legacy_algorithms`）
- 172.16.103.0 为 /23 可用主机地址，已在设备 notes 中标注
- 虚拟机暂未申请，待采集稳定后再评估资源
- 日常运行不调用模型，模型仅用于开发与复杂分析
- 运行时数据不入库：`raw/`、`data/`、`logs/`、`temp/`、`backups/`（已写入 `.gitignore`）
