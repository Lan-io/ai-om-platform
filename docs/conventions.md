# Conventions — AI-OM-Platform

## 命名

- id：稳定内部标识（dev-xx 或 kebab-case），尽量不改
- hostname：与设备真实主机名一致
- vendor：Huawei / H3C / DPtech（大小写固定）
- device_type：全小写 → switch / firewall / loadbalancer / wlc
- role：全小写 → core / aggregation / border / access
- site：JYFWZX / LT
- tags：小写英文数组
- ssh_key：SSH 私钥**文件名**（非路径），如 `nmclaw_rsa`、`nmclaw_ecdsa`；文件位于 `~/.ssh/`；**新增设备必填**

## 目录结构（强制）

采用「日期优先 + 设备 id」：

```text
raw/
  YYYY-MM-DD/
    <device-id>/
      <command>.txt
data/
  YYYY-MM-DD/
    <device-id>/
      <item>.json
      meta_basic.json       # basic 真源
      meta_standard.json    # standard 真源
      meta.json             # 仅本次采集（兼容，会被后一次覆盖）
    summary_basic.json      # 当天 basic --all 真源
    summary_standard.json   # 当天 standard --all 真源
    summary.json            # 仅本次 batch（兼容）
  cockpit.sqlite            # 驾驶舱只读索引（派生，不提交；真源仍是按日目录）
reports/
  YYYY-MM-DD/
    analysis.json           # 当日分析真源
    daily_inspection.html   # 正式日报
    daily_inspection.md     # 可选调试
    registration.xlsx       # 设备登记表（inventory 全量 + 当日巡检/健康/解析提示）
backups/
  YYYY-MM-DD/
    <device-id>.cfg
logs/
temp/
```

禁止使用管理 IP 或 hostname 作为目录名，禁止自行发明其他组织方式。

## 程序根与数据根（LAN-72）

**程序根** = 仓库根：源码、`frontend/dist`、`docs/device-inventory.json`、`config/`（含 gitignore 的
`settings.yaml`）、`.venv`、包装脚本。

**数据根** = `raw/` `data/` `reports/` `backups/` `logs/` 以及 `data/cockpit.sqlite` 的父级。上面的「日期优先 + 设备
id」不变。

默认不配环境变量、不配 `paths.data_root` 时，数据根 = 程序根（与现网采集机现在的路径完全一样）。

只准走 `aion.config.resolve_data_root()`（包装脚本经 `scripts/_print_data_root.py` 调同一函数）：

1. 环境变量 `AION_DATA_ROOT`（非空）
2. `config/settings.yaml` 的 `paths.data_root`（非空）
3. 否则 = 程序根

相对路径相对**程序根**展开。绝对路径可以。仓库和文档不要写死盘符。空字符串 / 缺键 = 未配置。类型非法 → `ConfigError`，CLI
exit 2。

不自动搬迁、不靠符号链接当主路径。要拆时人拷数据根整棵，再填 `paths.data_root` 或设 `AION_DATA_ROOT`。inventory 仍在程序根
`docs/`；settings 仍在程序根 `config/`；私钥仍 `~/.ssh/`。

包装脚本工作目录仍是程序根（`$PSScriptRoot` 的上一级）；日志写在数据根 `logs/`。未配置时就是程序根 `logs/`。

换机两套布局见 `docs/ops-windows-migrate.md`。

## 离线许可（LAN-74）

日检、日报、登记、工作台启动在读完 settings 之后会做一次**本机离线**许可校验。不是产品：不上网激活、不绑机器、不验签。
cleanup 不检查。

**默认不强制。** `config/settings.yaml` 的 `license.required` 缺省 `false`。现网不放许可文件、不改这项，行为和现在完全一样。

文件在**程序根** `config/license.json`（gitignore，与 `settings.yaml` 一起不入库），不要放到数据根。示例
`config/license.example.json`。

运维怎么做（不改 Python，不写死盘符）：

1. 把 `config/license.example.json` 复制成程序根 `config/license.json`
2. 填 `issued_to`（谁在用，例如站点名，非空字符串）和 `expires`（`YYYY-MM-DD`）。`note` 可选，只记录、不参与判定
3. 若这台机器必须有许可：在 `config/settings.yaml` 把 `license.required` 改成 `true`（必须是 bool，不能写成字符串）
4. 失败时 collect / 日报 / 登记 / `serve_cockpit_api.py` 都是 exit 2，窗口或日批日志里有 `[error]` 和原因。不采集、不写当天产物、不听
   8766。看数据根 `logs/` 里对应那条（未配置时就是程序根 `logs/`）
5. 截止日按本机日历日期，与日检「今天」同一套；`expires >= 今天` 仍有效

已经放了 `license.json` 时，即使 `required` 仍是 false，也会校验结构和截止日；文件坏了或过期同样 exit 2。
包装脚本不解析许可文件。四个日批名字和时间不变，不注册驾驶舱，不新增第五个任务。

## 采集

- 只使用只读账号（nmclaw）
- SSH 私钥统一放在用户 `~/.ssh/` 目录
- **每台设备必须在 inventory 中填写 `ssh_key`（仅文件名，如 `nmclaw_rsa` / `nmclaw_ecdsa`）**；解析为 `~/.ssh/<ssh_key>`
- 缺少 `ssh_key` 时采集直接失败（CLI 退出码 2）；禁止用全局配置或环境变量轮询多把密钥
- 禁止把私钥路径硬编码进代码；`config/settings.yaml` 的 `private_key_path` 已弃用，仅保留超时/重试/算法等会话参数
- 同时保存原始文本 + 结构化 JSON
- `raw/` 与 `backups/` 是终端渲染后的原样文本：去掉回显命令、翻页符、尾部提示符和首尾空行，并去掉每行行尾空白。不压缩行内连续空格或制表符，表格对齐和配置里的长空格保持不变
- 必须处理分页、超时、重试
- 厂商差异通过 `src/aion/vendors/` 插件注册表分发（`supports` / `commands` / `parse`）。collect 与 `get_*_commands`
  只查表，禁止按 hostname/IP 写死，也禁止在 collect 里堆厂商 if/elif。命令表仍以 `docs/profiles.md` 与 `src/aion/profiles/`
  为准。
- 脚本必须可独立命令行运行，并返回明确成功/失败状态
- **会话层**：自研 Paramiko 客户端（`src/aion/ssh/`）。**不引入 Netmiko。** 主机密钥默认校验 `~/.ssh/known_hosts`（匹配继续 /
  不匹配拒绝 / 未知 TOFU 追加）。legacy 算法按连接启用，不改 Transport 类首选列表；设备可用可选布尔字段 `legacy_algorithms` 覆盖全局
  `ssh.allow_legacy_algorithms`。见 `docs/ops-ssh-hostkeys.md`。
- **解析**：自研 parser。**不引入 ntc-templates**（三厂商输出差异大，该库覆盖不了本机机型）。

### CLI

主入口：

```text
python scripts/collect.py --profile basic --device-id <id>
python scripts/collect.py --profile standard --device-id <id>
python scripts/collect.py --profile basic --all
python scripts/generate_daily_report.py
python scripts/generate_daily_report.py --date YYYY-MM-DD
python scripts/generate_daily_report.py --no-markdown
python scripts/cleanup_old_data.py --dry-run
python scripts/cleanup_old_data.py --date-ref YYYY-MM-DD
python scripts/generate_registration.py
python scripts/generate_registration.py --date YYYY-MM-DD
python scripts/rebuild_cockpit_index.py
python scripts/rebuild_cockpit_index.py --date YYYY-MM-DD
python scripts/rebuild_cockpit_index.py --all-days
python scripts/serve_cockpit_api.py
python scripts/serve_cockpit_api.py --port 8766
# 离线启动（采集机）：见 docs/ops-windows-cockpit.md
# powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_cockpit_api.ps1
```

- `--profile`：`basic` 或 `standard`；其它值退出码 2
- `standard` 目前 Huawei + H3C + DPtech LSW（switch）+ ADX（loadbalancer）；其它厂商/类型单台 exit 2，批量 skip
- `--device-id` 与 `--all` 互斥，必须具备其中之一
- `--date`：可选，`YYYY-MM-DD`。省略时采集日是采集机本机当天（`date.today()`，本地日历日，不是 UTC，也不是设备时钟）。
  显式传入只能等于本机当天。早于或晚于当天退出码 2，发生在读配置、许可检查、读 inventory、建立 SSH 之前，
  也不调用 `collect_one` / `collect_batch`，不写 `raw/`、`data/`、`backups/`。没有 `--force-date`，也没有环境变量可以越过。
  `collect_basic.py` 走同一个入口。历史日报用 `generate_daily_report.py --date` 读已经落盘的 `data/`，不是再登录设备补采。
  日期字符串非法时仍是 argparse 用法错误（退出码 2）
- 批量按 `docs/device-inventory.json` **数组顺序**、单进程顺序执行；单台失败默认继续
- 批量只采集：`enabled: true` + 非空文件名 `ssh_key` + 已实现该 profile 的 vendor
- 可选 `--fail-fast`：遇首台失败即停
- 退出码：`0` 全部应采成功 / `1` 至少一台采集失败 / `2` 参数、清单或配置错误（含 JSON 非法、id 重复/非法、`--config` 指定但不存在、settings 语法或
  `ssh`/`retention`/`paths.data_root`/`license.required` 关键类型非法，以及离线许可校验失败）
- 批量结束写入 `data/YYYY-MM-DD/summary_<profile>.json`（真源），并同步一份 `summary.json`（最后一次 batch）
- 单设备 meta 写入 `data/YYYY-MM-DD/<id>/meta_<profile>.json`（真源），并同步一份 `meta.json`（最后一次采集）
- 兼容入口：`scripts/collect_basic.py` 转调统一入口（自动补 `--profile basic`）
- 日报：`python scripts/generate_daily_report.py [--date YYYY-MM-DD]`，只读 `data/YYYY-MM-DD/`，写出
  `reports/YYYY-MM-DD/analysis.json` 与 `daily_inspection.html`（正式）；默认另写 `daily_inspection.md`（调试，可用
  `--no-markdown` 关闭）。不调用模型、不采集。规则见 `docs/reporting.md`。退出码：`0` 已写出正式文件（缺摘要/单机 JSON 则该段降级）/ `2`
  参数错误或该日 `data/` 目录不存在
- 登记表：`python scripts/generate_registration.py [--date YYYY-MM-DD] [--inventory PATH] [--config
  PATH]`，以 `docs/device-inventory.json` 数组顺序输出全量行到 `reports/YYYY-MM-DD/registration.xlsx`。当日 `data/`
  与 `backups/` 可选叠加（basic/standard 状态、配置备份、CPU/内存/温度/电源）；风险列优先读当日 `analysis.json`，没有则轻量调用现有
  `risk_engine`。「配置备份」列优先读当日 `analysis.json` 的 `inspected[].backup_status`（有备份 / 缺当日 / 与上次相同 /
  有变更，中文与日报一致；`changed` 可附短摘要，不落全量 diff），无 analysis 时才回退旧有/无；缺当日仍标红，变更不改 `risk_engine` 扣分。「解析提示」列读当日
  `analysis.json` 的 `parse_warnings`（按设备短摘要，无则空），不并入异常摘要、不改扣分。无当日 data
  时巡检/健康列填「无」或「—」，仍写出全部清单行。主机名/型号：当日 `identity.json` 非空则覆盖清单。不调用模型、不采集。退出码：`0` 已写出 / `2` 清单或配置错误 /
  `1` 其它失败。Windows 日批：`scripts/run_registration_daily.ps1`（`AI-OM-registration-daily` 04:15，在 report
  04:00 之后）。登记表之后 rebuild：包装脚本末尾调 `python scripts/rebuild_cockpit_index.py`（无参数=今天）；登记失败仍
  rebuild，exit 2 且还没跑生成则跳过；退出码取较重。不另开第五个任务，不启 8766。
- Windows 日批包装：`scripts/run_basic_all.ps1`（`AI-OM-basic-daily`
  02:30）、`scripts/run_standard_all.ps1`（`AI-OM-standard-daily`
  03:30）、`scripts/run_report_daily.ps1`（`AI-OM-report-daily`
  04:00，`--no-markdown`）、`scripts/run_registration_daily.ps1`（`AI-OM-registration-daily` 04:15，末尾
  rebuild 索引）。可选周清理：`scripts/run_cleanup.ps1`（`AI-OM-cleanup-weekly`）。说明见
  `docs/ops-windows-*-schedule.md`。工作目录仍是程序根；日志在数据根 `logs/`（未配置时即仓库根 `logs/`）。不另开第五个任务。
  四个包装在写 `start` 之前共用程序根 `temp/recovery/pipeline.lock`（独占文件句柄，不是 PID 文件）。锁被占用时退出码 3，
  不启动该阶段的 Python。漏窗协调器代码已在 main，尚未注册；`config/recovery.yaml` 不存在且未批准。
  说明见 `docs/ops-windows-recovery.md`。`StartWhenAvailable` 不是按依赖顺序的自动补跑。不另开第五个任务。
- 驾驶舱离线启动（LAN-68 已落地）：`scripts/run_cockpit_api.ps1` 只做索引重建 + 启动 `serve_cockpit_api.py`（只绑
  `127.0.0.1:8766`）。**不注册**任务计划。索引进日批已由 LAN-70 挂在登记表 04:15 之后；手动 `run_cockpit_api.ps1` 仍不注册。说明见
  `docs/ops-windows-cockpit.md`。换机见 `docs/ops-windows-migrate.md`（LAN-73 已落地；LAN-72 已落地可拆数据根）。
- 换机（LAN-73 已落地；LAN-72 已落地可拆数据根）：默认仍是仓库根 = 程序 + 数据。拆开后程序走 Git，数据根整棵拷（仍不拷
  `cockpit.sqlite`，新机 `--all-days`）。必移 Git 仓库（含已提交的 `frontend/dist`）、`.venv` 或按
  `requirements.txt` 重装、`docs/device-inventory.json`，以及运行时 `data/` `reports/` `raw/` `backups/`
  `logs/`（若要历史）。不移 / 不交付：`config/settings.yaml`（新机按 example 现写；已拆则填 `paths.data_root` 或任务环境
  `AION_DATA_ROOT`）、`config/license.json`（gitignore；许可文件跟程序走，不跟数据根；默认不强制，现网可不放）、`~/.ssh`
  私钥、`node_modules`、资料库 PDF、`data/cockpit.sqlite`。新机四个日批按
  `docs/ops-windows-*-schedule.md` 注册，**不**注册驾驶舱；先 `rebuild_cockpit_index.py --all-days` 再
  `run_cockpit_api.ps1`。入口仍是 `http://127.0.0.1:8766/`。不写死盘符。逐步说明见 `docs/ops-windows-migrate.md`。
- 清理：`python scripts/cleanup_old_data.py [--dry-run] [--date-ref YYYY-MM-DD]`，无 `--root` 时清**数据根**（不是想当然的程序根）。按
  `config/settings.yaml` 的 `retention`（缺省见 `settings.example.yaml`）删除超龄 `YYYY-MM-DD` 目录或 `logs/`
  带日期文件名；不动 `.gitkeep`，不删 date-ref 当天。`--root` 仍是「这块数据树的根」。退出码：`0` 成功（含 dry-run）/ `2` 参数或配置错误。
- 驾驶舱索引：`python scripts/rebuild_cockpit_index.py [--date YYYY-MM-DD] [--all-days]`，只读数据根已有 `data/` 与
  `reports/`，写出数据根 `data/cockpit.sqlite`（gitignored）。无参数按本机「今天」（与日报相同）。`--date` 只重建该日；`--all-days`
  扫描已有日期目录。手动启动若 `data/` 已有多日，先 `--all-days`（无参只写今天，矩阵会缺旧日）；换机见
  `docs/ops-windows-migrate.md`。库损坏可重建；同一天先删后写。不调用模型、不采集、不启动 HTTP。缺日不崩溃。退出码：`0` 已写出 /
  `2` 参数错误。日批由 LAN-70 在 `run_registration_daily.ps1` 末尾无参数调用（登记表之后 rebuild）。本机页面 Web 已撤回（LAN-47），无
  `run_cockpit.py` / 无 8765。
- 驾驶舱只读 API + 静态页（LAN-48 / LAN-49 / LAN-71 / LAN-79）：`python scripts/serve_cockpit_api.py [--port PORT]
  [--root PATH]`，stdlib `http.server`，**只绑** `127.0.0.1`（默认端口 8766，无 `--host`，`0.0.0.0` 不可用）。同一进程提供
  JSON API 与已入库的 `frontend/dist`。不采集、不调模型、运行时不调 Node、不读 `raw/`；`backups/*.cfg` 只有
  `GET /export/backup/<YYYY-MM-DD>/<device-id>.cfg`（LAN-170）按原样返回单个文件：不解析、不建索引、不进 sqlite，设备 id 须在
  当前清单里，演示数据根关闭（404 `backup_download_disabled`）；其余接口不读 `.cfg` 正文。
  JSON（LAN-155 起）：`GET /api/days|fleet|timeline`、`GET /api/device/{id}`、`GET /api/device/{id}/trend`
  （`src/aion/cockpit/deck.py`），`GET /api/backups?month=YYYY-MM`（配置备份月历，`src/aion/cockpit/backups.py`，只用
  `analysis.json` 的备份状态与字节数）；导出仅已有 `GET /export/daily_inspection.html`、`GET
  /export/registration.xlsx` 与上面的单个配置备份。为了消费全部采集结果，驾驶舱读取 `data/YYYY-MM-DD/<id>/*.json` 结构化文件与
  `summary_*.json`，但不返回 SSH 凭据字段（`username` / `auth_method` / `ssh_key` / `ssh_port`）与本机绝对路径
  （`*_path` / `*_dir`）。显示状态与风险级别复用 `read_model.assemble_day`，不另算。`DeviceDay` 含设备级
  `clock_unreliable` / `device_recorded_time`（只读转义当日
  `analysis.json` 的 `inspected[]` / 风险行；缺则省略）。`counts.attempted` ≠ `inspected` ≠ `failed` ≠
  `not_run`；缺日 counts 为 null，不填 0。缺日 / 空库返回结构化 JSON，不 500。异常缺 `frontend/dist` 时 API 仍可用，`GET /` 返回
  `frontend_missing`（提示 `git pull`，不写采集机 `npm install`；不 500）。静态路径不托管 `raw/` `data/` `backups/`
  `reports/` 目录。退出码：`0` 进程结束 / `2` 参数错误。无 `run_cockpit.py` / 无 8765。采集机启动 = 拉代码 + `.venv` +
  `run_cockpit_api.ps1`，见 `docs/ops-windows-cockpit.md`。换机见 `docs/ops-windows-migrate.md`。离线许可见上文「离线许可」；默认不强制，失败则不听端口。
  行为由 `tests/test_cockpit_api.py`、`tests/test_cockpit_deck.py`、`tests/test_cockpit_quality.py` 锁住（无 Playwright）。
  `GET /api/days` 另返回 `dataset`（`local` / `demo`）；数据根有 `DEMO_MANIFEST.json` 时为演示根，读清单不回退到程序根。
- 脱敏演示数据（LAN-155）：`python scripts/build_demo_dataset.py --out DIR [--source ROOT] [--days N | --all-days]`
  （`src/aion/demo/sanitize.py`）。只读数据根的 `data/` `reports/analysis.json` `reports/daily_inspection.html` 与清单，
  不读 `raw/` `backups/` `config/` 与私钥，不改源数据；替换主机名、站点、IP、MAC、序列号、账号、路径；`registration.xlsx`
  不发布。写完重建演示根的索引并做泄漏扫描，干净才写 `DEMO_MANIFEST.json`。退出码：`0` 通过 / `2` 参数或路径不安全 /
  `3` 有残留（输出清空）。云端部署见 `docs/ops-cloud-demo.md`；行为由 `tests/test_demo_sanitize.py` 锁住。

### 驾驶舱前端（LAN-49 / LAN-79）

`frontend/dist/` **随仓库提交**（LAN-79）。采集机日常启动不装 Node、不跑 npm：拉代码 + `.venv` + `run_cockpit_api.ps1`。逐步操作见
`docs/ops-windows-cockpit.md`。换到另一台 Windows 见 `docs/ops-windows-migrate.md`。

开发机改页面源码后重建并把新 dist 一并提交：

```text
cd frontend
npm ci
npm run build
```

源码为 React + Vite（LAN-155 重构），自绘 SVG 图表，字体随包离线；运行时只有 stdlib HTTP 托管 dist。
响应式规则集中在 `frontend/src/styles/responsive.css`（内容限宽、2K/4K 等比放大、≤ 900 px 手机布局）。
提交的 dist 以 `/` 为根；云端挂子路径时用 `AION_BASE=/aion/ npm run build` 另行构建，不提交该产物。

根目录 `.gitignore` 用 `/dist/` 只忽略仓库根 Python 打包产物，不误伤 `frontend/dist`。`node_modules/` 仍不入库。本机之后只跑 Python：

```text
python scripts/rebuild_cockpit_index.py
python scripts/serve_cockpit_api.py
```

或包装脚本（重建索引后启动，**不**注册任务计划）：

```text
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_cockpit_api.ps1
```

浏览器只打开 `http://127.0.0.1:8766/`。运行时无 Node、无 CDN。

### 采集 Profile

**完整定义、命令表、成功标准见 `docs/profiles.md`（单一事实源）。**

摘要：

| Profile | 状态 | 内容边界 |
| --- | --- | --- |
| basic | **已实现并冻结** | 身份、CPU/内存、接口概况、配置备份 |
| standard | Huawei + H3C + DPtech LSW + ADX 已实现 | 堆叠/主备、环境（电源/风扇/温度）、告警摘要、日志采样、时钟 |
| deep | 占位 | 邻居、路由、会话、光模块等专项 |

- basic **不再增加命令**；旧文档中的告警/堆叠/环境已移出 basic，归属 standard。
- Profile 成功 = 该 profile 下全部 `required=True` 命令成功；optional 失败不拖垮整机。

## 输出

- 结构化结果使用 JSON
- 时间格式：YYYY-MM-DD 或 YYYY-MM-DD HH:MM:SS

## 开发顺序

1. 选一台设备打通完整公共框架（连接、采集、落盘、基础解析）
2. 用同厂商第二台设备验证框架通用性
3. 完善该厂商解析插件
4. 再引入下一个厂商
5. basic 冻结后：按 `docs/profiles.md` 推进 standard（先点名验证命令，再写 profile/parser）

## Git

- 不提交 raw/、data/、logs/、temp/、backups/ 运行时数据（含 `data/cockpit.sqlite`）
- 重要变更同步更新 PROGRESS.md 与 CHANGELOG.md

## 类型、编码与第三方库（开发约定）

> 目的：减少 Pylance/pyright 噪音，并避免 paramiko 等网络库在 bytes/str 边界上的运行时错误。
> 说明：当前代码以人工/会话编写为主；若后续用生成器批量产出代码，也应遵守本节。

### 1. 网络 I/O 边界

- 底层 `socket` / `paramiko.Channel` 的 `send` / `recv` 统一按 **bytes** 处理
- 发送前若持有 `str`，显式 `encode("utf-8")`；字面量优先写 `b"..."`  

推荐写法：

```python
to_send = payload if isinstance(payload, (bytes, bytearray)) else payload.encode("utf-8")
channel.send(to_send)
channel.send(b" ")
```

### 1b. 文本 I/O 与 Windows 编码

采集机为中文 Windows（代码页 936），Python 默认文本编码是 GBK，任务计划程序也不设 `PYTHONUTF8`。

- `open()` / `read_text()` / `write_text()` 读写文本必须显式 `encoding="utf-8"`（`src/`、`scripts/` 当前全部遵守）
- `subprocess` 文本模式须带 `encoding=` 或 `errors="replace"`：`powershell.exe` 与 `cmd` 子进程输出是 GBK
- `scripts/*.ps1` 只写 ASCII，或存为带 BOM 的 UTF-8：任务计划程序用 Windows PowerShell 5.1 执行，
  它把无 BOM 的 UTF-8 按 GBK 读（`tests/test_ps1_encoding.py`）
- 换行符由 `.gitattributes`（`* text=auto`）统一：索引一律 LF，工作区随本机 `core.autocrlf`

### 2. 访问第三方库内部属性（硬规则）

Paramiko 等库的内部接口（以下划线开头）在源码中存在，但类型存根通常不导出。Pylance 会报
`reportAttributeAccessIssue`（「属性未知」）。这是类型噪音，**不是**运行时错误。

**硬规则**（新增或改动相关代码时必须遵守）：

- 仅在有充分理由时访问或修改库内部属性
- **必须**用 `cast(Any, ...)` 或 `# type: ignore[attr-defined]` 包住该访问，并在旁注释原因与影响范围
- **禁止**留下 Pylance `reportAttributeAccessIssue` 红线后提交/结束任务
- **禁止**为消告警而全局关闭类型检查或改 `pyrightconfig.json` 的 `typeCheckingMode`
- 重写父类 `@property` 时，`super()` 常被推断为 `object`，必须 `cast(Any, super())`

已出现、必须按上面处理的 Paramiko 内部名（不完整，同类一律照此）：

- `Transport._preferred_kex` / `_preferred_keys` / `_send_message`
- `AuthHandler._client_handler_table` / `_get_key_type_and_bits` / `_finalize_pubkey_algorithm` /
  `_get_session_blob`

示例：

```python
from typing import Any, cast

transport_cls = cast(Any, paramiko.Transport)
# 兼容仅支持 SHA-1 KEX 的旧交换机（如 S5720）
transport_cls._preferred_kex = tuple(preferred_kex)  # type: ignore[attr-defined]

# AuthHandler 存根未声明内部方法；super() 在同名 property 上会被推断为 object
parent = cast(Any, self)
table = cast(Any, super())._client_handler_table.copy()
cast(Any, self.transport)._send_message(msg)
```

### 3. 依赖与兼容范围

- `requirements.txt` 中明确版本范围（当前：`paramiko>=3.5,<4`）
- 锁定原因：较新的 Paramiko 主版本移除了 SHA-1 KEX，部分接入交换机（如 S5720）无法连接；设备侧 SSH 算法升级前保持 3.x
- 不引入 netmiko
- 不引入 ntc-templates；解析自研
- 日报允许 **jinja2**；登记表允许 **openpyxl**；禁止 pandas / matplotlib / playwright / weasyprint
- 运行时 CPU/内存/温度阈值以 `config/settings.yaml` 的 `thresholds`
  为准（`aion.thresholds.get_thresholds`）；代码内仅为默认值。DPtech 解析器的温度异常计数用这份默认值，不在解析时读 settings 文件。非法类型 → `ConfigError`

### 4. 编辑器与类型检查（建议，非阻断门禁）

- Grok build、Claude Code 并用，共用 `AGENTS.md`（`CLAUDE.md` 仅导入它）。
  仓库不再有共享 IDE 配置（`.vscode/`、`.devin/` 已于 2026-10-16 删除，
  见 CHANGELOG）。编辑器/类型检查统一用程序根 `.venv` 解释器，确保能解析已安装的 `paramiko`
- Markdown：规则在 `.markdownlint.json`（编辑器）与 `.pymarkdown.json`（命令行 / CI），两者保持同一套：
  全部默认规则，**不限行长**（MD013 关闭，中文无空格，硬折行只会在句中断开），标题与列表前后留空行。
  检查范围 = Git 跟踪的 `*.md` 减去 `.markdownlintignore`；归档（`docs/archive/`）、
  探测记录（`tests/fixtures/`）不检查。校验：`.venv/Scripts/python.exe scripts/lint_markdown.py`
  （`scripts/lint_markdown.ps1` 为同一入口的包装），CI 阻断。仓库技能（`.agents/skills/`，当前无）须 YAML frontmatter
- 类型分析以仓库根 **`pyrightconfig.json`** 为准（`typeCheckingMode` / `extraPaths` 写在此文件；
  Pylance 与 pyright CLI 均读它，不要再造仓库级 IDE 配置重复这些开关）
- 假阳性用局部 `cast` / `type: ignore`，不要全局关闭检查
- CI 跑 `pytest tests`、`pyright src scripts tests` 与 Markdown lint（`.github/workflows/ci.yml`，LAN-150 起；LAN-151：依赖装入 `.venv` 对齐 `pyrightconfig.json`，版本固定为本地所用）；编辑器接入仍为建议，非阻断门禁

ignore **职责**（`.cursorignore` / `.cursorindexingignore` 早在
2026-10-10 已删除，表中不再出现）：

| 文件 | 作用 | 放什么 |
| --- | --- | --- |
| `.gitignore` | 不进 Git | 运行时数据、`config/settings.yaml`、`config/license.json`、venv、`node_modules/`（`frontend/dist` 入库，LAN-79）、`.vscode/`、`.devin/`、`.pytest_cache/` |
| `.markdownlintignore` | 编辑器 markdownlint 与 `scripts/lint_markdown.py` 共同跳过 | `.venv/`、`node_modules/`、`temp/`、`.pytest_cache/`、`资料库/`、`docs/archive/`、`tests/fixtures/` |

机密不入库由 `.gitignore` + 只读账号纪律承担。`资料库/**/*.md` 保持可读、可 `@` 引用；
`config/license.json` 与 `config/settings.yaml` 一样只留在本机。

### 5. 与“生成器”的关系

- 不要求现阶段实现 grok build 后置 pyright 钩子
- 若未来引入代码生成：生成物应遵守本节 bytes / 类型绕过约定，并在文件头注明生成来源
