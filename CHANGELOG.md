# Changelog

## Unreleased

### Added

- **P3 T1：每日巡检报告 MVP + 关闭开放项（2026-08-17）**
  - `scripts/generate_daily_report.py` + `src/aion/report.py`：从 `data/YYYY-MM-DD/` 生成 `reports/YYYY-MM-DD/daily_inspection.md`
  - 批次摘要、失败设备、CPU/内存/告警/NTP/备份要点；缺文件降级说明；不调用模型
  - 退出码：`0` 已写出 / `2` 参数错误或当日 `data/` 目录不存在
  - 单测：`tests/test_daily_report.py`
- **P2 T12：Windows 每日 standard `--all` 任务计划（2026-08-17）**
  - `scripts/run_standard_all.ps1` + `docs/ops-windows-standard-schedule.md`；任务 `AI-OM-standard-daily` 每天 03:30
  - 立即运行 LastTaskResult=0；`summary_standard.json` eligible=22 / attempted=22 / succeeded=22 / failed=0 / skipped=0
  - 未改 `AI-OM-basic-daily`；未改命令表；未提交 raw/data/密钥
- **P2 T11：Windows 每日 basic `--all` 任务计划（2026-08-17）**
  - `scripts/run_basic_all.ps1` + `docs/ops-windows-basic-schedule.md`；任务 `AI-OM-basic-daily` 每天 02:30
  - 立即运行验证：LastTaskResult=0；`summary_basic.json` eligible=22 / attempted=22 / succeeded=22 / failed=0 / skipped=0
  - 未改 basic 命令表；未注册 standard 日批；未提交 raw/data/密钥
- **P2 T10：standard `--all` 冒烟（2026-08-17）**
  - `python scripts/collect.py --profile standard --all` exit 0
  - eligible=22 / attempted=22 / succeeded=22 / failed=0 / skipped=0
  - 真源 `data/2026-08-17/summary_standard.json`；抽查 Huawei/H3C/LSW/ADX 四类 meta 与产物齐全
  - 未改 basic；未提交 raw/data
- **P2 T9：DPtech ADX standard 最小实现（dev-03，2026-08-17）**
  - 独立 `_DPTECH_ADX_STANDARD`（9 条 optional，无 vsm/alarm）；`parse_dptech_standard` 按 `ha`/`stack` 分流
  - schema：`stack_type=hotbackup`；环境解析 `Power[n]`/`Fan[n]`（不破坏 LSW Frame[]）；`active_count=0`
  - 实机 dev-03 standard+basic exit 0；dev-05 LSW / dev-02 Huawei standard 回归 exit 0
  - 未改 basic；未引入 Netmiko / ntc
- **P2 T8：DPtech ADX standard 命令点名（dev-03 ADX3000，2026-08-16）**
  - 仅探测 + fixtures：`tests/fixtures/dptech_adx3000_standard/`；脚本 `scripts/probe_dptech_adx_standard.py`
  - 手册 v5.0 + 实机：`show device` / `show hotbackup state` / `show hotbackup configuration` / `show environment*` / `show logging syslog recent 50` / `show clock` / `show ntp status`
  - 无 VSM（`show vsm` unknown）；无独立 `show alarm`；**未**实现 ADX collect/parser，standard 对 loadbalancer 仍 exit 2
  - 未改 LSW 命令表，未改 basic
- **P2 T7：DPtech LSW standard 最小实现（dev-05，2026-08-16）**
  - `src/aion/profiles/standard.py` 支持 DPtech **switch only**；`src/aion/parsers/dptech_standard.py`
  - schema 对齐：`stack`（`stack_type=vsm`）/ `environment` / `alarms`（active=0）/ `clock`
  - 日志 `show logging syslog recent 50` ISO 时间戳可解析；ADX `--profile standard` 仍 exit 2
  - 实机 dev-05 standard+basic exit 0；dev-01 / dev-02 standard 回归 exit 0
- **P2 T6：DPtech LSW standard 命令点名（dev-05 LSW6600，2026-08-16）**
  - 仅探测 + fixtures：`tests/fixtures/dptech_lsw6600_standard/`；脚本 `scripts/probe_dptech_standard.py`
  - 手册 v6.2.3 + 实机：`show device` / `show vsm` / `show environment*` / `show logging syslog recent 50` / `show clock` / `show ntp status`
  - 无独立 `show alarm`；**未**实现 DPtech collect/parser，standard 对 DPtech 仍 exit 2
- **P2 T5：H3C standard 最小实现（dev-01，2026-08-14）**
  - `src/aion/profiles/standard.py` 支持 H3C；`src/aion/parsers/h3c_standard.py`
  - schema 与 Huawei 对齐：`stack`（`stack_type=irf`）/ `environment` / `alarms` / `clock`
  - H3C 时钟（`HH:MM:SS bj … MM/DD/YYYY`）与日志（`%Mon DD HH:MM:SS:mmm YYYY`）可解析，近 24h 过滤可用
  - `display trapbuffer` 本机 unrecognized，未加入命令表；全部 required=False
  - 实机 dev-01 standard+basic exit 0；dev-02 Huawei standard 回归 exit 0
- **P2 T4：H3C standard 命令点名（dev-01 S10506，2026-08-14）**
  - 仅探测 + fixtures：`tests/fixtures/h3c_s10506_standard/`；脚本 `scripts/probe_h3c_standard.py`
  - `docs/profiles.md` H3C 段改为已点名 draft；**未**实现 H3C collect/parser，standard 对 H3C 仍 exit 2
- **P2 T3：Huawei standard 第二台（dev-08 S5720）+ meta 分 profile（2026-08-14）**
  - 设备 meta 真源：`meta_basic.json` / `meta_standard.json`；日级 `summary_<profile>.json`；`meta.json` / `summary.json` 仅本次兼容
  - 点名 fixtures：`tests/fixtures/huawei_s5720_standard/`（iStack、无电源表、Slot/FanID、sensor=NA、1 条活跃告警）
  - parser 最小兼容上述格式；命令表仍全部 optional；未实现 H3C/DPtech standard
- **P2 T2：Huawei standard 最小实现（2026-08-14）**
  - `src/aion/profiles/standard.py` + `src/aion/parsers/huawei_standard.py`（纯自研，无 ntc）
  - CLI：`python scripts/collect.py --profile standard --device-id <id>`（仅 Huawei；其它厂商 exit 2 / 批量 skip）
  - 产物：`stack.json` / `environment.json` / `alarms.json` / `clock.json` / `meta.json`（`profile: standard`）
  - 命令全部 optional；空告警 = 0；近 24h 日志解析侧过滤
  - 单测：`tests/test_huawei_standard.py`（含空 alarm fixture）
- **P2 T1：dev-02 Huawei standard 命令点名（2026-08-14）**
  - 实机探测 S12700E-8 CSS；fixtures：`tests/fixtures/huawei_s12700e_standard/`
  - 对照表：同目录 `PROBE_RESULTS.md`；探测脚本 `scripts/probe_huawei_standard.py`（不改 basic / 不实现 standard profile）
  - 实机要点：`display css status`、`display temperature all`、空的 `display alarm active`、`display trapbuffer/logbuffer size 50`、`display ntp status`；logbuffer 无 starttime
- **standard 命令表修订（2026-08-14）**
  - `docs/profiles.md`：纳入活跃告警 + **限量 log/trap 采样**（近 24h 解析侧过滤）+ **display clock / ntp status**
  - 明确不做：全量日志导出、邻居/路由/光模块（归 deep）
  - 资料库已含迪普 LSW6600 命令手册 v6.2.3、典型配置手册 v7.0、用户手册 v6.1
- **Profile 约定冻结与初稿（2026-08-14）**
  - `docs/profiles.md`；basic 冻结；不引入 Netmiko；解析自研
  - PROJECT / conventions / AGENTS / PROGRESS 对齐
- **统一采集入口 + basic 顺序批量（2026-08-13）** 及阶段 1 各厂商最小验证（见既有条目与 PROGRESS）

### Changed

- standard 范围：由「仅堆叠/环境/告警」扩展为含日志采样与时钟；日志为限量采样而非全量
- 文档：basic 与代码对齐；PROGRESS 压缩差异表；AGENTS 去掉 netmiko 优先表述
- **P3 T1 决策（2026-08-17）**：不引入 ntc-templates（basic/standard/deep 均不采用）；paramiko 维持 `>=3.5,<4`，设备侧 SSH 算法升级并另开专项评估前不升主版本。路线图不再将这两项列为待办。
