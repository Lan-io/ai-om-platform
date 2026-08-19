# AI-OM-Platform 综合评估报告（P3T3 节点）

> **读者**：Grok Build（AI 开发代理）。本报告按"先结论、后证据"组织，所有问题均带 `文件:行号` 定位，可直接作为整改任务输入。
> **审计方式**：全库只读审计（除本报告外未改动任何项目文件），由 3 个独立审计通道交叉验证；测试套件实跑 `115 tests OK`；计划任务与当日产物做了运行态核查。
> **审计日期**：2026-08-19　**项目节点**：阶段 3，P3T3 刚完成（无人值守调度闭环：02:30 basic → 03:30 standard → 04:00 report）。

---

## 0. TL;DR — 结论与行动总表

**总体评价**：项目工程质量高于同类一次性脚本项目——文档纪律（conventions/profiles 单一事实源）、真源文件约定、测试覆盖（115 个用例全绿）、调度闭环均已建立。核心风险集中在三类：**① SSH 会话层 1 个 P0 数据损坏 bug；② 日报对 H3C/DPtech 的 3 个 P1 漏报（会让网络"看起来比实际健康"）；③ 安全基线缺口（无主机密钥校验 + 全局算法降级）**。交付封装是下一阶段的主要工程缺口。

### 0.1 必须立即处理（P0 / 高优先 P1）

| # | 级别 | 问题 | 位置 | 影响 |
| --- | ------ | ------ | ------ | ------ |
| A1 | **P0** | UTF-8 多字节字符跨 TCP 块边界被 `errors="replace"` 永久损坏 | `src/aion/ssh/client.py:452,526` | 含中文的设备输出（横幅/description）落盘的 raw 与 **配置备份 .cfg 出现不可逆乱码**，备份不再是忠实副本 |
| A2 | P1 | H3C/DPtech 日志中"非计划端口 Down"永不产生风险 | `src/aion/analysis/alarm_text.py:182-208,44-47` | reporting.md 的 P2 规则对 2/3 厂商静默失效，健康分偏高 |
| A3 | P1 | DPtech 温度异常判定是死规则（`abnormal` 恒 0，且被测试断言固化） | `src/aion/parsers/dptech_standard.py:318-347`；`tests/test_dptech_standard.py:160,238` | DPtech 设备过热在日报中完全不可见 |
| A4 | P1 | 认证失败/密钥缺失也盲目重试 3 次，可能触发设备端账号锁定 | `src/aion/ssh/client.py:229-241` | 只读账号 `nmclaw` 被 AAA 锁定 → 全量采集失败 |
| A5 | P1 | 无 SSH 主机密钥校验，`AutoAddPolicy` 是死代码造成"已校验"假象 | `src/aion/ssh/client.py:342-345` | 管理网内可透明 MITM，配置全文可被窃取 |
| A6 | P1 | SHA-1 legacy 算法被**前置为全局首选**，现代设备被协商降级 | `src/aion/ssh/client.py:58-89,274-289` | S12700E/USG9560 等本可用 curve25519/sha2 的连接被降级 |
| A7 | P1 | 同 kind 混合级别告警合并时按首条定级扣分，可能低估严重度 | `src/aion/analysis/risk_engine.py:129-151` | INFO 在前 ERROR 在后时整组只记 P3−1 |

### 0.2 专项结论

- **P3T3 注册问题**：当前三个计划任务**运行态全部健康**（2026-08-19 实跑：basic 22/22、standard 22/22、report exit 0）。问题本质是注册脚本中 `$env:USERDOMAIN\$env:USERNAME` 在本机（WORKGROUP 环境，计算机名 GOD-WORK，本地账户 11295）触发"账户名与安全 ID 间无映射"错误；现场已用裸用户名 `11295` 绕过，但**三份 ops 文档里的注册命令仍是会失败的写法**，复现/迁移时必然再踩。根治方案见 §4。
- **阶段 3 未完成项**：阶段名为"报告与**登记**自动化"，但 `registration.xlsx` 在 conventions.md 中标注"未实现"——登记自动化这一半尚未开始，见 §4.4。
- **跨机迁移**：Python 源码零硬编码盘符、全 pathlib/UTF-8，基础很好；阻碍 100% 集中在**调度 + 密钥分发 + 环境 bootstrap** 三件套，均为可枚举的工程任务，方案与给 Grok Build 的提示词见 §6。

---

## 1. 项目现状快照（运行态核查证据）

| 核查项 | 结果（2026-08-19 实测） |
| --- | --- |
| `AI-OM-basic-daily`（02:30） | 已启用，上次运行 2026-08-19 02:30:01，结果 0；`summary_basic.json`：eligible/attempted/succeeded=22，failed=0 |
| `AI-OM-standard-daily`（03:30） | 已启用，上次运行 03:30:01，结果 0；`summary_standard.json`：22/22/22，failed=0，success=true |
| `AI-OM-report-daily`（04:00） | 已启用，上次运行 04:00:01，结果 0；产出 `reports/2026-08-19/analysis.json` + `daily_inspection.html`，无调试 MD（`--no-markdown` 生效） |
| 三个任务运行主体 | 均为用户 `11295`，LogonType=Interactive（只使用交互方式） |
| 测试套件 | 115 tests，全部通过（需用仓库 `.venv` 运行） |
| git | 工作区干净，已推 origin（GitHub）；运行时数据 gitignore 规范 |

---

## 2. 代码审计发现（详表）

### 2.1 采集 / SSH 会话层（`src/aion/ssh/client.py`、`collect.py` 等）

#### P0

##### A1. UTF-8 跨块解码截断 — 配置备份数据损坏

- 位置：`client.py:452`（`_drain_channel`）、`client.py:526`（`_read_until_prompt`）
- 机理：`chunk.decode("utf-8", errors="replace")` 对每个 recv 块独立解码；中文 3 字节字符被切到两个 TCP 块时两侧各自替换为 U+FFFD。`display current-configuration` 输出越大命中概率越高。
- 修复：改用 `codecs.getincrementaldecoder("utf-8")(errors="replace")`，在会话生命周期内跨 chunk 保持解码状态（或 bytes 层拼接完整后统一解码）。
- 验证：构造 fixture（中文字符被强制切分的字节流）加回归测试。

#### P1（采集 / SSH 会话层）

##### A4. 认证失败/密钥缺失也重试 — 账号锁定风险

- 位置：`client.py:229-241`（`except Exception` 一律重试 `max_retries` 次）
- 修复：`paramiko.AuthenticationException` 与 `_load_pkey` 抛出的 `SSHError`（密钥文件不存在）属于"重试无意义"类，直接 `raise`；仅对网络层错误（`socket.error`、`EOFError`、banner 超时）重试。

##### B8. 清单 JSON 语法错误退出码为 1，违反 conventions 约定的 2

- 位置：`inventory.py:17-18`（`json.JSONDecodeError` 未包装）、`cli.py:261-263`（兜底 `except Exception` → 1）
- 同类缺口：`--config` 指定但不存在的配置文件被静默忽略（`cli.py:235-239`，应为退出码 2 + 报错）；settings.yaml 类型错误（`collect.py:405-414`）落 1 应为 2；`int(ssh_port)` 转换失败同。
- 修复：`load_inventory` 捕获 `JSONDecodeError` → `InventoryError`；新增 `ConfigError`；cli 统一映射配置/清单类错误 → 2。同时校验清单每行为 dict、id 唯一、id 匹配 `^[A-Za-z0-9_-]+$`（防 `../` 路径逃逸，纵深防御）。

##### B9. 单设备采集中途非 SSHError（磁盘满/杀软占用）时不写 meta

- 位置：`collect.py:417-434,581-601`（except 分支只认 `SSHError`）
- 影响：已采的 partial raw 成为无 meta 孤儿数据，下游无法获知"采到哪一步死的"。
- 修复：`_run_one_command` 捕获 `Exception` 归入 `CommandResult`；或外层补 `except Exception` 走 `_build_meta(success=False)`。

**B10. CLI 拒绝识别漏网：`% Invalid input` 类报错被当成功输出**

- 位置：`collect.py:676-680`（`_CLI_REJECTED_RE` 缺 `invalid input|invalid command`；`client.py:363-376` 分页禁用 token 反而含 `"invalid"`，两处口径漂移）
- 修复：补全正则；reject token 抽成共享常量。

#### P2（解析 / 分析 / 日报链路择要）

| 问题 | 位置 | 建议 |
| --- | --- | --- |
| `_read_until_prompt` 每次循环对全量缓冲做正则，大配置 O(n²) | `client.py:483,490,508` | 仅扫描尾部 512 字节窗口 |
| 命令超时是墙钟总时长而非空闲超时，慢设备大配置边收边超时 | `client.py:466-479` | 收数据刷新 deadline（idle timeout） |
| `_drain_channel` 注释称 clear 实际把残留拼进下条命令输出头部 | `client.py:408,468-469` | 真丢弃或改注释并在清洗层剥离 |
| `_clean_output` 回显剥离 `cmd in first` 过宽，首行含命令子串被误删；>200 列折行时回显残留 | `client.py:569-573` | 改 `first == cmd or first.endswith(cmd)`；处理折行 |
| `_MORE_RE.sub` 全文替换，正文含 `--More--` 形态文本会被删 | `client.py:490,560` | 仅在缓冲尾部命中时按 More 处理 |
| `channel.settimeout(1.0)` 使 `_send_bytes` 的 10s 兜底永不生效 | `client.py:337,416-437` | send 捕获 `socket.timeout` 按 deadline 重试 |
| `paramiko.Transport(sock)` 抛异常时 TCP socket 泄漏 | `client.py:277-295` | 纳入 try，异常时 `sock.close()` |
| `look_for_keys`/`allow_agent` 死参数；不支持加密私钥 | `client.py:196-197,253-270` | 删除或实现；文档说明或支持 passphrase 环境变量 |
| 解析输入"写盘后读盘"绕路（注释称 keep in memory） | `collect.py:429-433,597-600` | `CommandResult` 加 `output` 字段直传 |
| 批量模式每台设备重复 load 整个 inventory（N+1 次 IO + TOCTOU） | `collect.py:221,372,539`；`inventory.py:26` | `collect_one` 接受已解析 device dict |
| inventory 要求 `ssh_port` 必填，采集代码却又 `or 22` 兜底，语义矛盾 | `inventory.py:32` vs `collect.py:398,562` | 二选一统一 |
| 落盘非原子写，进程被杀留下半个 JSON 会使日报解析失败 | `storage.py:15-26` | 写 `*.tmp` 后 `os.replace` |
| meta 落盘私钥绝对路径（轻度信息泄露） | `collect.py:782` | 只记文件名 |
| banner 排水用满 `command_timeout=60s` 且被重试放大 | `client.py:352` | 独立短超时（如 15s） |
| `collect_basic.py` 的 `--profile` 探测不认 `--profile=xxx` 形式 | `scripts/collect_basic.py:27` | `a.startswith("--profile=")` |
| banner/日志中 `requirements.txt` 注释写"Paramiko 5.0 removed SHA-1 KEX"，实际移除发生在 4.0 | `requirements.txt:1` | 修正注释避免误导升级判断 |

### 2.2 解析 / 分析 / 日报链路

#### P1（解析 / 分析 / 日报链路）

##### A2. H3C/DPtech 端口 Down 日志永不产生风险（漏报）

- 位置：`alarm_text.py:182-208`（`classify_kind` 只认 Huawei 三种措辞）、`alarm_text.py:44-47`（`_IF_LOG` 只匹配 Huawei 句式）、`risk_engine.py:116-120`（`kind=="other"` 的日志行被丢弃）
- 实证：H3C 原文 `Ten-GigabitEthernet1/0/24 link status is DOWN.` → `kind='other'` → 丢弃。现有 port-down 测试全部用 Huawei 措辞，所以漏报能存活。
- 修复：`classify_kind` 增加 `link status is down`/`phy_updown` 等措辞；`_IF_LOG` 增加 H3C `(\S+) link status is (DOWN|UP)` 与 DPtech 管道表格式的实体提取；为两厂商各加 fixture 级回归测试。
- **联动**：修复后必须同步修 B5（下表），否则 H3C 手工关口会被误报。

##### A3. DPtech 温度死规则

- 位置：`dptech_standard.py:318-347`（`status="Normal"`、`abnormal: 0` 硬编码）；`tests/test_dptech_standard.py:160,238` 断言 `abnormal==0` 把缺陷固化
- 修复：引入可配置阈值（如 `current_c >= 70` 记 abnormal）或输出 `thresholds_available: false` 并在日报显式降级说明；同步改测试。

##### A7. 混合级别告警组按首条定级

- 位置：`risk_engine.py:129-151`（`head = items[0]`，severity/deduction 全取首条）
- 修复：组内按 `_LEVEL_SCORE` 取最重一条作为 head。

#### P2（择要）

| 问题 | 位置 | 建议 |
| --- | --- | --- |
| `normalize_ifname` 不去连字符，`Ten-GigabitEthernet` 归一失败 → shutdown 匹配/合并失效 | `alarm_text.py:211-221` | 归一前 `text.replace("-","")` |
| 计划内 shutdown 识别不含 H3C `Administratively DOWN`（B5） | `alarm_text.py:48-51` | `_SHUTDOWN` 增 `administratively\s+down`；与 A2 同批修 |
| H3C 时区只认 `add`，`minus` 时区静默按 +8；多处默认时区硬编码 +8 | `h3c_standard.py:43-46,349,467`；`huawei_standard.py:505-519` 默认 UTC 与其余厂商不一致 | 正则改 `(add\|minus)` 并按符号取负；三厂商缺省时区统一 |
| 日志时间戳全部解析失败时静默清零，与"无日志"不可区分，无任何提示 | `huawei_standard.py:357-364`；`h3c_standard.py:272-279`；`dptech_standard.py:364-371` | 输出 `parse_warning` 并在日报透传为 P3 提示 |
| `recent_log_count` 命名误导（实为日志总行数，非近 24h） | 三个 standard parser 各一处 | 改名或加注释 |
| Huawei 温度 `upper_c` 取位假设整行 6 个数字，板卡名含数字会错位 | `huawei_standard.py:310-317` | 按列名/位置锚定 |
| 死代码：`_SCORE_WEIGHT` 不可达分支、`huawei_basic.py:266-270` 接口错误统计恒 None、`h3c_standard.py:251-279` 第一段循环结果未使用 | 见左 | 清理 |
| JSON 损坏静默降级为零数据（设备"看起来正常"） | `load_day.py:82-89` | `analysis.json` 增加 `parse_warnings` 列表 |
| `bar_svg` 的 label 直接拼进 SVG 文本（复用渲染被篡改的 analysis.json 时可注入） | `renderer.py:183` | `xml.sax.saxutils.escape`；`render_html` 入参浅拷贝（:208-209 会改调用方 dict） |
| 规则口径偏差：`ospf_if_change` 记 P2−3 但 reporting.md 无此项；`power_fault`/`chassis_fail` 不看级别一律 P1−8，md 限定 ERROR | `alarm_text.py:136`；`risk_engine.py` | 二选一对齐，并建立"规则表由代码生成/反向校验"机制 |

**已确认无问题**：健康分钳制（0–100）正确；扣分常量与 reporting.md 逐条吻合；Jinja2 主链路 autoescape 到位，当前无 XSS；模板/降级路径完整。

### 2.3 安全基线

**A5. 无主机密钥校验（P1）**：自研 transport 认证路径绕过了 `SSHClient.connect()` 的 policy 流程，`AutoAddPolicy`（`client.py:342-345`）永不执行。修复：加载 `~/.ssh/known_hosts` + `RejectPolicy`；新设备首次接入走带外确认写入。

**A6. 全局算法降级（P1）**：`_ensure_legacy_ssh_preferences` 把 SHA-1 KEX 前置到 `_preferred_kex` 队首并禁用 rsa-sha2（`client.py:58-89`），且修改 paramiko **类级**全局状态，进程内对所有连接生效。修复：默认现代算法，协商失败时**按连接**回退 legacy（`disabled_algorithms`，不动类属性）；或 inventory 增加 `legacy_ssh: true` 按设备开启。

**其余**：命令注入面低（命令全部来自静态 profile 表）；私钥仅按文件名从 `~/.ssh` 加载，无硬编码，符合 conventions。

### 2.4 测试缺口（115 全绿但以下路径零覆盖）

1. 温度风险全链路（`abnormal>0` → P2−5）无测试；DPtech 反而把 `abnormal==0` 断言死（A3）。
2. H3C/DPtech 日志 port-down 路径无测试（A2 存活原因）。
3. 混合级别同 kind 组合并（A7）无测试；健康分扣到 <0 应得 0 的钳制边界无测试。
4. 0 字节 `.cfg` 不算已备份（`load_day.py:208` 的 `st_size>0`）无测试——md 明确要求。
5. 非核心采集失败 → P1、mem≥90 → P2、CPU 恰 80 边界无测试。
6. `alarm_text.py` 无直接单元测试（全部经日报端到端间接覆盖）；XSS 转义无测试。
7. 24h 过滤跨年/跨月无回归保障。

---

## 3. 架构评估与改进建议

整体分层（ssh / profiles / parsers / analysis / report）清晰，约束执行到位。以下按整改收益排序：

| # | 架构问题 | 证据 | 建议 | 收益 |
| --- | --- | --- | --- | --- |
| R1 | 厂商分发是硬编码 if/elif 链，**新增厂商要改 5+ 处** | `collect.py:13-18,463-468,629-634,130-144`；`profiles/basic.py:127-140`；`profiles/standard.py:170-187` | 定义 `VendorPlugin` 协议（`supports()/commands()/parse()`），profiles/parsers 用注册表收集，collect 只面向注册表编程 | 新增厂商 = 新增 1 文件 + 1 行注册；消除"支持判定"两处重复维护 |
| R2 | `collect_basic` 与 `collect_standard` 约 90% 重复 | `collect.py:354-516` vs `519-665` | 合并为 `_collect_profile(device, profile_desc)`，差异由 profile 描述对象注入 | §2 中 B9/解析绕路/重复读 inventory 等修复不再要同步改两处 |
| R3 | 三份 standard parser 同构复制且已分叉 | `_text`/`_MONTHS`/`_kv_line`/24h 过滤骨架各抄一遍；时区默认值、死循环、命名已分叉 | 抽 `parsers/_common.py`（时间戳解析、24h 过滤、alarm 组装） | 消除整类分叉 bug（时区、`recent_log_count` 等均源于此） |
| R4 | 风险规则全硬编码，reporting.md 与代码无单一出处 | 阈值 80/90、扣分、kind→级别映射、文案全在 `.py`；已出现口径偏差 | 规则外置 YAML（`config/risk_rules.yaml`），或由代码生成规则表反向校验 md | 规则调整不改代码；消灭 md/代码漂移 |
| R5 | parser 输出 schema 与 risk_engine 隐式耦合，无校验/版本号 | risk_engine 直读 `resources.system_cpu_usage_percent` 等键，改键名静默变 None → 漏报 | 定义 JSON Schema 或 TypedDict + 加载侧校验；schema 加 `version` 字段 | 解析层变更不再静默漏报 |
| R6 | `SSHClient` 深度依赖 paramiko 私有 API | `_TwoStepPublicKeyAuth` 用 `_get_key_type_and_bits` 等私有方法（`client.py:127-157`），靠钉版兜底 | 私有调用收敛到一层适配函数 + 冒烟测试（mock transport 或真机） | paramiko 3.x 小版本升级不再高危 |
| R7 | `alarm_text.py` 定位模糊：宣称 vendor-agnostic，实为 Huawei 中心化 | A2/B5 | 按厂商分策略，或显式声明"仅 Huawei 措辞完备" | 与 R3 合并实施 |
| R8 | `PROJECT_ROOT` 由 `__file__` 推导，打包/迁移后可能静默指错 | `config.py:11` | 支持环境变量 `AION_ROOT` 显式覆盖 | 为 §6 交付封装铺路 |

---

## 4. P3T3「注册问题」专项

### 4.1 根因

注册片段使用 `New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME"`（`docs/ops-windows-report-schedule.md:77`，basic/standard 两篇同写法）。本机为 WORKGROUP 环境（计算机名 `GOD-WORK`，本地账户 `11295`），`$env:USERDOMAIN` 解析结果与账户实际 SAM 名称不一致时，`Register-ScheduledTask` 报 **"账户名与安全标识间无任何映射"（0x80070534 / No mapping between account names and security IDs）**，注册失败。该故障已被记录在 `ops-windows-report-schedule.md:130` 排查表中，现场以裸用户名 `11295` 作为 UserId 完成注册（`schtasks /query /v` 证实三任务"作为用户运行：11295"）。

### 4.2 现状（已核实，无紧急故障）

三个任务均已注册成功并正常运行（§1 证据链完整）。**遗留的是文档与可复现性问题，不是运行故障**：

1. 三篇 ops 文档的注册命令仍是**会失败的写法**，重装机/迁移/重新注册时必然再踩；
2. 排查表写死"本机为 `11295`"，换机即失效；
3. 三个任务均为 **LogonType=Interactive**：采集账户注销/未登录时任务不运行（`StartWhenAvailable` 只能在登录后补跑）。当前靠"采集机保持登录"的人肉纪律维持，属于可用性隐患。

### 4.3 解决方案

**立即（文档修正，P2）**：

- 三篇 ops 文档注册片段的 UserId 改为回退链写法，并删除"本机为 11295"的硬编码：

```powershell
# 依次尝试：DOMAIN\user → 裸用户名 → whoami 输出
$candidates = @("$env:USERDOMAIN\$env:USERNAME", $env:USERNAME, (whoami))
$principal = $null
foreach ($u in $candidates) {
    try {
        $principal = New-ScheduledTaskPrincipal -UserId $u -LogonType Interactive -RunLevel Limited
        break
    } catch { continue }
}
```text

**根治（随交付封装实施，见 §6）**：编写 `scripts/install_schedules.ps1`，幂等创建/更新三个任务，路径用 `$PSScriptRoot` 推导、账户用上述回退链、注册后 `schtasks /query` 自检；替代"照文档手工粘贴"。

**中期（可用性，需用户决策）**：评估将 LogonType 改为 `S4U`（不需登录、不需存密码；注意 Interactive 与 S4U 互斥，需整体重建任务并重新验证 24h），或专用服务账户 + `Password` 方式。改前必须确认：SSH 私钥在 `~/.ssh` 的可读性不受登录方式影响（S4U 下用户 profile 已加载过即可读）。

### 4.4 顺带发现：阶段 3 的"登记自动化"未实现

阶段 3 全名是"报告与登记自动化"，`docs/conventions.md:38` 中 `registration.xlsx` 标注"未实现"。当前只有"报告"半环。建议立项 **P3T5：登记表自动化**——从 `data/YYYY-MM-DD/` + inventory 生成设备登记 xlsx（openpyxl，需新增依赖并评估与"禁 pandas"约定的兼容性；openpyxl 不在禁止清单内）。

---

## 5. 后续任务规划（建议顺序）

| 序 | 任务 | 内容 | 依赖/说明 |
| --- | --- | --- | --- |
| T1 | **P0/P1 修复专项**（建议立即） | A1 增量解码；A4 重试分类；A2+B5 H3C/DPtech 端口 Down（含 shutdown 识别联动）；A3 DPtech 温度；A7 组内取最重级别；B8 退出码语义 | 每项带 fixture 级回归测试；A2 与 B5 必须同批 |
| T2 | **P3T4 数据保留与清理** | `scripts/cleanup.ps1` + 第 4 个计划任务；建议 GFS：raw/data 30 天、backups 30 天 + 12 个月度快照、logs 90 天 | 磁盘压力低（实测 ~2.6MB/天），但目录项膨胀与备份合规需要策略；可与交付封装共用 install_schedules |
| T3 | **安全基线** | A5 known_hosts 校验；A6 按连接回退 legacy 算法 | 涉及 22 台设备连接行为变化，需全量 `--all` 冒烟 |
| T4 | **架构整改 R1–R3** | 厂商注册表、collect 合并、parser 公共层 | 建议在新增厂商/新 profile 之前做，之后每改一次都更贵 |
| T5 | **P3T5 登记自动化**（registration.xlsx） | 见 §4.4 | 补齐阶段 3 闭环 |
| T6 | **规则外置 R4 + schema 校验 R5** | risk_rules.yaml；parser 输出 schema version | 阶段 4 分析深化前完成 |
| T7 | 阶段 4 调度与工作流 → 阶段 5 拓扑/驾驶舱 | 按 PROJECT.md 既定路线 | 平台侧（Linux/麒麟）启动前，先完成 §6 交付封装 |
| T8 | （可选）阈值外置 / PDF 导出 | 原 Next #18 | 低优先 |

---

## 6. 专章：本机采集端的跨机迁移与交付封装

### 6.1 目标形态

```text

ai-om-collector-vX.Y.zip (或 git tag)
├── 源码（git 管理，已合格）
├── deploy/
│   ├── bootstrap.ps1        # 建 .venv + 装依赖 + Python 版本断言(>=3.10)
│   ├── install_schedules.ps1  # 幂等注册 3(+1 cleanup) 个任务，账户回退链，注册后自检
│   ├── uninstall_schedules.ps1
│   └── MIGRATION.md          # 迁移 checklist（含密钥部署步骤）
├── config/settings.example.yaml（已有）
├── docs/device-inventory.example.json（待从真实清单拆分）
└── 运行时数据（raw/data/backups/logs/reports）：不入包，可选 robocopy 迁移或放弃重来

```

### 6.2 阻碍项与解决方案（按严重度）

| 级别 | 阻碍项 | 证据 | 解决方案 |
| --- | --- | --- | --- |
| P0-1 | SSH 私钥是仓库外手工资产，强绑 `Path.home()/.ssh` 与运行账户 | `inventory.py:64`；`~/.ssh/nmclaw_rsa,nmclaw_ecdsa` | 支持 `AION_SSH_KEY_DIR` 环境变量或 `settings.yaml: ssh.key_dir` 覆盖；MIGRATION.md 写明：拷密钥 → 校验权限 → `collect.py --profile basic --device-id dev-01` 冒烟 |
| P0-2 | 无环境 bootstrap；`.venv` 被 gitignore，回落系统 python 即 ImportError | `run_*.ps1` 的 venv 探测；`scripts/collect.py:21-24` 的 `sys.path.insert` hack | `bootstrap.ps1`（venv + `pip install -r requirements.txt` + 版本断言）；中期 `pyproject.toml` + entry points 消除 sys.path hack，Windows/Linux 共用启动命令 |
| P0-3 | 任务计划是文档手工步骤，不在版本库；命令行硬编码 `D:\ai-om-platform`；账户写法在 WORKGROUP 机器会失败（§4） | 三篇 ops 文档 | `install_schedules.ps1`：路径 `$PSScriptRoot` 推导、账户回退链、注册后 `schtasks /query` 自检 |
| P1-1 | 真实设备清单（内网 IP/用户名/拓扑）已提交并推送 GitHub | `docs/device-inventory.json` 在 git 内，remote 为 github.com:azjxhp-sudo/ai-om-platform | ① 确认仓库为 private；② 拆分为 `device-inventory.example.json`（入库）+ 真实清单 gitignore（同 settings.yaml 模式）；③ 评估 git 历史清理 |
| P1-2 | Interactive 登录方式要求采集账户保持登录 | §4.2 | 评估 S4U/服务账户（见 §4.3） |
| P1-3 | 无数据保留/归档边界 | §5-T2 | cleanup 脚本 + GFS 策略 |
| P2-1 | 无 `.gitattributes`，本机 `core.autocrlf=true`，跨平台交付 eol 不确定 | git config | 添加 `.gitattributes`：`* text=auto`、`*.ps1 eol=crlf`、`*.sh eol=lf` |
| P2-2 | Python >=3.10 要求未显式声明 | 代码用 `X \| None` 语法；pyright 3.11 | bootstrap 断言 + 文档声明 |
| P2-3 | `docs/tasks/` 空目录未跟踪（无 .gitkeep）；`dashboard/`、`topology/` 仅占位 | 目录核查 | 补 .gitkeep 或在文档标注"未实现"，避免验收误解 |
| Linux 附加 | 调度层需平移为 systemd timer（麒麟推荐，可表达 StartWhenAvailable 语义）；venv 布局 `Scripts/` vs `bin/`；pyright `pythonPlatform: Windows` | run_*.ps1；`pyrightconfig.json:27` | 核心采集/解析/报告代码**零 Windows API、全 UTF-8/pathlib，可直接跨平台**；只需 `.sh` 包装 + timer 单元 + 解释器探测层 |

### 6.3 后续开发纪律（为交付封装服务）

1. 任何新代码**禁止**出现绝对盘符、机器名、账户名；路径一律 `PROJECT_ROOT` / `$PSScriptRoot` 推导。
2. 任何新外部依赖写入 `requirements.txt` 并带版本上下限。
3. 任何新调度/服务必须**同时交付** install/uninstall 脚本，禁止只写文档步骤。
4. 任何新的环境假设（端口、外部目录、账户权限）必须登记到 `deploy/MIGRATION.md` checklist。
5. 环境专属数据（清单、settings）与代码分离，只提交 example 文件。

### 6.4 给 Grok Build 的提示词（可直接粘贴）

```text
【长期约束：可交付性】本项目最终要将 Windows 采集端封装为可跨机迁移的交付包
（bootstrap + 调度安装脚本 + 迁移 checklist）。从下一个任务起，所有开发必须遵守：

1. 代码与脚本中禁止出现绝对盘符路径、机器名、账户名等环境硬编码；
   路径一律通过 PROJECT_ROOT（Python）/ $PSScriptRoot（PowerShell）推导；
   确需环境值时走 config/settings.yaml 或环境变量，并在 settings.example.yaml 登记。
2. 新增第三方依赖必须写入 requirements.txt 且带版本上下限，并在 CHANGELOG 说明引入理由。
3. 新增任何计划任务/服务/后台进程，必须同时交付幂等的 install/uninstall 脚本
   （参照 scripts/install_schedules.ps1 的模式），禁止只在文档里写手工步骤；
   注册计划任务时账户名使用回退链（DOMAIN\user → 裸用户名 → whoami），
   禁止写死具体用户名。
4. 任何新的环境假设（外部目录、账户权限、网络可达性、Python 版本特性）
   必须同步登记到 deploy/MIGRATION.md 的迁移 checklist。
5. 环境专属数据（真实设备清单、settings.yaml）只提交 example 版本入库；
   真实文件保持 gitignore。
6. 每个任务完成后自检：模拟"仓库被 git clone 到一台全新机器的任意路径"，
   回答"需要哪些手工步骤才能跑起来"，并把答案收敛进脚本或 checklist，
   目标是把该答案收敛到：bootstrap → 放密钥 → install_schedules → 改清单，四步以内。

【当前优先整改项】见 PROJECT_AUDIT_REPORT_P3T3.md §0.1 行动总表，
按 T1 → T2 → T3 顺序执行，每项带回归测试。
```

---

## 附录 A：审计方法与验证命令

- 代码审计：3 通道独立只读审计（采集链路 / 解析报告链路 / 可移植性），发现均有 `文件:行号` 与实证（含内联脚本验证）。
- 测试：`.venv` 下运行 `tests/`，115 tests OK。
- 运行态核查命令：
  - `schtasks /query /tn "AI-OM-*-daily" /v /fo list`
  - `data/2026-08-19/summary_{basic,standard}.json` 计数字段
  - `logs/report-daily-2026-08-19.log` 起止与 exit 码
- 数据规模实测（9 天）：raw 12MB / data 3.4MB / backups 7.3MB / logs 213KB，合计约 2.6MB/天。

## 附录 B：报告之外未改动任何项目文件

本报告为本次审计唯一新增文件；项目源码、配置、文档、运行时数据均未修改（只读审计）。
