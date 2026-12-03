# 云端脱敏演示部署（LAN-155 / LAN-156）

把驾驶舱放到云服务器上，作为项目 Demo 对外展示。数据来自现场真实巡检，经脱敏后发布。  
**这是展示环境，不是生产部署**：不采集、不连现场网络、不放 SSH 凭据、不跑日批。采集机的日常流程
（`docs/ops-windows-cockpit.md`）不变。

本地与云端共用同一套前端、同一个 `serve_cockpit_api.py` 和同一套 API；区别只在数据根里有没有
`DEMO_MANIFEST.json`。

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

## 第一步：在采集机生成脱敏数据

在仓库根（采集机或任一能读到数据根的 Windows）：

```text
python scripts/build_demo_dataset.py --out D:\aion-demo --days 30
```

- `--days N`：最近 N 个日期目录（默认 30）；`--all-days`：全部。`--source` 默认是解析后的数据根。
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

现行部署（LAN-156）：腾讯云 Ubuntu 24.04，nginx 1.24，Python 3.12。目录与账号：

| 路径 | 属主 / 权限 | 内容 |
| --- | --- | --- |
| `/opt/aion/app` | root，只读 | 程序包解压目录 |
| `/opt/aion/venv` | root | `python3 -m venv` + `pip install -r requirements.txt` |
| `/srv/aion-demo/<批次>`，`current` 软链 | `root:aion`，`o=` | 第一步的输出目录 |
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
- 80 端口只做 ACME 校验与跳转 HTTPS；`server_tokens off`；ufw 只开 22 / 80 / 443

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

## 并行预览实例（LAN-160）

新版前端先以独立端口并行上线，与现存 `:443` 演示共存，确认后再决定是否替换：

| 项 | `:443` 现存演示 | `:8443` v3 预览 |
| --- | --- | --- |
| 程序包 | `/opt/aion/app` | `/opt/aion/app-v3`（同样方式打包） |
| 驾驶舱服务 | `aion-cockpit.service` → `127.0.0.1:8766` | `aion-cockpit-v3.service` → `127.0.0.1:8768` |
| 数据根 | `/srv/aion-demo/current` | `/srv/aion-demo-v3/current`（同一批脱敏数据的副本，索引用 v3 程序重建） |
| nginx | `nginx-aion-demo.conf` | `nginx-aion-demo-v3.conf`（依赖前者定义的限流区，同一证书） |
| 门禁 | `aion-gate.service` `:8767` | **同一个**门禁服务：同一门禁码、同一锁定状态 |

开放端口：`ufw allow 8443/tcp`，云安全组同样放行；fail2ban `aion-gate` 监狱的 `port` 含 `8443`。
Cookie 按主机名生效，在任一端口登录后另一端口同样有效。替换或下线时删除 v3 的站点、单元与目录即可，
不影响 `:443`。

## 更新演示数据

在采集机重新执行第一步，生成到新目录，校验通过后整体替换云端目录。服务按请求读取文件，不必重启。
不要在云端跑 `rebuild_cockpit_index.py` 以外的任何脚本；演示目录里的索引已由第一步生成。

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
