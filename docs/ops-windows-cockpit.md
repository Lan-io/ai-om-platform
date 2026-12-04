# Windows 本机驾驶舱离线启动

把已经合入仓库的只读工作台，在采集机上按步骤打开。  
**不写代码。** 运行时只有 Python，没有 Node。浏览器只访问本机。

采集机日常启动 = **拉代码** + **`.venv`** + **`run_cockpit_api.ps1`**。不要装 Node，不要跑 npm，不要从开发机拷 `frontend/dist`。

换到另一台 Windows（拷仓库 + 运行时目录）见 `docs/ops-windows-migrate.md`。本页只写**同一台**上怎么打开工作台。

等价命令：

```text
python scripts/rebuild_cockpit_index.py
python scripts/serve_cockpit_api.py
```

包装脚本按顺序做这两步，优先用仓库 `.venv\Scripts\python.exe`。

## 文件

| 路径 | 作用 |
| --- | --- |
| `scripts/rebuild_cockpit_index.py` | 根据已有 `data/` / `reports/` 重建 `data/cockpit.sqlite`（不提交） |
| `scripts/serve_cockpit_api.py` | 本机只读 API + 静态页；只绑 `127.0.0.1`（默认 8766） |
| `scripts/run_cockpit_api.ps1` | 包装脚本（禁止 bat）：先重建索引，再启动服务 |
| `frontend/dist/` | 工作台页面（随仓库提交，LAN-79） |
| 本文件 | 采集机启动、核验、排查；开发机改页面后重建 dist |
| `docs/ops-windows-migrate.md` | 换机：必移 / 不移、日批、`--all-days` 后再启动 |

CLI 与绑定规则见 `docs/conventions.md`。本文件给采集机逐步操作。

## 和日批任务的关系

| 项 | 日批（basic / standard / report / registration） | 本页驾驶舱 |
| --- | --- | --- |
| 要不要注册任务计划 | 要（见 `docs/ops-windows-*-schedule.md`） | **不要**。索引进日批已挂在登记表 04:15（LAN-70：`run_registration_daily.ps1` 末尾 rebuild）。本启动脚本仍不注册 |
| 会不会登录设备 | basic / standard 会 | 不会 |
| 运行时有没有 Node | 没有 | 没有 |
| 地址 | 无页面 | 只开 `http://127.0.0.1:8766/` |

本包装脚本只用于人在采集机上手动启动。不要把它登记成 `AI-OM-*-daily` 任务。日批链仍是 02:30→03:30→04:00→04:15；04:15 多一步 rebuild，不启
8766。

## 前提

- 工作目录：程序根 / 仓库根（由 `$PSScriptRoot` 定位；不要把盘符当规范。若要举例，写「例如本机仓库根」）。运行时 `data/`
  `reports/` `logs/` 在数据根；未配置时数据根就是仓库根，见 `docs/conventions.md`「程序根与数据根」
- 采集机：Python 3.11+，依赖已装在仓库 `.venv`（驾驶舱不另装依赖，**没有 Node**，不跑 npm）
- 页面文件：`frontend/dist/index.html` **已在仓库里**（LAN-79）。`git pull` 即可；不要从开发机拷 dist，不要在采集机 `npm install`
- 索引：启动前重建一次 `data/cockpit.sqlite`。没有当日巡检时页面会写「该日无巡检数据」，服务仍可打开
- **不需要** SSH 私钥；本流程不采集、不改配置、不调用模型
- 离线许可默认不强制。现网不放 `config/license.json` 也能启动。若 `settings.yaml` 里 `license.required` 为 true，缺文件或过期则
  `serve_cockpit_api.py` exit 2、不听 8766；看数据根 `logs/cockpit-api-YYYY-MM-DD.log` 里的 `[error]`。许可文件跟程序走，不跟数据根
- 浏览器在**同一台采集机**上打开。不要从别的电脑访问，也不要改成监听 `0.0.0.0`
- 例外（2026-11-20 owner 决定）：aiom 上驾驶舱常驻，经 nginx + 门禁在 `https://172.16.18.246/` 提供，服务仍只绑 `127.0.0.1`。见 `docs/ops-migrate-gw-to-vm.md`「驾驶舱」

## 第一步：采集机拉代码

在仓库根：

```text
git pull
```

确认 `frontend/dist/index.html` 存在。日常启动到此为止，不要跑 `npm`。

## 第二步：采集机重建索引

在仓库根。无参数只重建**今天**：

```text
python scripts/rebuild_cockpit_index.py
```

成功会写出 `data/cockpit.sqlite`（不入库；写在数据根，未配置时即仓库根）。缺某一天不会崩溃。

若 `data/` 里已有多日（例如换机刚拷过来的历史），先：

```text
python scripts/rebuild_cockpit_index.py --all-days
```

否则历史时间线的状态矩阵会缺旧日。换机逐步说明见 `docs/ops-windows-migrate.md`。

`run_cockpit_api.ps1` 内部仍是无参 rebuild（只刷新今天）。换机首次应先 `--all-days` 再跑包装脚本；无参不会删掉已写入的旧日。

索引 schema 升级（LAN-159：v2 → v3，健康分列换成健康设备率列）时，打开旧库会自动加列、删旧列；未重建的旧日行
改为回读该日 `analysis.json`，数字正确但页面稍慢。升级后跑一次 `--all-days` 即恢复索引读取。

## 第三步：采集机启动服务

在仓库根：

```text
python scripts/serve_cockpit_api.py
```

推荐用包装脚本（先重建索引，再建服务；与上面两步等价）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_cockpit_api.ps1
```

窗口不要关。看到类似下面的字就对了：

```text
[ok] cockpit http://127.0.0.1:8766
```

停止：在该窗口按 `Ctrl+C`。

默认端口 8766。没有 `--host` 参数，不能绑 `0.0.0.0`。不要改成 8765，不要运行 `run_cockpit.py`（已撤回）。

## 第四步：打开浏览器

只打开：

```text
http://127.0.0.1:8766/
```

不要打开 `0.0.0.0`、不要打开 8765、不要用局域网 IP 当入口。

### 页面怎么走（LAN-155）

- 打开后先看到入口页（不显示系统数据），按 **进入系统**（或 Enter）到首页 `/home`；首页按 **进入驾驶舱**（或
  Enter）进入。模块：00 总览 / 01 设备群 / 02 风险台账 / 03 历史时间线 / 04 采集作业 / 05 配置备份 / 06 系统架构；任一设备可下钻到设备档案
- 顶部日期选择器切换巡检日；`[` `]` 前后一日，`Ctrl+K` 查找设备，`0`–`6` 切换模块，右上角切换亮 / 暗主题
- 旧版工作台（LAN-49 起的 `/day` 等页面）与 `/v2/` 预览地址已随 LAN-155 删除，只认 `http://127.0.0.1:8766/`
- 手机、平板与 2K / 4K 显示器自动切换布局；本机只绑 `127.0.0.1`，手机访问只适用于云端演示
- 云端脱敏演示（不在采集机上做）见 `docs/ops-cloud-demo.md`

### 展示模式（`/wall`，LAN-165）

- 汇报、大屏、投影访问 `http://127.0.0.1:8766/wall`：固定 1920×1080 画布按窗口等比居中缩放、四周黑边，五屏手动翻页（1 今晚结论 / 2 设备全景 / 3 需要处理 / 4 最近 14 天 / 5 一夜的工作），不自动轮播、不做下钻
- **翻页笔与按键**：翻页笔发送的 `PgDn` / `PgUp` 可直接翻页；也可用 `←` / `→`、`空格` 翻页，`1`–`5` 跳屏，`F` 全屏，`H` / `?` 打开说明，`Esc` 关闭说明，或点击画面（含黑边）左/右三分之一翻页
- **多屏投放**：每块屏开一个浏览器窗口并用 URL 锁定单屏，例如 `/wall?scene=fleet&lock=1`（支持 `scene=overview|fleet|risks|trend|delivery` 与 `date=YYYY-MM-DD`）。`lock=1` 时隐藏页脚且不响应翻页，仍可用 `F` 全屏与 `H` 查看说明
- **电视 / 大屏建议关闭过扫描**（电视设置中的 Overscan / 仅扫描 / 点对点模式），同时展示画布四周已预留 60px 安全区以避免边缘裁切

## 怎样才算成功

- 浏览器能打开 `http://127.0.0.1:8766/` 并看到工作台页面（不是 `frontend_missing`）
- 任务管理器里**没有** `node.exe`（运行时不调 Node）
- 本流程没有去登录交换机、没有改配置
- 异常缺 `frontend/dist` 时首页说明「前端未构建」，`http://127.0.0.1:8766/api/days` 仍能打开（不是 500）；这不是日常前提

## 开发机改页面源码（不是采集机日常步骤）

只在有 Node 的开发机、改了 `frontend/src` 之后做。采集机日常启动不要跑 `npm`。

```text
cd frontend
npm ci
npm run build
```

做完后应出现 `frontend/dist/`（里面有 `index.html`）。  
把 **新的 `frontend/dist` 一并提交**。换采集机时 `git pull` 即可，不要再拷目录。

没有 Node、仓库里也没有 `frontend/dist` 时：仍可启动服务，接口可用；浏览器打开首页会看到「前端未构建」说明（不是崩溃）。先 `git pull` 补上 dist，**不要**在采集机为启动去装 Node。

## 常见失败排查

| 现象 | 先查 | 处置 |
| --- | --- | --- |
| 窗口一闪就关 / 找不到脚本 | 是否在仓库根执行；路径是否为 `scripts\run_cockpit_api.ps1` | 先 `cd` 到仓库根（例如本机仓库根）；命令带 `-ExecutionPolicy Bypass` |
| `[error] unexpected` / 找不到 python | `.venv` 被删或未装依赖 | 恢复 `.venv` 并 `pip install -r requirements.txt`；包装脚本回退的 `python` 须在该账户 PATH 上 |
| 窗口一闪 / `[error]` 里有 license / not found / expired | `license.required=true` 或程序根 `config/license.json` 坏了、过期 | 许可跟程序走。按 `config/license.example.json` 现写；看 `logs/cockpit-api-YYYY-MM-DD.log`。默认不强制则不要改 `required` |
| 浏览器打不开 8766 | 启动窗口是否还在；是否看错端口 | 看窗口里的 `[ok] cockpit http://127.0.0.1:8766`；只访问这个地址 |
| 首页写「前端未构建」或 JSON 里有 `frontend_missing` | 本机检出没有 `frontend/dist`（过旧提交或未 pull） | `git pull` 检出含 dist 的提交；**不要**在采集机为启动去装 Node，不要 `npm install` |
| 页面打开但写「该日无巡检数据」 | 当日还没有 `data/YYYY-MM-DD/`，或索引未重建 | 等 04:15 日批（登记表之后 rebuild）跑完；或手动 `python scripts/rebuild_cockpit_index.py` 后重新启动 |
| 历史时间线矩阵缺旧日 | 无参 rebuild 只写今天；库里其实有多日 `data/` | 先 `python scripts/rebuild_cockpit_index.py --all-days`，再启动；换机见 `docs/ops-windows-migrate.md` |
| 有人让绑 `0.0.0.0` 或加 `--host` | 参数被改了 | 停手。本服务只绑 `127.0.0.1`，没有 `--host` |
| 有人让开 8765 / 跑 `run_cockpit.py` | 旧本机 Web（LAN-45/46） | 已撤回。现行入口是 `serve_cockpit_api.py` / 8766 |
| 任务计划里多了驾驶舱任务 | 误把本脚本登记成日批 | 删掉该任务。本启动脚本不注册计划；索引进日批走 04:15 `run_registration_daily.ps1`（LAN-70） |
| 日志在但窗口显示别的盘符 | 从别的目录复制了一份脚本 | 包装脚本用 `$PSScriptRoot` 定位仓库根；不要复制到桌面单独跑 |

重建索引退出码：`0` 已写出 / `2` 参数错误。  
服务退出码：`0` 进程结束 / `2` 参数错误或离线许可校验失败。  
包装脚本若拿不到 `$LASTEXITCODE` 则按 `1` 退出。运行日志：数据根 `logs/cockpit-api-YYYY-MM-DD.log`（未配置时即仓库根
`logs/`；不入库）。

## 禁止

- 禁止绑定 `0.0.0.0` 或增加 `--host`
- 禁止暴露 `raw/`、`backups/`、`data/`、`reports/` 目录给浏览器。唯一例外（LAN-170）：`/export/backup/<日>/<设备id>.cfg` 按原样返回单个配置备份（不解析、不建索引、清单外设备与路径穿越一律 404、演示数据根关闭），每次下载在 stderr 记一行 `backup-download time=… device=… date=… ip=… bytes=…`（不含正文；`ip` 取自 nginx 传入的 `X-Real-IP`，直连 8766 的本机进程可以伪造，只作参考）。边界：`127.0.0.1:8766` 本身不鉴权，门禁只在 nginx 的 `auth_request`；本机任何能登录的账户都可直连 8766 下载配置，所以采集机上不得增加可登录的普通账户
- 禁止运行时调用 Node / npm、禁止采集、禁止调用模型
- 禁止把 `node_modules/`、`raw/`、`data/`、`logs/`、`backups/` 提交进 Git。`frontend/dist` **要**随仓库走（LAN-79）
- 禁止复活 `run_cockpit.py` / `127.0.0.1:8765` / NOC 一屏
- 禁止把本包装脚本注册为 Windows 任务计划（LAN-70 把 rebuild 放进登记表日批，不注册第五个任务）
- 禁止改 `src/aion/profiles/` 命令表、parsers、`risk_engine`、索引 schema
- 禁止用 `.bat` 替代本包装脚本
- 禁止在本流程中跑真机 `--all`
- 禁止把「采集机 `npm install`」写成缺 dist 时的处置
