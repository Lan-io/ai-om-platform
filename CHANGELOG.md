# Changelog

## Unreleased

### Added

- **DPtech 交换机最小验证（dev-05 / LSW6600-24XGS2CQ，2026-08-13）**
  - 复用现有 DPtech basic 命令表；交换机按 vendor + `device_type=switch` 增加可选 `show interface status`（L2/物理口）；未按 hostname/IP 写死
  - `parsers/dptech_basic.py`：兼容 `The CPU usage is N(%).`；接口择优 status 表，否则回退 `show ip interface brief`
  - 实机采集退出码 0；全部 required 成功；raw / data / backups 按 conventions 落盘（配置约 10KB）
  - 资料库：ADX 手册不适配；已保存官网 LSW6600 彩页与文档入口（`资料库/迪普LSW6600交换机/`）
  - 测试：`tests/test_dptech_basic_switch.py` + `tests/fixtures/dptech_{lsw6600,adx3000}/`（ADX 回归仍通过）
  - 差异记录见 PROGRESS.md（ConPlat S511 vs B311、CPU 文案、VSM 双框 SN、接口命令、配置体积）
- **Huawei WLC 最小验证（dev-16 / AC6005-8-PWR，2026-08-13）**
  - 复用现有 Huawei basic 命令表与 `parsers/huawei_basic.py`；WLC 与交换机/防火墙共用，无需按 hostname/IP 或 device_type 分叉
  - SSH：`HUAWEI-1.5` 使用 RFC 4252 两步公钥（探测 PK_OK 后再签名）；其它设备仍走 signed-only
  - 采集：短输出中的 Unrecognized/unknown command 视为命令失败，避免把报错写成 backups/
  - 实机采集退出码 0；raw / data / backups 按 conventions 落盘（配置约 14KB）
  - 回归：dev-10（Huawei 交换机）、dev-15（H3C 交换机）SSH + `display version` 仍成功
  - 测试：`tests/test_huawei_wlc.py` + `tests/fixtures/huawei_ac6005/`
  - 差异记录见 PROGRESS.md（HUAWEI-1.5 两步公钥、AC6005 Router 文案、ESN of device、接口规模等）
- **H3C 防火墙最小验证（dev-09 / SecPath M9006，2026-08-12）**
  - 复用现有 H3C basic 命令表与 `parsers/h3c_basic.py`；防火墙与交换机共用，无需 `device_type` 分叉或代码改动
  - 实机采集退出码 0；raw / data / backups 按 conventions 落盘（配置约 250KB）
  - 差异记录见 PROGRESS.md（Feature 版本文案、MPU 主备、接口规模、配置体积等）
- **全量补全 inventory `ssh_key`（2026-08-12）**
  - 15 台未填设备按本机 `~/.ssh/config` IdentityFile 补全为 `nmclaw_rsa`：dev-05/06/09/10/11/12/13/15/16/17/18/19/20/21/22
  - 既有密钥保持不变（dev-02/07=`nmclaw_ecdsa`；dev-01/03/04/08/14=`nmclaw_rsa`）
  - 全部 22 台 enabled 设备均有非空 `ssh_key`（文件名 only）
  - 冒烟：dev-10（Huawei 交换机）、dev-15（H3C 交换机）、dev-04（DPtech LB）采集退出码 0
- **Huawei 防火墙最小验证（dev-07 / USG9560，2026-08-12）**
  - inventory：`dev-07` 补全 `ssh_key=nmclaw_ecdsa`
  - 复用现有 Huawei basic 六命令；防火墙与交换机共用命令表（`get_basic_commands` 支持可选 `device_type`，当前无分叉）
  - `parsers/huawei_basic.py`：产品级 SoftWare 优先（跳过 USG 板卡 RELEASE 行）；接口名前缀兼容 Aux / Virtual-if 等
  - 实机两次采集退出码 0；raw / data / backups 按 conventions 落盘
  - 回归测试：`tests/test_huawei_basic_firewall.py` + `tests/fixtures/huawei_{usg9560,s12700e,s5720}/`
- 项目初始化
- 多厂商可扩展架构（Huawei / H3C / DPtech）
- 本机采集 + 平台展示分离架构
- 设备清单（22 台）
- 核心文档（AGENTS.md、PROJECT.md、PROGRESS.md、conventions.md）
- 基础巡检内容（basic profile）定义
- 开发顺序约定：单设备公共框架优先
- **阶段 1 采集框架（dev-02 验证）**
  - `src/aion/`：inventory、paths、storage、SSH 客户端、basic profile、Huawei 轻量解析、采集编排
  - `scripts/collect_basic.py`：单设备 CLI（退出码 0 成功 / 1 采集失败 / 2 参数或清单错误）
  - `config/settings.example.yaml`：SSH 超时、重试、私钥路径配置示例
  - `requirements.txt`（paramiko、PyYAML）
  - `.gitignore`：忽略 raw/data/logs/temp/backups 运行时数据与本地 settings
  - Huawei basic 命令：display version / esn / cpu-usage / memory-usage / interface brief / current-configuration
  - 华为分页符 `---- More ----` 自动处理；会话级 `screen-length 0 temporary`（失败则回退分页处理）
- **同厂商第二台通用性验证（dev-08 / S5720）**
  - 现有 CLI 与 basic profile 无需改命令表即可采集成功
  - 差异记录见 PROGRESS.md（密钥、KEX、ESN 输出、配置规模等）
- **H3C 单设备最小验证（dev-01 / S10506，2026-08-12）**
  - `profiles/basic.py`：H3C basic 命令表（version / device manuinfo / cpu-usage / memory / interface brief / current-configuration）
  - `parsers/h3c_basic.py`：identity / resources / interfaces 轻量解析
  - `collect.py`：按 vendor 分发 H3C 解析
  - 实机采集成功：raw + data + backups 落盘；退出码 0
- **H3C 同厂商第二台通用性验证（dev-14 / S5120-28C-EI，Comware 5.20，2026-08-12）**
  - 现有 CLI 采集 basic profile 成功（退出码 0）；raw / data / backups 落盘
  - 差异记录见 PROGRESS.md（CMW5 vs CMW7 命令/输出）
- **DPtech 单设备最小验证（dev-03 / ADX3000-TS-XI 负载均衡，2026-08-12）**
  - `profiles/basic.py`：DPtech basic 命令表（show version / device manuinfo / cpu-usage / memory / ip interface brief / running-config）
  - `parsers/dptech_basic.py`：identity / resources / interfaces 轻量解析
  - `collect.py`：按 vendor 分发 DPtech 解析
  - inventory：dev-03、dev-04 补全 `ssh_key=nmclaw_rsa`
  - 实机采集成功：raw + data + backups 落盘；退出码 0

### Changed

- 文档硬规则：访问 paramiko 等第三方内部属性/方法时必须 `cast(Any, ...)` 或 `# type: ignore[attr-defined]`，禁止留下 Pylance `reportAttributeAccessIssue`；见 `AGENTS.md`、`docs/conventions.md`、`PROJECT.md`
- SSH 兼容：`allow_legacy_algorithms` 在 Paramiko 3.x 下补全 legacy KEX 偏好，并禁用 `rsa-sha2-*` 公钥签名以适配仅支持 `ssh-rsa` 的旧设备
- 依赖：`paramiko` 固定为 `>=3.5,<4`（Paramiko 5 移除了 SHA-1 KEX，无法连接 S5720 等设备）
- SSH 发送改为显式 bytes；legacy 偏好通过 `cast(Any, Transport)` 赋值，降低 Pylance 噪音
- 文档：修正 `conventions.md` 错误闭合代码围栏；收敛「生成器/pyright 门禁」为建议项而非强制
- 编辑器：新增 `.vscode/settings.json`、`pyrightconfig.json`，指向本机 Python 3.11 并关闭 `reportMissingModuleSource` 噪音
- SSH 客户端最小兼容 H3C：接收路径剥离 NUL（登录横幅含 `\x00` 会导致提示符匹配失败）；会话级分页禁用顺序尝试 `screen-length 0 temporary` 与 `screen-length disable`
- H3C profile：同时采集 `display interface brief`（CMW7）与 `display brief interface`（CMW5），二者 optional；解析择优有效接口表
- H3C 解析：兼容 CMW5 单框内存（`System Total Memory(bytes)` / `Used Rate`）、`Slot N CPU usage` 详情、CMW5 route/bridge brief 与 `ADM DOWN`
- **设备级 SSH 密钥映射**：私钥改为 inventory 字段 `ssh_key`（文件名）→ `~/.ssh/<ssh_key>`；弃用全局 `private_key_path` / `AION_SSH_KEY` / 多密钥回退；已验证设备 dev-02/08/01/14/03 已补全；缺字段 CLI 退出码 2
- SSH 客户端最小兼容 DPtech：分页符 `--More(CTRL+C break)--`；More 后静默补空格防翻页卡住；分页禁用失败识别 `unknown command`；channel send 保证写满
