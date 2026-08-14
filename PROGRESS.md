# Progress — AI-OM-Platform

**Last Updated**: 2026-08-14

## Current Phase

阶段 1 — **basic 已冻结**；**Huawei standard 已在 dev-02（CSS）与 dev-08（S5720）跑通**。meta/summary 已分 profile。H3C/DPtech standard 未实现。

## Decisions（2026-08-14）

- **basic 冻结**：不再增加命令。
- **standard**：堆叠·环境·**活跃告警**·**限量日志/trap 采样（近 24h 解析侧过滤）**·**clock/ntp**；不做全量日志导出。
- **deep** / **Netmiko** / **Nornir**：占位 / 不引入 / 暂缓。
- **ntc-templates**：仅 standard/deep 可试点；basic 禁止。
- 资料：`资料库/迪普LSW6600交换机/` 已含命令手册 v6.2.3、典型配置 v7.0、用户手册 v6.1。
- Profile 单一事实源：`docs/profiles.md`。

## Done

- [x] 阶段 0 文档与清单；阶段 1 basic 全厂商最小验证 + 批量入口
- [x] basic 冻结；`docs/profiles.md`；文档对齐（PROJECT / conventions / AGENTS）
- [x] standard 命令表修订（日志策略 + clock/ntp + 明确不做项）
- [x] 迪普 LSW 官方手册入库
- [x] **P2 T1** dev-02 Huawei standard 命令点名（2026-08-14）
  - 对照表：`tests/fixtures/huawei_s12700e_standard/PROBE_RESULTS.md`
  - 要点：CSS 用 `display css status`；温度用 `display temperature all`；`display alarm active` 空输出=无告警；logbuffer **无 starttime**；trap/log size 50 约 0.3s / 8–10KB
  - basic 冒烟：`collect.py --profile basic --device-id dev-02` exit 0
- [x] **P2 T2** Huawei standard 最小实现（2026-08-14）
  - `profiles/standard.py` + `parsers/huawei_standard.py`；CLI `--profile standard`
  - 全部 optional；空 `display alarm active` → active_count=0
  - 实机：`collect.py --profile standard --device-id dev-02` exit 0；产物 stack/environment/alarms/clock/meta
  - basic 回归：`collect.py --profile basic --device-id dev-02` exit 0
  - 非 Huawei：`--profile standard --device-id dev-01` exit 2
- [x] **P2 T3** Huawei standard 第二台 + meta 分 profile（2026-08-14）
  - 真源：`meta_basic.json` / `meta_standard.json`；`summary_<profile>.json`；`meta.json` / `summary.json` 仅本次兼容
  - fixtures：`tests/fixtures/huawei_s5720_standard/`
  - 实机 exit 0：dev-08 standard+basic；dev-02 standard+basic 回归；两份 meta 共存
  - parser 最小适配：iStack / Slot-FanID / sensor=NA / 结构化告警行

## Next（执行顺序）

| # | Task | 说明 |
| --- | --- | --- |
| 1 | ~~dev-02 点名验证 Huawei standard~~ | 完成 |
| 2 | ~~实现 Huawei standard + CLI~~ | T2 完成 |
| 3 | ~~CLI `--profile standard`；basic 回归~~ | 完成 |
| 4 | ~~同厂商第二台 + meta 分文件~~ | **T3 完成** |
| 5 | H3C → DPtech standard 点名 | DPtech 对照 LSW 手册 |
| 6 | （可选）ntc 试点 | 仅表格式、schema 映射 |
| 7 | Windows 任务计划 | `--profile basic --all` 每日 |
| 8 | paramiko 5.x | 仅当设备侧 SSH 算法升级后评估 |

## Notes

- paramiko 内部属性：`cast` / `type: ignore`（conventions）
- 只读账号 nmclaw；运行时数据不入库
- 命令表与日志策略以 `docs/profiles.md` 为准，勿多处复制
- 同一天 basic + standard 产物共存；**真源**为 `meta_<profile>.json` / `summary_<profile>.json`；`meta.json` / `summary.json` 仅为最后一次
