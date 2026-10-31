# 云端脱敏演示部署（LAN-155）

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
| 清单账号、日志里 `user=` 一类账号 | `operator` / `***` |
| 本机路径、`*_path` / `*_dir` 字段 | 删除或 `<path>` |
| 接口描述、清单备注 | 置空 |
| SSH 字段（`username` `ssh_key` `auth_method` `ssh_port`） | 删除 |

测量值、状态、风险、日期、型号与软件版本保持原样：Demo 展示的是真实结果，只是去掉了身份信息。
化名表用每次随机的盐生成，**不落盘**，无法反推。

脚本写完后会重建演示数据根自己的驾驶舱索引，再逐字节扫描输出里的所有原始主机名、站点、IP、MAC、
序列号、账号与本机路径，以及任何落在演示网段之外的 IPv4。**扫描干净才写 `DEMO_MANIFEST.json`。**

| 退出码 | 含义 |
| --- | --- |
| 0 | 写出并通过泄漏扫描 |
| 2 | 参数错误（路径不安全、`--out` 非空、缺清单） |
| 3 | 有原始标识残留；输出已清空，不可发布 |

发布前请人工抽查一次：打开输出里的 `docs/device-inventory.json` 和任一天的 `reports/<日>/analysis.json`。

## 第二步：准备云端程序包

云端**不需要整个仓库**。仓库里的 `docs/device-inventory.json` 是真实清单，不要带上云。只打包运行所需：

```text
git archive --format=zip -o aion-demo-app.zip HEAD src scripts/serve_cockpit_api.py frontend/dist requirements.txt
```

云服务器（Linux 或 Windows，Python 3.11+）：

```text
unzip aion-demo-app.zip -d /opt/aion
cd /opt/aion
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

把第一步的输出目录整个拷到服务器，例如 `/srv/aion-demo`。不要拷 `raw/` `backups/` `config/` `logs/`。

## 第三步：启动

用环境变量指定数据根（**不要用 `--root`**：它会把数据根同时当作程序根，找不到 `frontend/dist`）：

```text
AION_DATA_ROOT=/srv/aion-demo .venv/bin/python scripts/serve_cockpit_api.py --port 8766
```

看到 `[ok] demo data root (sanitized, DEMO_MANIFEST.json)` 即识别为演示数据。服务仍只绑 `127.0.0.1`，
没有 `--host`。用 systemd / NSSM 等进程管理器守护该命令即可。

## 第四步：反向代理对外

由 nginx / Caddy 终止 HTTPS 并转发到本机端口，只放行 `GET`：

```text
location / {
    limit_except GET { deny all; }
    proxy_pass http://127.0.0.1:8766;
}
```

挂在子路径（例如 `https://example.com/aion/`）时，在开发机用 `AION_BASE` 单独构建一份前端，替换云端包里的
`frontend/dist`（仓库里提交的 dist 保持 `/`）：

```text
cd frontend
npm ci
AION_BASE=/aion/ npm run build
```

```text
location /aion/ {
    limit_except GET { deny all; }
    proxy_pass http://127.0.0.1:8766/;
}
```

页面链接、接口与导出都会带上 `/aion/` 前缀；刷新任意深链接可用。

## 更新演示数据

在采集机重新执行第一步，生成到新目录，校验通过后整体替换云端目录。服务按请求读取文件，不必重启。
不要在云端跑 `rebuild_cockpit_index.py` 以外的任何脚本；演示目录里的索引已由第一步生成。

## 怎样才算成功

- 首页、驾驶舱各页顶部能看到「DEMO · 脱敏现场数据 · 截至 …」
- `GET /api/days` 返回 `"dataset": {"mode": "demo", ...}`
- 在输出目录里搜索任一真实主机名、站点代号、管理网段，结果为空
- 「登记表」按钮显示为演示环境不发布；「日报」可下载且内容已脱敏
- 手机、平板、2K / 4K 显示器打开正常（布局规则见 `frontend/src/styles/responsive.css`）

## 禁止

- 禁止把未经 `build_demo_dataset.py` 处理的 `data/` `reports/` 发布到云端
- 禁止把仓库里的 `docs/device-inventory.json`、`config/`、SSH 私钥放到云端
- 禁止在云端执行采集、日批或任何连接现场设备的脚本
- 禁止把服务改为监听 `0.0.0.0`；对外一律经反向代理
- 禁止把演示目录写回采集机的数据根
