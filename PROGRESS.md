# Progress — AI-OM-Platform

**Last Updated**: 2026-08-14

## Current Phase

阶段 1（统一采集与解析引擎）— **basic 已全量跑通并冻结**；下一步为 standard profile（命令表 draft 见 `docs/profiles.md`）。

## Decisions（2026-08-14）

- **basic 冻结**：以当前 `profiles/basic.py` 命令集为准，不再增加告警/堆叠/环境。
- **standard**：新建 profile；承担堆叠/主备、环境、告警摘要；命令表初稿在 `docs/profiles.md`，实现前须实机点名验证。
- **deep**：仅占位。
- **Netmiko**：放弃引入；会话层保持自研 Paramiko。
- **ntc-templates**：允许在 standard/deep 表格式命令试点；basic 禁止依赖；分流规则见 `docs/profiles.md`。
- **Nornir**：暂不考虑并行。
- 文档：新增 `docs/profiles.md` 为 profile 单一事实源；`PROJECT.md` / `conventions.md` / `AGENTS.md` 已对齐。

## Done

- [x] 项目目录与 Git 初始化
- [x] 设备清单完善（22 台，Huawei / H3C / DPtech）
- [x] 架构确认：本机采集 + 后期虚拟机平台（API 交互）
- [x] 定时任务思路确认（本机 Windows 任务计划程序驱动纯 Python 脚本）
- [x] 开发顺序确认：先单设备打通公共框架，再扩展同厂商，最后引入新厂商
- [x] 基础巡检内容（basic profile）确认并**冻结**（2026-08-14）
- [x] 目录结构约定确认（日期优先 + 设备 id）
- [x] 阶段 1 最小可验证单元：`dev-02`（172.16.102.8 / Huawei S12700E）完整链路
  - [x] 可复用 SSH 封装（paramiko：超时、重试、华为 `---- More ----` 自动处理、可选 `screen-length 0 temporary`）
  - [x] 私钥按设备 inventory 字段 `ssh_key` 解析（`~/.ssh/<ssh_key>`）
  - [x] basic profile 采集：version / esn / cpu / memory / interface brief / current-configuration
  - [x] raw 落盘：`raw/YYYY-MM-DD/dev-02/*.txt`
  - [x] 结构化 JSON：`data/YYYY-MM-DD/dev-02/{meta,identity,resources,interfaces,config_backup}.json`
  - [x] 配置备份副本：`backups/YYYY-MM-DD/dev-02.cfg`
  - [x] CLI：`python scripts/collect_basic.py --device-id dev-02`（退出码 0/1/2）
  - [x] 实机验证通过（2026-08-10，全部 required 命令成功）
- [x] 同厂商第二台通用性验证：`dev-08`（172.16.102.245 / Huawei S5720）
- [x] 新厂商最小验证：H3C / DPtech；同厂商防火墙 / WLC / 交换机类型覆盖
- [x] 设备级 SSH 密钥映射（inventory 唯一来源）
- [x] 全量 22 台 `ssh_key` 补全；basic `--all` 22/22 成功
- [x] 统一采集入口 + basic 顺序批量
- [x] Profile 约定文档：`docs/profiles.md`（basic 冻结 + standard 命令表 draft）

（各设备差异对比表仍保留于下文 Notes，后续可外移至 `docs/vendor-notes/`。）

## Next

1. **standard**：在 dev-02（Huawei 堆叠核心）点名验证 `docs/profiles.md` 中 Huawei draft 命令可用性，落 raw fixtures
2. 实现 `profiles/standard.py` + `parsers/huawei_standard.py` 最小字段（stack / environment / alarms）
3. 同厂商第二台 → H3C → DPtech standard
4. CLI 放开 `--profile standard`；basic 路径回归不得破坏
5. 评估 ntc-templates 仅对 standard 中稳定表格式命令试点（遵守分流规则）
6. 用统一入口配置 Windows 任务计划程序（`--profile basic --all`）
7. 设备侧升级 SSH 算法后，再评估 paramiko 是否升回 5.x

## Notes

- 访问 paramiko 内部属性属硬规则：必须 `cast` / `type: ignore`，禁止留 Pylance `reportAttributeAccessIssue`（见 conventions.md）
- 统一只读账号：nmclaw
- 运行时数据不入库：`raw/`、`data/`、`logs/`、`temp/`、`backups/`（已写入 `.gitignore`）
- 日常运行不调用模型；虚拟机待采集稳定后再申请
- Profile 细节以 `docs/profiles.md` 为准，勿在多个 MD 重复粘贴命令表

### dev-02 vs dev-08 差异（Huawei 通用性验证）

| 项 | dev-02（S12700E 核心堆叠） | dev-08（S5720 接入） |
| --- | --- | --- |
| 管理 IP | 172.16.102.8 | 172.16.102.245 |
| 密钥（OpenSSH IdentityFile） | `~/.ssh/nmclaw_ecdsa` | `~/.ssh/nmclaw_rsa` |
| SSH KEX（设备侧） | 现代算法可协商 | **仅** `diffie-hellman-group-exchange-sha1` / `group14-sha1` |
| 公钥签名 | ECDSA，无 rsa-sha2 问题 | RSA；必须用 **ssh-rsa**（禁用 rsa-sha2-* 后成功） |
| 基本命令 | 与 basic profile 相同 6 条，均可执行 | 相同，均可执行 |
| `display version` | 多机框/板卡长输出；型号行含 “Terabit Routing Switch” | 单框短输出；`Software Version` 行单独存在 |
| `display esn` | `ESN of chassis 1/2: ...`（堆叠双框） | `ESN of slot 0: ...` |
| CPU / 内存 | 格式同类（Usage % / Memory Using Percentage Is） | 同类，解析成功 |
| 接口 brief | 规模大（约 230+ 口） | 规模小（约 50+ 口） |
| 运行配置体积 | 更大（约 30KB 量级） | 较小（约 17KB 量级） |
| Paramiko | 3.5.x + `allow_legacy_algorithms` | 同左（**Paramiko 5 无法连接本机**，因无 SHA-1 KEX） |

兼容性结论：公共框架可复用；差异主要在密钥路径与 SSH 算法栈。

### 其他厂商/类型差异

完整对比表（Huawei vs H3C、CMW5/7、DPtech LB vs switch、防火墙、WLC 等）见本文件历史版本或后续 `docs/vendor-notes/`。要点未变：公共采集编排不按 hostname/IP 分叉；厂商差异走命令表 + 解析插件。
