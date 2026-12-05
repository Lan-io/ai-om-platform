# 云端脱敏演示部署（LAN-155 / LAN-156 / LAN-158）

把驾驶舱放到云服务器上，作为项目 Demo 对外展示。数据来自现场真实巡检，经脱敏后发布。  
**这是展示环境，不是生产部署**：不采集、不连现场网络、不放 SSH 凭据、不跑日批。采集机的日常流程
（`docs/ops-windows-cockpit.md`）不变。

本地与云端共用同一套前端、同一个 `serve_cockpit_api.py` 和同一套 API；区别只在数据根里有没有
`DEMO_MANIFEST.json`。

云端只保留**一套**驾驶舱（`:443`，最新程序 + 最新脱敏数据）。日常刷新与升级只用开发机上的一条命令
`scripts/publish_demo.py`，见「更新演示数据（发布脚本）」；下面第一步到第四步是它自动完成的内容与首次部署说明。

## 边界

| 项 | 采集机（本地） | 云端演示 |
| --- | --- | --- |
| 数据来源 | 本机 `data/` `reports/` | `build_demo_dataset.py` 的输出目录 |
| 设备采集 / 日批 | 有 | **没有** |
| SSH 私钥、`config/settings.yaml`、真实清单 | 有 | **不放** |
| 监听 | `127.0.0.1:8766` | 同样只绑 `127.0.0.1`，由反向代理对外 |
| 访问控制 | 本机 | 开屏门禁码（nginx `auth_request` + 门禁服务），见第四步 |
| 页面标识 | 无 | 每页显示「DEMO · 脱敏现场数据 · 截至 日期」 |
| 登记表 xlsx | 可下载 | 不发布（二进制未脱敏），页面标「演示环境不发布」 |
| 配置备份（`05 配置备份`） | 月历 + 单日 `.cfg` 下载 | 只显示状态（来自脱敏后的 `analysis.json` 与字节数），不提供下载；数据集不含 `.cfg`，`/export/backup/...` 返回 404 `backup_download_disabled` |

## 第一步：在采集机（aiom）生成脱敏数据

发布脚本经 `ssh aiom` 自动执行这一步，输出到 aiom 的临时目录，取回后即删除。手工执行（aiom 上，程序根）：

```text
cd C:\ai-om-platform
.venv\Scripts\python.exe scripts\build_demo_dataset.py --out %TEMP%\aion-demo --days 30 --rerender-reports
```

- `--days N`：最近 N 个日期目录（默认 30）；`--all-days`：全部。`--source` 默认是解析后的数据根。
- `--rerender-reports`：用**当前**日报模板，从脱敏后的 `analysis.json` 重新渲染每天的 `daily_inspection.html`，
  再走一遍脱敏；旧格式渲染不了的日期保留脱敏后的原文件，并打印 `[warn] <日期>`。不写源数据根的 `reports/`。
- `--out` 必须是新目录或空目录，且不能在数据根的 `data/` `reports/` `raw/` `backups/` `docs/` `config/` 里。
- 只读 `data/<日>/**/*.json`、`reports/<日>/analysis.json`、`reports/<日>/daily_inspection.html` 与清单；
  **不读** `raw/`、`backups/`、`config/`、SSH 私钥；不改源数据。

替换规则：

| 内容 | 处理 |
| --- | --- |
| 主机名 / sysname（含日志、风险、建议正文里的出现） | `SITE-A-CORE-S12700E-8-01` 这类按站点、角色、型号编号的化名 |
| 站点代号 | `SITE-A`、`SITE-B` |
| 管理地址与其他 IPv4 | 映射到 `198.18.0.0/15` 基准测试网段；掩码、反掩码、`127.x` 保留 |
| IPv6、MAC | `2001:db8::/32` 文档网段；本地管理 MAC |
| 序列号 / ESN | `DEMO` + 散列 |
| 清单账号、日志里 `user=` 一类账号，以及 `SSH user X (`、`User X logged out`、`-User=X-IPAddr=` 等日志句式里的登录名 | `operator` / `***` |
| 日报页脚的单位署名（`©` 行）、带「电话 / 手机 / Tel」上下文的号码 | `© 夜巡 演示环境 · 脱敏数据` / `***` |
| 本机路径、`*_path` / `*_dir` 字段 | 删除或 `<path>` |
| 接口描述、清单备注 | 置空 |
| SSH 字段（`username` `ssh_key` `auth_method` `ssh_port`） | 删除 |

测量值、状态、风险、日期、型号与软件版本保持原样：Demo 展示的是真实结果，只是去掉了身份信息。
化名表用每次随机的盐生成，**不落盘**，无法反推。

脚本写完后会重建演示数据根自己的驾驶舱索引，再逐字节扫描输出里的所有原始主机名、站点、IP、MAC、
序列号、账号与本机路径，任何落在演示网段之外的 IPv4，日志句式里残留的登录名、单位署名与联系电话。**扫描干净才写 `DEMO_MANIFEST.json`。**

| 退出码 | 含义 |
| --- | --- |
| 0 | 写出并通过泄漏扫描 |
| 2 | 参数错误（路径不安全、`--out` 非空、缺清单） |
| 3 | 有原始标识残留；输出已清空，不可发布 |

发布前请人工抽查一次：打开输出里的 `docs/device-inventory.json` 和任一天的 `reports/<日>/analysis.json`。

## 第二步：准备云端程序包

云端**不需要整个仓库**。仓库里的 `docs/device-inventory.json` 是真实清单，不要带上云。只打包运行所需：

```text
git archive --format=tar -o aion-demo-app.tar HEAD src scripts/serve_cockpit_api.py scripts/demo_gate.py frontend/dist requirements.txt deploy/cloud-demo
```

现行部署（LAN-156 / LAN-158）：腾讯云 Ubuntu 24.04，nginx 1.24，Python 3.12。目录与账号：

| 路径 | 属主 / 权限 | 内容 |
| --- | --- | --- |
| `/opt/aion/releases/<时间戳>`，`/opt/aion/app` 软链 | root，只读 | 程序包解压目录；`app` 指向当前版本 |
| `/opt/aion/venv` | root | `python3 -m venv` + `pip install -r requirements.txt` |
| `/srv/aion-demo/<时间戳>`，`current` 软链 | `root:aion`，`o=` | 第一步的输出目录 |
| `/etc/aion-gate/gate.json` | `aion-gate`，`0600` | 门禁码 PBKDF2 散列 + 会话密钥 |
| `/var/lib/aion-gate/state.json` | `aion-gate`，`0700` 目录 | 失败记录、锁定地址 |

`aion`（驾驶舱）与 `aion-gate`（门禁）是两个无登录 shell 的系统账号；门禁账号读不到演示数据。
不要拷 `raw/` `backups/` `config/` `logs/`。

## 第三步：启动两个本机服务

模板在 `deploy/cloud-demo/`，装到 `/etc/systemd/system/` 后 `systemctl enable --now`：

| 单元 | 监听 | 说明 |
| --- | --- | --- |
| `aion-cockpit.service` | `127.0.0.1:8766` | `AION_DATA_ROOT=/srv/aion-demo/current`，只读驾驶舱 |
| `aion-gate.service` | `127.0.0.1:8767` | 门禁服务（`scripts/demo_gate.py serve`，默认 `--mode demo`），nginx `auth_request` 目标 |

两个单元都是 `ProtectSystem=strict`、无能力集、`IPAddressAllow=localhost`（不能主动外连）。
用环境变量指定数据根（**不要用 `--root`**：它会把数据根同时当作程序根，找不到 `frontend/dist`）。
驾驶舱启动时解析一次数据根（软链解析到具体批次），所以**切换 `current` 后必须重启 `aion-cockpit`**，发布脚本会自动重启。
日志里看到 `[ok] demo data root (sanitized, DEMO_MANIFEST.json)` 即识别为演示数据。

设置门禁码（交互输入两次；或 `--stdin` 读一行）。仓库与日志里都不出现明文码；重设码或 `revoke` 会让所有人重新输入：

```text
cd /opt/aion/app
sudo -u aion-gate /opt/aion/venv/bin/python scripts/demo_gate.py set-code
sudo -u aion-gate /opt/aion/venv/bin/python scripts/demo_gate.py revoke
```

## 第四步：nginx、HTTPS 与门禁

`deploy/cloud-demo/nginx-aion-demo.conf` → `/etc/nginx/sites-available/aion-demo`（删除 `default` 站点）。
每个页面、静态资源、`/api/*`、`/export/*` 先经 `auth_request /_gate/auth`：

- 未登录：页面 302 到 `/_gate/` 开屏页；`/api/*` `/export/*` 返回 401
- 只放行 `GET`；`/_gate/login` `/_gate/logout` 只放行 `POST`，登录接口每地址每分钟 6 次
- 安全头：CSP、`X-Frame-Options: DENY`、`nosniff`、`Referrer-Policy: no-referrer`、`X-Robots-Tag: noindex`
- 80 端口只做 ACME 校验与跳转 HTTPS；`server_tokens off`；本项目在 ufw 只用 22 / 80 / 443（同机其它项目的规则不是本项目的，不动）

门禁规则（`src/aion/demo/gate.py`）：

| 规则 | 行为 |
| --- | --- |
| 同一地址 24 小时内输错 2 次 | 锁定该地址，正确码也进不去；重启不解锁，只能手工解锁 |
| 全站 1 小时内累计输错 10 次 | 暂停所有新登录 1 小时；已登录的会话不受影响 |
| 输对 | 发 8 小时 HMAC 签名 Cookie（HttpOnly、Secure、SameSite=Strict） |
| fail2ban `aion-gate` 监狱 | 被锁地址再在防火墙层封 7 天，只封 80/443，SSH 不受影响 |

解锁与查看：

```text
sudo -u aion-gate /opt/aion/venv/bin/python scripts/demo_gate.py status
sudo -u aion-gate /opt/aion/venv/bin/python scripts/demo_gate.py unlock --ip 203.0.113.7
sudo fail2ban-client set aion-gate unbanip 203.0.113.7
```

HTTPS：没有域名时用 Let's Encrypt IP 证书（短期证书，约 6 天，certbot snap 自动续期，
`certbot-reload-nginx.sh` 放到 `/etc/letsencrypt/renewal-hooks/deploy/`）：

```text
sudo snap install --classic certbot
sudo certbot certonly --webroot -w /var/www/acme --cert-name aion-demo --ip-address <公网IP> --preferred-profile shortlived
```

nginx 1.24 用 `listen 443 ssl http2`；1.25.1 以后改为 `listen 443 ssl` + `http2 on;`。

挂在子路径（例如 `https://example.com/aion/`）时，在开发机用 `AION_BASE` 单独构建一份前端，替换云端包里的
`frontend/dist`（仓库里提交的 dist 保持 `/`），并把 nginx 的 `location` 与门禁跳转改为带前缀：

```text
cd frontend
npm ci
AION_BASE=/aion/ npm run build
```

## 更新演示数据（发布脚本，LAN-158）

在开发机（macOS / Linux，需要支持 ControlMaster 的 OpenSSH；`ssh aiom`、`ssh cloud` 已配好）的仓库根执行：

```text
python scripts/publish_demo.py --dry-run          # 只打印计划，不连任何主机
python scripts/publish_demo.py                    # 只换数据
python scripts/publish_demo.py --with-app         # 数据 + 当前 HEAD 的程序包
```

`--with-app` 要求工作区干净、HEAD 已在 `origin/main` 上，程序包按第二步的文件清单 `git archive`。
`--migrate-app-dir` 只用一次：把旧的普通目录 `/opt/aion/app` 改名留作回退，再改成 `releases/` 软链。
02:30–04:30 日批窗口内拒绝执行（`--force-window` 可越过）。

脚本按顺序：aiom 生成（带 `--rerender-reports`；泄漏即停）→ 只取回脱敏输出并删掉 aiom 临时目录 →
本机用仓库 `docs/device-inventory.json` 独立复检（主机名、管理地址、站点、账号、密钥名、备注逐字节搜索，命中必须为 0；
型号、厂商、角色、标签按设计保留，不搜）→ 云端预检（记录 `gate.json` 的 sha256，不读内容）→ 上传、解压到新时间戳目录 →
原子切换软链（`ln -sfn` 临时名 + `mv -T`），`aion-demo` 站点与两个 systemd 单元和模板不同才替换（先备份，`nginx -t` 不过就恢复）
→ 重启服务 → 自检 → 列出并删除旧程序目录、旧数据批次和本次备份，只留当前版本。

自检：本机 `/api/days` 的 `dataset.mode=demo` 且 `last_day` 是新批次最后一天；`/_gate/` 200 且含「演示环境 · 脱敏数据」和「夜巡」；
公网未登录 `/api/days` 401；响应头 CSP 只出现一次；`127.0.0.1:8766/` 的 `index.html` 与包内一致；`gate.json` 哈希不变。
任一项失败：软链、单元、站点全部切回原版本，**不删任何东西**，退出码 4。

| 退出码 | 含义 |
| --- | --- |
| 0 | 已发布，自检通过，旧版本已删除 |
| 2 | 参数错误或前置条件不满足（日批窗口、工作区不干净、HEAD 不在 `origin/main`、`/opt/aion/app` 仍是普通目录却没加 `--migrate-app-dir`） |
| 3 | 泄漏：aiom 扫描或本机复检命中，什么都没发布 |
| 4 | 远端失败；切换之后失败会自动回滚 |

云端 22 端口是 ufw `LIMIT`（30 秒内 6 次新连接即拒绝）：脚本对每台主机只建一条控制连接，所有 `ssh` / `scp` 复用它。
`requirements.txt` 有变化时才 `pip install`（回滚不会撤销 venv 里新装的包）。

## 健康检查（LAN-158）

`deploy/cloud-demo/aion-healthcheck.{service,timer,sh}`：每天 09:00（错过则开机补跑）以无登录 shell 的系统账号 `aion-hc` 运行
（不用 `DynamicUser`：动态账号连不上系统 D-Bus，`systemctl is-active` 查不到状态），
只查本项目：`aion-cockpit`、`aion-gate`、nginx、fail2ban 为 active；443 上的证书剩余不足 3 天告警（`AION_HC_CERT_DAYS`）；
`/_gate/` 200；未登录 `/api/days` 401。结果只写 journald，告警行为 err 级别并让单元失败（告警渠道待负责人决定）。
证书约 6.7 天有效，certbot 每 4 天左右在剩约 2.7 天时续期，所以 09:00 的检查正常时最少看到约 3.2 天；低于 3 天即说明续期没跑。
脚本随程序包发布（`/opt/aion/app/deploy/cloud-demo/`），账号与单元需要装一次：

```text
sudo useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin aion-hc
sudo install -m 0644 /opt/aion/app/deploy/cloud-demo/aion-healthcheck.service /opt/aion/app/deploy/cloud-demo/aion-healthcheck.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now aion-healthcheck.timer
sudo systemctl start aion-healthcheck.service; journalctl -u aion-healthcheck.service -n 20
systemctl list-timers aion-healthcheck.timer
```

## 上线记录

- 2026-12-04（LAN-158）：`:443` 换为 `e4b7b19` + 批次 `20261204-150532`（2026-11-04 → 2026-12-04，22 台）；`:8443` v3 整套下线（服务、站点、ufw、fail2ban、目录，安全组 8443 已关）；`aion-healthcheck.timer` 已装并验证（停 `aion-cockpit` 能告警）。
- 2026-12-04（LAN-169，PR #148 / #149）：`:443` 换为 `ac1fb28` + 批次 `20261204-163617`（2026-11-04 → 2026-12-04，22 台）；`aion-demo` 站点随 `cc4d738` 同步（加 `X-Aion-Gate`）；aiom 同步到 `ac1fb28` 并重跑 `setup_aion_web.ps1`；负责人登录确认日历与退出登录。
- 2026-12-04（LAN-170，PR #151 / #152）：`:443` 换为 `9f8fa18` + 批次 `20261204-210552`（30 天，22 台）；`05 配置备份` 只显示状态，0 个可下载格，`/export/backup/...` 返回 404 `backup_download_disabled`，批次内无 `.cfg`；`aion-demo` 站点未变。aiom 同步到 `9f8fa18` 并重跑 `setup_aion_web.ps1`（`aionweb` 对 `backups/` 只读，`raw/` 不变，`gate.json` sha256 不变）。
- 2026-12-04（LAN-170 #153 + LAN-171，PR #154 / #155）：`:443` 换为 `1e486ee` + 批次 `20261204-222445`；新门禁页（方向 A 巡轨、按时钟时相、零脚本，16KB）自检通过，`gate.json` sha256 不变。aiom 同步到 `1e486ee` 并重跑 `setup_aion_web.ps1`（新 503 页先在 aiom 上 `nginx -t` 通过）。当晚 ZeroTier 到 aiom 不通，经 gw 跳到办公网地址 `172.16.18.246`（主机密钥按 `10.111.106.192` 严格校验），发布用 `--aiom-host` 指向这个别名。
- 2026-12-05（LAN-174，PR #166）：`:443` 换为 `8d3e208` + 批次 `20261205-204151`（30 天，截至 2026-12-05）；前端 `react-router` 7.18.7，`index.html` 与包内一致，`gate.json` sha256 不变，`aion-demo` 站点未变。aiom 由 `e37b969` 同步到 `8d3e208`（含 LAN-173 采集改动，负责人选 A：以 12-06 日批为检查）并重跑 `setup_aion_web.ps1`，`index.html` 与仓库同一 blob，`/_gate/` 200、未登录 `/api/days` 401。ZeroTier 仍不通，同样经 gw 跳到 `172.16.18.246`（临时别名用完即删）。

## 怎样才算成功

- 首页、驾驶舱各页顶部能看到「DEMO · 脱敏现场数据 · 截至 …」
- `GET /api/days` 返回 `"dataset": {"mode": "demo", ...}`
- 在输出目录里搜索任一真实主机名、站点代号、管理网段、登录账号、单位名称，结果为空
- 未输入门禁码时，任何页面、`/api/*`、`/export/*` 都拿不到数据；同一地址第 2 次输错后被锁定
- 「登记表」按钮显示为演示环境不发布；「日报」可下载且内容已脱敏
- 手机、平板、2K / 4K 显示器打开正常（布局规则见 `frontend/src/styles/responsive.css`）

## 禁止

- 禁止把未经 `build_demo_dataset.py` 处理的 `data/` `reports/` 发布到云端
- 禁止把仓库里的 `docs/device-inventory.json`、`config/`、SSH 私钥放到云端
- 禁止在云端执行采集、日批或任何连接现场设备的脚本
- 禁止把服务改为监听 `0.0.0.0`；对外一律经反向代理与门禁
- 禁止把门禁码明文写进仓库、文档、工单或服务器上的文件
- 禁止把演示目录写回采集机的数据根
- 同一台云服务器上还有不属于本项目的站点与服务（另一个 nginx 站点、其它本机端口及其 ufw 规则）：一律不碰；
  nginx 是共用的，每次 reload 前必须 `nginx -t`，失败就恢复，不 reload
- 禁止绕过 `publish_demo.py` 手工替换云端目录；不再保留并行预览实例（LAN-160 的 `:8443` 已于 LAN-158 下线）
