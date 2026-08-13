# Progress — AI-OM-Platform

**Last Updated**: 2026-08-13

## Current Phase

阶段 1（统一采集与解析引擎）— Huawei 交换机 / 防火墙 / WLC、H3C 交换机 / 防火墙、DPtech 负载均衡 / 交换机均已最小验证；全量设备 `ssh_key` 已补全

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
  - [x] 私钥按设备 inventory 字段 `ssh_key` 解析（`~/.ssh/<ssh_key>`）
  - [x] basic profile 采集：version / esn / cpu / memory / interface brief / current-configuration
  - [x] raw 落盘：`raw/YYYY-MM-DD/dev-02/*.txt`
  - [x] 结构化 JSON：`data/YYYY-MM-DD/dev-02/{meta,identity,resources,interfaces,config_backup}.json`
  - [x] 配置备份副本：`backups/YYYY-MM-DD/dev-02.cfg`
  - [x] CLI：`python scripts/collect_basic.py --device-id dev-02`（退出码 0/1/2）
  - [x] 实机验证通过（2026-08-10，全部 required 命令成功）
- [x] 同厂商第二台通用性验证：`dev-08`（172.16.102.245 / Huawei S5720）
  - [x] 现有 CLI 采集 basic profile 成功（退出码 0）
  - [x] raw / data / backups 按 conventions 落盘
  - [x] 密钥：inventory `ssh_key=nmclaw_rsa`（未硬编码路径）
  - [x] 兼容性最小调整：legacy KEX + 禁用 rsa-sha2 公钥签名；依赖 pin 至 paramiko 3.x
  - [x] 回归：`dev-02` 在相同代码路径下仍采集成功
- [x] 新厂商最小验证：`dev-01`（172.16.102.254 / H3C S10506）
  - [x] H3C basic 命令表：version / device manuinfo / cpu-usage / memory / interface brief / current-configuration
  - [x] H3C 轻量解析：`src/aion/parsers/h3c_basic.py`（identity / resources / interfaces）
  - [x] SSH 最小兼容：剥离登录横幅 NUL；会话级分页禁用增加 `screen-length disable`
  - [x] 密钥：inventory `ssh_key=nmclaw_rsa`（未硬编码路径）
  - [x] 实机验证通过（2026-08-12，全部 required 命令成功，退出码 0）
  - [x] raw / data / backups 按 conventions 落盘
- [x] H3C 同厂商第二台通用性验证：`dev-14`（172.16.102.249 / S5120-28C-EI，Comware 5.20）
  - [x] 现有 CLI + H3C basic profile 采集成功（退出码 0）
  - [x] raw / data / backups 按 conventions 落盘
  - [x] 密钥：inventory `ssh_key=nmclaw_rsa`（未硬编码路径）
  - [x] 兼容性最小调整：CMW5 接口命令 `display brief interface`；解析兼容 CMW5 内存/CPU/接口表格式
  - [x] 回归：H3C 解析对 dev-01（CMW7）raw 仍可用（identity/cpu/mem/interfaces）
- [x] 设备级 SSH 密钥映射（inventory 为唯一来源，2026-08-12）
  - [x] inventory 字段 `ssh_key`（文件名 only）→ 固定解析 `~/.ssh/<ssh_key>`
  - [x] 缺少 `ssh_key` → 明确失败，CLI 退出码 2
  - [x] 取消全局私钥主机制：不再用 `settings.private_key_path` / `AION_SSH_KEY` / 多密钥轮询
  - [x] 已验证设备补全：dev-02=`nmclaw_ecdsa`；dev-01/08/14=`nmclaw_rsa`
  - [x] 文档：`conventions.md`、`settings.example.yaml`
  - [x] 实机回归（不设 AION_SSH_KEY）：dev-02 与 dev-01 均退出码 0
- [x] 新厂商最小验证：`dev-03`（172.16.102.1 / DPtech ADX3000-TS-XI 负载均衡）
  - [x] inventory：dev-03 / dev-04 补全 `ssh_key=nmclaw_rsa`
  - [x] DPtech basic 命令表：`show version` / `show device manuinfo` / `show cpu-usage` / `show memory` / `show ip interface brief` / `show running-config`
  - [x] 轻量解析：`src/aion/parsers/dptech_basic.py`（identity / resources / interfaces）
  - [x] SSH 最小兼容：分页符 `--More(CTRL+C break)--`；More 后静默补发空格（迪普翻页）；`unknown command` 识别；发送保证写满
  - [x] 实机验证通过（2026-08-12，全部 required 命令成功，退出码 0）
  - [x] raw / data / backups 按 conventions 落盘（配置约 430KB）
- [x] 同厂商不同设备类型：`dev-07`（172.16.255.30 / Huawei USG9560 防火墙，2026-08-12）
  - [x] inventory：`ssh_key=nmclaw_ecdsa`（文件名 only；与本机 OpenSSH Host 配置一致）
  - [x] **复用现有 Huawei 六条 basic 命令**（version / esn / cpu-usage / memory-usage / interface brief / current-configuration）；防火墙与交换机共用命令表，无需按 hostname/IP 分叉；`get_basic_commands` 接受可选 `device_type` 供后续扩展
  - [x] 解析仍走 `parsers/huawei_basic.py`：最小增强（跳过 USG 板卡级 SoftWare 行覆盖产品版本；接口名前缀兼容 Aux / Virtual-if 等）
  - [x] SSH：现有 legacy KEX + 华为分页即可，**无额外 SSH 改动**
  - [x] 实机两次采集均退出码 0；raw / data / backups 按 conventions 落盘（配置约 98KB）
  - [x] 单元测试：`tests/test_huawei_basic_firewall.py` + live raw fixtures

- [x] 全量补全 inventory `ssh_key`（2026-08-12）
  - 对照本机 `~/.ssh/config` IdentityFile 基名填写；仅写文件名
  - 既有不变：dev-02/07=`nmclaw_ecdsa`；dev-01/03/04/08/14=`nmclaw_rsa`
  - 新补 15 台均为 `nmclaw_rsa`：dev-05/06/09/10/11/12/13/15/16/17/18/19/20/21/22
  - 全部 22 台 `enabled: true` 设备均具备非空 `ssh_key`
  - 冒烟（已支持类型）：dev-10（Huawei 交换机）、dev-15（H3C 交换机）、dev-04（DPtech LB 备机）均退出码 0，raw/data 落盘

- [x] 同厂商不同设备类型：`dev-05`（172.16.102.3 / DPtech LSW6600-24XGS2CQ 交换机，2026-08-13）
  - [x] inventory：`ssh_key=nmclaw_rsa`（文件名 only，此前已补全）
  - [x] 复用 DPtech basic 命令表（show version / device manuinfo / cpu-usage / memory / ip interface brief / running-config）；交换机按 **vendor + device_type** 增加可选 `show interface status`（L2/物理口）；未按 hostname/IP 写死
  - [x] 解析最小兼容：`parsers/dptech_basic.py` 识别 `The CPU usage is N(%).`；接口择优使用 status 表（失败字段允许 null）
  - [x] SSH：现有 DPtech More / 分页禁用回退即可，**无额外 SSH 改动**（偶发 ed25519 host-key 校验失败由既有重试吸收）
  - [x] 实机采集退出码 0；全部 required 成功；optional status 成功；raw / data / backups 按 conventions 落盘（配置约 10KB）
  - [x] 资料库：ADX 运维手册不适配交换机；已保存官网 LSW6600 彩页与文档入口（`资料库/迪普LSW6600交换机/`）
  - [x] 单元测试：`tests/test_dptech_basic_switch.py` + `tests/fixtures/dptech_{lsw6600,adx3000}/`（ADX 回归仍通过）
  - [x] 差异记录见下方（ConPlat 版本、CPU 文案、VSM 双框 SN、接口命令、配置体积）

- [x] 同厂商不同设备类型：`dev-16`（172.16.106.125 / Huawei AC6005-8-PWR 无线控制器，2026-08-13）
  - [x] inventory：`ssh_key=nmclaw_rsa`（文件名 only，此前已补全）
  - [x] **复用现有 Huawei basic 六命令**与 `parsers/huawei_basic.py`；WLC 与交换机/防火墙共用命令表，**无需**按 hostname/IP 写死，也未按 device_type 分叉命令
  - [x] SSH 最小兼容：旧栈 `SSH-2.0-HUAWEI-1.5` 对 Paramiko 默认「一次签发公钥」无响应；改为 RFC 4252 两步公钥（先无签名探测 PK_OK，再签名）。仅当 remote version 含 `HUAWEI-1.5` 时走此路径，其它设备仍走 signed-only
  - [x] 采集编排最小增强：短输出中识别 `Unrecognized command` / `unknown command` 等为命令失败，**不把报错文本写入 backups/**
  - [x] 实机采集退出码 0；全部 required 命令成功；raw / data / backups 按 conventions 落盘（配置约 14KB）
  - [x] 回归：dev-10（Huawei S5720）与 dev-15（H3C S5120）在新 SSH 路径下仍可登录并执行 `display version`
  - [x] 单元测试：`tests/test_huawei_wlc.py` + `tests/fixtures/huawei_ac6005/`

- [x] 同厂商不同设备类型：`dev-09`（172.16.255.26 / H3C SecPath M9006 防火墙，2026-08-12）
  - [x] inventory：`ssh_key=nmclaw_rsa`（文件名 only，此前已补全）
  - [x] **复用现有 H3C basic 命令表**（version / device manuinfo / cpu-usage / memory / interface brief / brief interface / current-configuration）；防火墙与交换机共用命令表，**无需**按 vendor+device_type 分叉，也未按 hostname/IP 写死
  - [x] 解析仍走 `parsers/h3c_basic.py`：**无需代码改动**；identity / resources / interfaces 主字段均可解析（失败字段允许 null）
  - [x] SSH：现有 NUL 剥离 + `screen-length disable` + More 处理即可，**无额外 SSH 改动**
  - [x] 实机采集退出码 0；raw / data / backups 按 conventions 落盘（配置约 250KB）
  - [x] 接口 brief：CMW7 语法 `display interface brief` 成功；CMW5 `display brief interface` 报 Unrecognized（optional，与 CMW7 交换机行为一致）

- [x] 统一采集入口 + basic 顺序批量（2026-08-13）
  - [x] 主入口：`python scripts/collect.py --profile basic --device-id <id>` / `--all`
  - [x] 批量与单设备共用 `collect_one` → 现有 `collect_basic`（SSH / 解析 / 落盘不另写一套）
  - [x] 顺序：`docs/device-inventory.json` **数组顺序**（不做稳定重排）
  - [x] 应采：`enabled: true` + 非空文件名 `ssh_key` + vendor ∈ {Huawei, H3C, DPtech}
  - [x] 单台失败记录后继续；可选 `--fail-fast`
  - [x] 退出码：0 / 1 / 2；`--profile` 非 basic 或缺少 `--device-id`/`--all` 为 2
  - [x] 批量汇总：`data/YYYY-MM-DD/summary.json` + 终端成功/失败/原因
  - [x] `scripts/collect_basic.py` 薄封装转调统一入口
  - [x] 未实现 standard/deep；未配置 Windows 任务计划程序
  - [x] 实机：`--device-id dev-02` 退出码 0；`--all` 22/22 成功（20:45–20:49），退出码 0
  - [x] 错误参数：`--profile standard` / 缺目标 / 同时传 `--all` 与 `--device-id` 均为退出码 2
  - [x] 单元测试：`tests/test_collect_cli.py`
  - [x] Pylance：`collect_batch` 循环内 `result: CollectResult | None` 与返回的 `BatchResult` 变量分离（`device_result` / `batch`）

## Next

1. 完善华为解析插件（堆叠、告警摘要、环境状态）
2. 用统一入口配置 Windows 任务计划程序（例如 `--profile basic --all`）
3. 评估设备侧升级 SSH 算法后，是否可将 paramiko 升回 5.x
4. 第二台华为防火墙回归或 H3C 解析增强（如 CPU details 对 `Slot N CPU M CPU usage` 行）
5. 从迪普下载中心补全 LSW6600 命令手册（需官网账号）

## Notes

- 访问 paramiko 内部属性属硬规则：必须 `cast` / `type: ignore`，禁止留 Pylance `reportAttributeAccessIssue`（见 conventions.md）
- 统一只读账号：nmclaw
- 运行时数据不入库：`raw/`、`data/`、`logs/`、`temp/`、`backups/`（已写入 `.gitignore`）
- 日常运行不调用模型；虚拟机待采集稳定后再申请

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

兼容性结论：公共框架（连接 / 分页 / 落盘 / CLI 退出码 / Huawei basic 命令表）可复用；差异主要在 **密钥路径** 与 **SSH 算法栈**，通过配置与 `allow_legacy_algorithms` 吸收，无需分叉采集逻辑。

### Huawei vs H3C 差异（dev-01 最小验证）

| 项 | Huawei（dev-02 / dev-08） | H3C（dev-01 / S10506） |
| --- | --- | --- |
| 管理 IP（示例） | 172.16.102.8 / .245 | 172.16.102.254 |
| 密钥 | ecdsa 或 rsa（按设备） | `~/.ssh/nmclaw_rsa` |
| 软件标识 | VRP Version / SoftWare Version | Comware Software, Version 7.1.070, Release 7557P01 |
| 序列号命令 | `display esn` | `display device manuinfo`（`DEVICE_SERIAL_NUMBER`，机框+多槽位） |
| 内存命令 | `display memory-usage` | `display memory`（多 Slot 的 `Mem:` + FreeRatio 表，单位 KB） |
| CPU 输出 | 单框或简化 Usage 行 | 多 Slot：`N% in last 5 seconds`；解析取各槽 max |
| 接口 brief | `PHY/Protocol` 列；`*down`=管理 down | `Link/Protocol`；`ADM`=管理 down；含 XGE / Vlan / RAGG / MGE |
| 分页禁用 | `screen-length 0 temporary` | `screen-length disable`（华为命令对本机无效，客户端顺序尝试） |
| 登录横幅 | 一般无 NUL | 版权横幅含 `\x00`，需剥离否则提示符匹配失败 |
| 提示符 | `<hostname>` | 同左（`<JYFWZX-9F-BG-Agg-S10506>`） |
| 配置体积（本次） | 约 17–30KB | 约 41KB |
| 解析模块 | `parsers/huawei_basic.py` | `parsers/h3c_basic.py` |

兼容性结论：公共采集编排、SSH 会话、落盘与 CLI **保持不变**；厂商差异通过 **basic 命令表 + 解析插件** 扩展。SSH 侧仅做最小兼容（NUL 剥离、双分页禁用命令、既有 More 处理复用）。

### dev-01 vs dev-14 差异（H3C 通用性验证）

| 项 | dev-01（S10506 汇聚） | dev-14（S5120-28C-EI 接入） |
| --- | --- | --- |
| 管理 IP | 172.16.102.254 | 172.16.102.249 |
| 密钥 | `~/.ssh/nmclaw_rsa` | 同左 |
| OpenSSH 侧算法提示 | 默认 + ssh-rsa | 配置中有 legacy KEX / `aes128-cbc` / hmac-sha1（本次 Paramiko 既有 legacy 设置可连） |
| 软件 | Comware **7.1.070** Release 7557P01 | Comware **5.20** Release 2202P06 |
| 机框形态 | 多槽位机框（多 LPU/MPU） | 单框固定端口接入 |
| 序列号 | `display device manuinfo`：Chassis + 多 Slot | 同命令：单 `slot 1` 一条 SN |
| CPU | 多 Slot `Slot N CPU M CPU usage` + 5s% | 单 Slot：`Slot 1 CPU usage` + 5s%（无 CPU 编号） |
| 内存 | 多 Slot `Mem:` + FreeRatio 表（KB） | 单框：`System Total Memory(bytes)` / `Used Rate: N%` |
| 接口 brief 命令 | `display interface brief`（CMW7） | **`display brief interface`**（CMW5；CMW7 语法报 Wrong parameter） |
| 接口 brief 格式 | 单表 Link/Protocol；`ADM` | route + bridge 两段表；bridge 为 Link/Speed/Duplex；`ADM DOWN` |
| 接口规模（本次） | total 92 | total 30（含 NULL0/Vlan/GE） |
| 配置体积（本次） | ~41KB | ~6KB |
| 解析 | 同一 `parsers/h3c_basic.py` | 同左（双接口命令 + CMW5 格式分支） |

兼容性结论：H3C **命令表与解析插件可跨 CMW5/CMW7 复用**；主要差异在 **接口 brief 命令词序** 与 **资源输出版式**。公共框架无需分叉；profile 同时采集两种 brief 语法（均为 optional），解析择优使用有效表。

### Huawei / H3C vs DPtech 差异（dev-03 最小验证）

| 项 | Huawei / H3C | DPtech（dev-03 / ADX3000-TS-XI） |
| --- | --- | --- |
| 管理 IP（示例） | 交换机 | 172.16.102.1 |
| 设备类型 | switch | loadbalancer |
| 密钥 | ecdsa 或 rsa | `~/.ssh/nmclaw_rsa` |
| CLI 风格 | `display ...` | **`show ...`**（Conplat） |
| 软件标识 | VRP / Comware Version | Software Release + Conplat Version |
| 序列号命令 | display esn / display device manuinfo | `show device manuinfo`（device_serial_number）+ version 内 Serial Number |
| CPU | display cpu-usage（5s 等） | `show cpu-usage`：`N% in last 30 seconds`（可多 Slot） |
| 内存 | display memory-usage / display memory | `show memory`：Total/Used/Available KB + `Usage : N%` |
| 接口概况 | display interface brief | **`show ip interface brief`**（Physical/Protocol；bond/vlan-if/tengige/gige） |
| 配置备份 | display current-configuration | **`show running-config`**（体积大，约 430KB） |
| 分页禁用 | screen-length 0 temporary / disable | **无等效命令**（`% Unknown command.`） |
| 分页符 | `---- More ----` | **`--More(CTRL+C break)--`**（含 NUL；翻页后偶发需再发空格） |
| 提示符 | `<hostname>` | 同左（`<JYFWZX-9F-Access-ADX3000-1-M>`） |
| 解析模块 | huawei_basic / h3c_basic | `parsers/dptech_basic.py` |

兼容性结论：公共采集编排、落盘、CLI 退出码与 ssh_key 机制 **保持不变**；厂商差异通过 **basic 命令表 + 解析插件** 扩展。SSH 侧仅做最小兼容（DPtech More 正则、More 后静默 nudge、unknown command 识别、channel send 写满）。

### Huawei 交换机 vs 防火墙（dev-07 / USG9560 最小验证）

| 项 | Huawei 交换机（dev-02 / dev-08） | Huawei 防火墙（dev-07 / USG9560） |
| --- | --- | --- |
| 管理 IP | 172.16.102.8 / .245 | 172.16.255.30（LT 站点） |
| 设备类型 | switch | firewall |
| 密钥 | ecdsa 或 rsa（按设备） | `~/.ssh/nmclaw_ecdsa` |
| 软件标识 | Versatile **Routing** Platform；VRP Version 5.170 (S12xxx/S57xx V200R…) | Versatile **Security** Platform；VRP Version 5.160 (USG9560 V500R001C60SPC500) |
| 型号行 | `… Routing Switch uptime is …` | `Secospace USG9560 uptime is …` |
| 序列号 | `ESN of chassis/slot …` | `ESN of master:` / `ESN of slave:`（主备 SRU） |
| CPU | `CPU Usage : N%`（同类） | 同类 + 长 TaskName 明细表 |
| 内存 | `Memory Using Percentage Is: N%` | **相同命令与格式**（System Total / Used / Percentage） |
| 接口 brief | GE/XGE/Eth-Trunk/Vlanif 等 | 同命令；含 Aux / Virtual-if / 40GE；成员口名可带 `(10G)` 速率后缀 |
| 配置体积（本次） | 约 17–30KB | 约 98KB |
| basic 命令 | 6 条 display … | **相同 6 条，全部 required 成功** |
| 解析模块 | `parsers/huawei_basic.py` | 同左（产品 SoftWare 优先，避免板卡 RELEASE 行覆盖） |
| SSH 分页 / 算法 | More + screen-length 0 temporary；legacy KEX 视设备 | 同左，无额外兼容补丁 |

兼容性结论：**同厂商防火墙可直接复用 Huawei basic 命令表与解析插件**；差异主要在 version 文案（Security Platform / Secospace）、ESN master/slave 表述与接口类型集合。公共框架与 ssh_key 规则不变；未按设备 id/IP 写死逻辑。

### H3C 交换机 vs 防火墙（dev-09 / SecPath M9006 最小验证）

| 项 | H3C 交换机（dev-01 S10506 / dev-14 S5120） | H3C 防火墙（dev-09 / SecPath M9006） |
| --- | --- | --- |
| 管理 IP | 172.16.102.254 / .249 | 172.16.255.26 |
| 设备类型 | switch | firewall |
| 密钥 | `~/.ssh/nmclaw_rsa` | 同左 |
| 软件标识 | Comware Version 7.1.070, **Release** 7557P01 / CMW5 5.20 Release 2202P06 | Comware Version 7.1.064, **Feature** 9171P1351 |
| 型号行 | `H3C S10506 uptime is …` / `H3C S5120…` | `H3C SecPath M9006 uptime is …` |
| 板卡形态 | LPU/MPU 或单框接入 | **MPU(M)/MPU(S)** 主备 + 业务槽（FW 等） |
| 序列号 | `display device manuinfo`：Chassis + Slot | 同命令；Chassis `NS-SecPath M9006` + 多 Slot 板卡 SN |
| CPU | 多/单 Slot：`N% in last 5 seconds` | 同格式；多 Slot 多 CPU（含 `Slot N CPU M CPU usage`） |
| 内存 | CMW7 `Mem:` + FreeRatio；CMW5 单框 bytes | **同 CMW7 Mem 表**；槽位更多（含 Slot N CPU M 内存域） |
| 接口 brief 命令 | CMW7：`display interface brief`；CMW5：`display brief interface` | **CMW7 语法成功**；CMW5 语法 Unrecognized（optional 已覆盖） |
| 接口类型 | GE/XGE/Vlan/RAGG/BAGG/MGE 等 | 同类 + **RAGG 子接口**（如 RAGG4.10）、REG0、Loop；以 route mode 表为主 |
| 接口规模（本次） | ~30–92 | **total 120**（up 69 / down 42 / admin_down 5 / other 4） |
| 配置体积（本次） | 约 6–41KB | **约 250KB**（安全策略等配置更长；basic 仅备份 running-config，不解析策略/会话） |
| basic 命令 | H3C 七条（含双 brief） | **相同命令表，全部 required 成功** |
| 解析模块 | `parsers/h3c_basic.py` | 同左（**无改动**） |
| SSH 分页 / 算法 | NUL 剥离 + screen-length disable + More | 同左，无额外兼容补丁 |

兼容性结论：**同厂商 H3C 防火墙可直接复用交换机 basic 命令表与解析插件**；差异主要在 version 的 Feature 文案、SecPath 型号/主备 MPU、接口规模与配置体积。公共框架与 ssh_key 规则不变；未按设备 id/IP 写死逻辑；未将安全策略/会话表纳入 basic。

### Huawei 交换机 / 防火墙 vs WLC（dev-16 / AC6005 最小验证）

| 项 | Huawei 交换机 / 防火墙 | Huawei WLC（dev-16 / AC6005-8-PWR） |
| --- | --- | --- |
| 管理 IP | 见上 | 172.16.106.125 |
| 设备类型 | switch / firewall | wlc |
| 密钥 | ecdsa 或 rsa（按设备） | `~/.ssh/nmclaw_rsa` |
| 软件标识 | Versatile **Routing** / **Security** Platform；S12xxx / S57xx / USG9560 VRP 5.16x–5.170 | Versatile Routing Platform；VRP Version 5.170（**AC6005 V200R008C10SPC300**） |
| 型号行 | `… Routing Switch uptime` / `Secospace USG9560 uptime` | `Huawei AC6005-8-PWR **Router** uptime` |
| SSH 软件标识 | 现代 VRP SSH（signed-only 公钥即可） | **`SSH-2.0-HUAWEI-1.5`**；需 RFC 4252 两步公钥（探测 PK_OK 后再签名） |
| KEX / 密码 / MAC | 视设备 | 仅 `diffie-hellman-group14-sha1`；`aes128/256-ctr`；`hmac-sha2-256` |
| 序列号 | `ESN of chassis/slot` 或 `ESN of master/slave` | **`ESN of device:`** 单条 |
| CPU | `CPU Usage : N%`（同类） | 同类；统计周期 **30s**；`CPU Usage: 2.7%` |
| 内存 | `Memory Using Percentage Is: N%` | **相同命令与格式**（System Total / Used / Percentage；单位 kbytes） |
| 接口 brief | GE/XGE/Eth-Trunk/Vlanif 等，规模大 | 同命令；**全称 GigabitEthernet0/0/1–8** + NULL0 + Vlanif；本次 total **12**（up 3 / down 9） |
| 配置体积（本次） | 约 17–98KB | 约 **14KB** |
| basic 命令 | 6 条 display … | **相同 6 条，全部 required 成功** |
| 解析模块 | `parsers/huawei_basic.py` | 同左 |
| 分页禁用 | `screen-length 0 temporary` | 同命令有效 |

兼容性结论：**同厂商 WLC 可直接复用 Huawei basic 命令表与解析插件**；差异主要在旧 SSH 栈（HUAWEI-1.5 需两步公钥）、version 文案（AC6005 Router / V200R008）、ESN `of device` 表述与接口规模。公共框架与 ssh_key 规则不变；未按设备 id/IP 写死；未将 AP 列表、射频明细纳入 basic。

### DPtech 负载均衡 vs 交换机（dev-03 / ADX3000 vs dev-05 / LSW6600）

| 项 | DPtech 负载均衡（dev-03 / ADX3000-TS-XI） | DPtech 交换机（dev-05 / LSW6600-24XGS2CQ） |
| --- | --- | --- |
| 管理 IP | 172.16.102.1 | 172.16.102.3 |
| 设备类型 | loadbalancer | switch |
| 密钥 | `~/.ssh/nmclaw_rsa` | 同左 |
| 软件标识 | Software Release **B311CM006D010P25PATCH34**；Conplat **V100R007B00D010P25PATCH34** | Software Release **S511C013D062**；Conplat **V100R006B01D062** |
| 型号行 | `ADX3000-TS-XI Uptime is …` | `LSW6600-24XGS2CQ Uptime is …` |
| 形态 | 单机（SLOT 0/1 板卡） | **VSM 堆叠双框**（`[CHASSIS 0/1 SLOT 0]`） |
| 序列号 | version `Serial Number` + manuinfo 单段 | 同命令；manuinfo **两段 chassis_id**（两框各一 SN） |
| CPU | `N% in last 30 seconds` | **`The CPU usage is N(%).`**（无 30s 行） |
| 内存 | `Total Memory` / `Usage : N%`（约 32GB） | **相同格式**（约 2GB；本次 Usage 27%） |
| 接口概况 | `show ip interface brief`：bond / vlan-if / tengige / gige / meth（本次 37） | 同命令仅 **L3**（vlan-if / meth，本次 2）；物理口用可选 **`show interface status`**（tengige / hundredgige / bond，本次 **54**：up 24 / down 30） |
| 接口命名 | `tengige0_2`、`gige0_12` | 堆叠：`tengige{框}_0_{口}`、`hundredgige{框}_0_{口}` |
| 配置体积（本次） | 约 430KB | 约 **10KB** |
| basic 命令 | 6 条 show … | **相同 6 条 required 全部成功** + 交换机可选 `show interface status` |
| 解析模块 | `parsers/dptech_basic.py` | 同左（CPU 文案 + status 表） |
| SSH 分页 / 算法 | `--More(CTRL+C break)--`；无 screen-length | 同左；无额外兼容补丁 |
| 资料 | ADX3000 运维手册 v5.0（C012） | **不适配**；已存官网 LSW6600 彩页（含 24XGS2CQ） |

兼容性结论：**同厂商交换机可复用 DPtech `show` 命令表与解析插件**；差异主要在 ConPlat 版本前缀（S511 vs B311）、CPU 单行文案、VSM 双框 SN、以及 L2 口不出现在 `show ip interface brief`。公共框架与 ssh_key 规则不变；按 vendor + device_type 增加可选 status 命令；未按设备 id/IP 写死；未将 VSM 明细 / VLAN / ACL 纳入 basic。
