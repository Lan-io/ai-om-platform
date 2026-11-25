# Windows 采集机换机迁移

换一台 Windows 采集机：只拉仓库 + 拷运行时数据 + Python，能继续日检和打开工作台。  
**不装 Node，不手改代码。**

本说明分两种布局。**未拆（默认）**：不配 `AION_DATA_ROOT`、不配 `paths.data_root`，仓库根 = 程序 + 数据，和现在一样。  
**已拆**：代码在程序根（仓库根），运行时目录在数据根。两种都不要写死盘符。工作目录仍是程序根（包装脚本用 `$PSScriptRoot`
定位）。若要举例，写「例如本机仓库根」或「例如本机数据根」。

许可文件跟程序走，不跟数据根（LAN-74）：程序根 `config/license.json`，示例 `config/license.example.json`。默认
`license.required=false`，现网可不放。不要把许可文件拷进数据根。

换机过程不要手跑 `collect.py --all`。日检仍靠四个已有日批。不要注册驾驶舱，不要第五个任务。不要自动搬迁脚本。

2026-11 gw → aiom 这一次换机的机器、闸门、验收与切换步骤见 `docs/ops-migrate-gw-to-vm.md`。

## 布局：未拆（默认）

仓库根 = 程序 + 数据。运行时 `data/` `raw/` `reports/` `backups/` `logs/` 就在仓库根下。  
现网采集机不改 settings，日检和工作台路径与现在完全一样。

## 布局：已拆

程序根仍是仓库根：源码、`frontend/dist`、`docs/device-inventory.json`、`config/`、`.venv`、包装脚本。  
数据根是 `raw/` `data/` `reports/` `backups/` `logs/` 以及 `data/cockpit.sqlite` 的父级。日期优先 + 设备 id 不变。

解析顺序（全仓库同一处，不要各脚本各算）：

1. 环境变量 `AION_DATA_ROOT`（非空）
2. `config/settings.yaml` 的 `paths.data_root`（非空）
3. 否则 = 程序根

相对路径相对程序根展开。绝对路径可以。不要写死盘符。空 / 缺键 = 未拆。

不自动搬迁。要拆时人拷数据根整棵，再在新机现写 settings 并填 `paths.data_root`，或在任务环境里设 `AION_DATA_ROOT`。  
仍不拷 `data/cockpit.sqlite`，新机 `--all-days` 重建。

## 必移：程序

| 项 | 说明 |
| --- | --- |
| Git 仓库 | `git clone` 或整目录拷。须含已提交的 `frontend/dist/`（LAN-79）。日常启动不要从开发机另拷 dist |
| `.venv` 或重装 | 可把旧机仓库 `.venv` 拷过来；Python 版本或路径对不上，就在新机建 3.11+ 虚拟环境，再 `pip install -r requirements.txt` |
| `docs/device-inventory.json` | 在程序根，拉代码就有。若旧机有**未提交**的清单改动，把该文件一并拷过来 |

确认新机程序根能看到 `frontend/dist/index.html` 和 `docs/device-inventory.json`。不要装 Node，不要跑 npm。

## 必移：运行时目录（不入库）

这些目录 gitignore，clone 不会带过来。保持「日期优先 + 设备 id」。不要改目录名，不要按管理 IP 或 hostname 重组。

| 目录 | 要不要 | 说明 |
| --- | --- | --- |
| `data/` | 必移 | 按日 `YYYY-MM-DD/<device-id>/` 与 `summary_*.json`。**不要**拷 `data/cockpit.sqlite` |
| `reports/` | 必移 | 日报 HTML、登记表 xlsx、`analysis.json` |
| `raw/` | 必移 | 原始命令输出 |
| `backups/` | 必移 | 配置备份 |
| `logs/` | 若要历史 | 日批与启动日志；不要也可以，新机空目录会再写 |

**未拆**：拷到**同一仓库根**下。

**已拆**：拷到**数据根整棵**（仍是 `data/YYYY-MM-DD/<device-id>/` 这一套，只是父级不是仓库根）。

## 不移 / 不交付

| 项 | 原因 | 新机怎么做 |
| --- | --- | --- |
| `config/settings.yaml` | gitignore；可能带旧机路径 | 在新机按 `config/settings.example.yaml` **现写**一份。不要把旧文件里的盘符路径抄过来。已拆则填 `paths.data_root` 或任务环境 `AION_DATA_ROOT` |
| `config/license.json` | gitignore；跟程序走，不跟数据根 | 默认 `license.required=false`，现网可不放。若新机要强制许可：从 `config/license.example.json` 在程序根现写一份，不要拷进数据根 |
| `~/.ssh` 私钥 | 不随仓库走，不是本说明的交付物 | 新机当前用户把 inventory `ssh_key` 文件名对应的私钥放到该用户 `~/.ssh/`。禁止写进脚本或任务参数 |
| `node_modules/` | 运行时无 Node | 不要拷，不要 `npm install` |
| 资料库 PDF | 不参与日检 / 工作台 | 不要当换机必带 |
| `data/cockpit.sqlite` | 派生层，不入库 | 到新机用 `--all-days` 重建 |

主机密钥校验仍走 `~/.ssh/known_hosts`。新机首次采集会 TOFU 追加；不要关校验。见 `docs/ops-ssh-hostkeys.md`。

## 新机要做

按顺序。全程工作目录是程序根（仓库根）。

### 1. 程序就位

仓库放到新机（clone 或拷）。Python 3.11+。恢复 `.venv` 或按 `requirements.txt` 重装。  
写出 `config/settings.yaml`（从 example 来，不写死盘符）。私钥放到当前用户 `~/.ssh/`。  
已拆：在这份 settings 填 `paths.data_root`，或给四个日批任务环境设 `AION_DATA_ROOT`。不要两套各写一套互相打架的路径。  
许可文件跟程序走：需要强制时把 `config/license.json` 放在程序根（从 `config/license.example.json` 现写），不要放进数据根。默认不强制，现网可以不放。

### 2. 运行时目录就位

**未拆**：把上一节必移目录拷进**这个**仓库根。

**已拆**：把上一节必移目录拷进**数据根**。不要只拷 `data/` 漏掉 `reports/`。不要把数据根再猜成仓库根下的同名目录。

目录结构仍是 `data/YYYY-MM-DD/<device-id>/`。

### 3. 四个日批（不要注册驾驶舱）

四个日批仍按已有文档注册，本说明不重复贴注册命令：

| 任务 | 时间 | 说明 |
| --- | --- | --- |
| `AI-OM-basic-daily` | 02:30 | `docs/ops-windows-basic-schedule.md` |
| `AI-OM-standard-daily` | 03:30 | `docs/ops-windows-standard-schedule.md` |
| `AI-OM-report-daily` | 04:00 | `docs/ops-windows-report-schedule.md` |
| `AI-OM-registration-daily` | 04:15 | `docs/ops-windows-registration-schedule.md`（末尾 rebuild 今天，不启 8766） |

**不要**把 `run_cockpit_api.ps1` 登记成任务计划。**不要**第五个日批。四个日批要注册；**不注册驾驶舱**。驾驶舱只在人在的时候手动开。  
任务「起始于」仍是程序根。日志会写到数据根 `logs/`（未拆时就是仓库根 `logs/`）。

### 4. 重建索引（多日必须 `--all-days`）

拷过来的 `data/` 若有多日，先在程序根：

```text
python scripts/rebuild_cockpit_index.py --all-days
```

无参 rebuild **只写今天**。只跑无参、或只跑包装脚本，历史时间线矩阵会缺旧日。

`data/cockpit.sqlite` 旧机那份不要拷、不要当真源。已拆时索引写在数据根 `data/cockpit.sqlite`。

### 5. 打开工作台

然后再：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_cockpit_api.ps1
```

包装脚本内部仍是无参 rebuild（只刷新今天），**不会**删掉 `--all-days` 已经写入的旧日。  
窗口不要关。浏览器只打开：

```text
http://127.0.0.1:8766/
```

不要打开局域网 IP。没有 `--host`，不能绑 `0.0.0.0`。不要改成 8765，不要运行 `run_cockpit.py`（已撤回）。

日常以后仍可只跑包装脚本（日批 04:15 会刷新今天）。换机**第一次**要先 `--all-days`。

同一台机器上的日常启动见 `docs/ops-windows-cockpit.md`。

## 怎样才算成功

- 不改 Python、不装 Node；四个日批在，驾驶舱任务不在
- 浏览器打开 `http://127.0.0.1:8766/` 能看到工作台（不是 `frontend_missing`）
- 历史时间线矩阵能看到拷过来的旧日，不是只有今天
- 任务管理器没有 `node.exe`
- 已拆时：新日检产物只出现在数据根；程序根不再长出新的 `raw/` `data/YYYY-MM-DD/` `reports/` `backups/`（测试夹具除外）

## 常见失败

| 现象 | 先查 | 处置 |
| --- | --- | --- |
| 首页「前端未构建」 | 检出太旧或没带 `frontend/dist` | `git pull` 或换成含 dist 的提交；不要在采集机 `npm install` |
| 矩阵只有今天 / 缺旧日 | 无参 rebuild；或没拷 `data/` | 确认运行时目录在数据根（未拆=仓库根）；再 `--all-days`，然后启动 |
| 页面「该日无巡检数据」 | 当天目录没拷过来，或索引未建 | 拷 `data/YYYY-MM-DD/` 后 `--all-days` |
| 日批跑不起来 | 没注册；或私钥 / settings 没在新机 | 按四份 schedule 文档注册；私钥在当前用户 `~/.ssh/`；settings 从 example 现写 |
| 已拆后日检仍写进仓库根 | 没配 `paths.data_root` 也没设 `AION_DATA_ROOT` | 空配置就是未拆。填一项即可，不要写死盘符 |
| 日检 / 日报 / 登记 / 工作台一启动就 exit 2，日志有 `[error]` 和 license | `license.required=true` 却没放文件，或 `config/license.json` 坏了 / 过期 | 许可文件跟程序走。按 `config/license.example.json` 在程序根现写；看数据根 `logs/` 那条 `[error]`。cleanup 不检查许可 |
| 有人让绑 `0.0.0.0` | 范围外 | 停手。本服务只绑 `127.0.0.1` |

## 禁止

- 禁止装 Node / 跑 npm / 把 `node_modules` 当交付物
- 禁止换机步骤里手跑真机 `--all`
- 禁止注册驾驶舱或第五个日批（例外：aiom 的 `AION-web-*` 开机常驻 Web 任务，2026-11-20 owner 决定，见 `docs/ops-migrate-gw-to-vm.md`）
- 禁止绑定 `0.0.0.0`、复活 `run_cockpit.py` / 8765
- 禁止写死盘符
- 禁止自动搬迁脚本；禁止用符号链接当主路径
- 禁止把 `config/license.json` 放到数据根；许可文件跟程序走
- 禁止提交 `raw/` `data/` `logs/` `backups/` `reports/`；禁止把 `config/settings.yaml`、`config/license.json` 和私钥入库
- 禁止手改 collect / parser / 扣分 / 索引 schema / API 路径
