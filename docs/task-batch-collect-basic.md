# 统一采集入口 + basic 批量（顺序、可汇总）

Task: 统一采集入口 + basic 批量（顺序、可汇总）
背景与已定决策

阶段 1 各厂商/类型 basic 单设备验证已完成；全量 ssh_key 已补全。
批量与单设备必须共用同一套编排，禁止再写一套平行逻辑。
Profile 分层：当前只实现 basic；不实现 standard/deep。
执行策略：单进程、按 inventory 顺序；单台失败记录后继续；结束输出汇总。
计划任务以后只调用本入口（例如 --profile basic --all），本次不必配置 Windows 任务计划程序。

目标

提供统一 CLI 入口，支持：
单设备：--profile basic --device-id `<id>`
批量：--profile basic --all

批量只处理同时满足以下条件的设备：
enabled: true
已配置非空 ssh_key（文件名 only）
该 vendor 的 basic profile 已实现（Huawei / H3C / DPtech）

保持现有落盘约定（raw/、data/、backups/，日期优先 + device id）；meta 中继续标明 profile: basic。
结束时打印明确汇总（成功/失败设备、失败原因摘要）；日志如写入 logs/，须符合 gitignore，勿提交运行时日志。

CLI 约定
主入口形态（命名可等价微调，语义必须一致）：
python scripts/collect.py --profile basic --device-id dev-02
python scripts/collect.py --profile basic --all
规则：

--profile：当前仅允许 basic；其它值明确报错（退出码 2）。
--device-id 与 --all 互斥，且必须具备其中之一。
退出码：
0：全部应采设备成功
1：至少一台采集失败（批量场景）
2：参数 / 清单 / 不支持的 profile 等配置错误

可选（非必须）：--fail-fast（遇首台失败即停）。默认必须是「失败继续」。

实现要求

复用现有 collect_basic / SSH / inventory / paths / parsers；禁止复制粘贴第二套采集核心。
若保留 scripts/collect_basic.py，应改为薄封装（转调统一入口）或在文档中标明弃用路径；推荐以统一 scripts/collect.py 为主入口。
批量顺序：按 docs/device-inventory.json 数组顺序（若做稳定排序，须在 PROGRESS 中写明规则）。
不引入并行、线程池、异步批量。
不新增 standard/deep profile，不扩展 basic 命令表「变相加深」。
只读；任何写配置操作禁止。
更新 PROGRESS.md、CHANGELOG.md；如 CLI/约定有变，同步 docs/conventions.md（简明即可）。

禁止

实现 standard/deep，或把告警 / 堆叠 / AP 等塞进 basic
为批量单独复制 SSH / 解析 / 落盘逻辑
按 hostname/IP 写特殊分支
默认并行采集
配置 Windows 任务计划程序（留到下一步）
提交 raw / data / backups / logs 运行时数据

验证标准

单设备回归：python scripts/collect.py --profile basic --device-id dev-02退出码 0；落盘正常。
批量：python scripts/collect.py --profile basic --all
对 inventory 中符合条件的设备顺序尝试采集
单台失败不阻断后续
结束有明确成功/失败汇总
全成功则退出码 0，否则 1

错误参数（如 --profile standard，或既不传 --all 也不传 --device-id）→ 退出码 2。
不破坏既有 Huawei / H3C / DPtech basic 能力。

完成定义

代码与文档已更新并推送 GitHub
本地已实际跑通「单台 + --all」至少一轮（允许个别环境失败设备出现在汇总里，但入口行为必须正确）
