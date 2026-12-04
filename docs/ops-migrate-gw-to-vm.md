# 采集机换机：gw → aiom（2026-11）

这是这一次换机的手册：机器、闸门、顺序、验收、切换与回退。  
通用换机规则仍以 `docs/ops-windows-migrate.md` 为准，本文不重复，只记这一次的事实与 owner 决定。

## 机器

| 项 | gw（旧，生产中） | aiom（新） |
| --- | --- | --- |
| 系统 | Windows 11 | Windows Server 2022 21H2，VMware 虚拟机 |
| SSH 别名 | `ssh gw` | `ssh aiom`（ZeroTier + 密钥，口令登录已关，默认 shell 为 pwsh 7） |
| 程序根 | `D:\ai-om-platform`（未拆布局） | `C:\ai-om-platform`（未拆布局，同 gw） |
| 办公网地址 | — | `172.16.18.246`（设备侧 ACL 要放行的源地址） |
| 日批 | 2026-11-24 起**停用**（留作回退） | 2026-11-24 起启用，是唯一真源 |
| 驾驶舱 | 本机手动启动 `127.0.0.1:8766` | `https://172.16.18.246/`，门禁码后进入，见「驾驶舱」 |

aiom 的系统准备记录（加固前配置备份、安装包、安装日志、私有 CA）在 `C:\ProgramData\aiom-setup\`，仅管理员与 SYSTEM 可读。  
部署模板在仓库 `deploy/aiom/`。

## 账户（owner 决定，2026-11-20）

| 账户 | 用途 | 权限 |
| --- | --- | --- |
| `Administrator` | 运维登录（SSH 密钥 / RDP 6688） | 管理员 |
| `aiomsvc` | 四个日批 | 非管理员；只能被任务计划调起（拒绝本地、RDP、网络登录）；只对运行时目录可写；`raw/` 只有它与管理员可读，`backups/` 另给 `aionweb` 只读 |
| `aionweb` | 驾驶舱 Web（nginx、门禁、只读 API） | 非管理员；同上拒绝登录；对程序根、`data/`、`reports/` 只读；`backups/` 只读（LAN-170，供驾驶舱经门禁原样下载单个 `.cfg`）；读不到 `raw/` 与 `aiomsvc` 的 `~/.ssh` |

任务登录方式为 **Password（不论用户是否登录都运行）**，不是 Interactive：服务器无人登录，补丁重启后 Interactive 任务就不跑了。  
本机替其他本地账户注册 S4U 任务会被拒绝（`E_ACCESSDENIED`），所以用存储口令：注册脚本每次生成随机口令，只交给任务计划程序，不显示、不落盘。  
重新注册一律跑脚本（它会同时重注册该账户的全部任务），不要在任务计划程序界面里单独改某个任务。

- 账户与目录权限：`deploy/aiom/setup_aiomsvc.ps1`（程序根、开发副本对 Users 只读，C 盘根默认的「任意用户可新建文件」已去掉）
- 日批：`deploy/aiom/register_aiom_tasks.ps1`（每次都重注册四个任务并保留启停状态；`-Test` 加跑临时数据根试跑；`-Enable` 仅切换时用；`-Disable` 回退用）
- Web：`deploy/aiom/setup_aion_web.ps1`

## 采集闸门

切换前 aiom 不得采集。两道闸相互独立，任一道都能挡住日批：

1. 四个 `AI-OM-*` 任务处于 **Disabled**。
2. inventory `ssh_key` 指向的只读账号私钥 **不在** `C:\Users\aiomsvc\.ssh\`。

解除任一道闸都等于切换，必须 owner 明确批准，按「阶段 C」走。切换前禁止在 aiom 手跑 `collect.py`（任何参数），gw 仍是唯一真源。

## 驾驶舱（owner 决定，2026-11-20）

aiom 上驾驶舱作为常驻服务，地址 `https://172.16.18.246/`（不带端口；`http://` 自动跳转）：

```text
浏览器 → nginx :80/:443（aionweb）→ 门禁 demo_gate.py 127.0.0.1:8767 → serve_cockpit_api.py 127.0.0.1:8766
```

- 三个开机任务 `AION-web-nginx` / `AION-web-gate` / `AION-web-cockpit`，崩溃后每分钟重启。不是日批，不进 `AI-OM-*`。
- 两个 Python 服务仍只绑 `127.0.0.1`；对外只有 nginx，防火墙只放 ZeroTier 网段与 `172.16.0.0/12`。
- 门禁与云端演示是同一套代码（`src/aion/demo/gate.py`）：同一地址输错 2 次即锁定；`AION-web-gate` 显式传入 `--mode prod` 显示夜巡内网生产门禁页（云端默认 `demo`）。配置与状态在 `C:\ProgramData\aion-gate\`。
- 配置备份下载（LAN-170，`/export/backup/<日>/<设备id>.cfg`）：`AION-web-cockpit` 是计划任务直接起 `python.exe`，它写到 stderr 的 `backup-download …` 行不落盘；aiom 上的下载记录以 nginx `C:\aion-web\nginx\logs\access.log` 为准（时间、来源地址、带日期与设备 id 的请求路径、状态码）；stderr 行里的 `ip` 来自 `X-Real-IP`，只作参考。已知边界：8766 不鉴权，本机账户可绕过门禁直连下载；aiom 上只有 Administrator、`aiomsvc`（本就能读 `backups/`）与 `aionweb`，两个服务账户拒绝交互 / RDP / 网络登录，不要再加可登录账户。
- 未设门禁码时门禁服务起不来，页面返回 503「夜巡暂不可用」访客提示页，`/api/*` 返回 503 JSON，即默认拒绝；首次部署设置门禁码见下文命令。
- 访问端导入 CA 时要选「登录」或「系统」钥匙串；选 iCloud 会报 `-25294`（找不到钥匙串）。
- 证书：本机私有 CA（`C:\ProgramData\aiom-setup\ca\`，名称约束只允许本机 IP 与主机名）签发的服务器证书，825 天。到期前跑 `setup_aion_web.ps1 -RenewCert`。
- 访问端信任一次 CA：把 `C:\aion-web\aion-local-ca.crt` 导入本机信任（macOS：钥匙串 → 系统 → 始终信任）。

门禁码只由 owner 设置，不写进仓库、工单或文件。在 aiom 上以管理员运行（交互输入两次），然后启动门禁任务：

```powershell
C:\ai-om-platform\.venv\Scripts\python.exe C:\ai-om-platform\scripts\demo_gate.py --config C:\ProgramData\aion-gate\gate.json --state C:\ProgramData\aion-gate\state.json set-code
Start-ScheduledTask -TaskName AION-web-gate
```

同一组 `--config/--state` 参数配 `status`、`unlock --ip <地址>`、`revoke` 使用。

升级驾驶舱（LAN-158；避开 02:30–04:30，不动 `AI-OM-*` 任务和门禁码）：

1. 开发机：`git pull` 合并后的 `main`，再 `git push aiom main`；确认 aiom 上 `git -C C:\ai-om-platform rev-parse HEAD` 等于 `origin/main`、工作区干净。
2. 本区间改过 `requirements.txt` 才在 aiom 上 `.venv\Scripts\python.exe -m pip install -r requirements.txt`；改过 `src/aion/cockpit/` 才 `rebuild_cockpit_index.py --all-days`。
3. aiom 上以管理员用 Windows PowerShell 5.1 重跑（不带 `-RenewCert`；换新模板、换 `aionweb` 随机密码、重注册并重启三个任务，不碰 `C:\ProgramData\aion-gate\`）：

   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\ai-om-platform\deploy\aiom\setup_aion_web.ps1
   ```

4. 验证：三个任务 Running，`AION-web-gate` 参数含 `--mode prod`；8766 / 8767 只绑 `127.0.0.1`；`gate.json` sha256 不变；
   `https://127.0.0.1/_gate/` 200 且是「内网生产环境 · 请输入门禁码」，未登录 `/api/days` 401；
   `http://127.0.0.1:8766/` 的 `index.html` 与仓库 `frontend/dist/index.html` 是同一 blob（aiom `core.autocrlf=true`，按 `git hash-object` 比，不按文件哈希）。
5. owner 用原门禁码登录 `https://172.16.18.246/` 确认。

## 代码更新与开发

aiom 上**没有任何 GitHub 凭据**（个人账号密钥已删除，`gh` 未登录，git 无提交身份）。提交、推送、PR 只在开发机做。  
aiom 的代码由开发机直接推送（两个仓库都设了 `receive.denyCurrentBranch=updateInstead`，工作区有改动时推送会被拒绝）：

| 开发机远程 | 目标 | 用途 |
| --- | --- | --- |
| `aiom` | `aiom:C:/ai-om-platform` | 生产程序根：只推已合并的 `main` |
| `aiom-dev` | `aiom:C:/dev/ai-om-platform` | 开发副本（自带 `.venv`）：推分支跑 Windows 专属测试，或 IDE Remote-SSH 打开 |

两个远程都要设 `uploadpack = git upload-pack`、`receivepack = git receive-pack`（Windows 端 git 的子命令不在 PATH）。  
生产更新：开发机 `git pull` 合并后的 `main`，再 `git push aiom main`。不要在 `C:\ai-om-platform` 里直接改代码或做开发。

## 阶段 A：备机就位（2026-11-20 完成）

- 系统：补丁更新到 2026-11 累积更新，防火墙入站默认拒绝、管理端口与 ICMP echo 只放可信网段，账户锁定与审计策略，关 SMB1 / LLMNR / NetBIOS / TLS 1.0–1.1。
- 组件：Python 3.11.9（全用户）、Git 2.56、PowerShell 7.6、OpenSSH 10.4（MSI；系统自带的 OpenSSH.Server 可选功能已移除，见踩坑）、nginx 1.30.7（官方包，PGP 签名已核）。
- 程序：`main` 克隆到程序根；`.venv` 用 Python 3.11.9 建，`requirements.txt` 与开发工具版本同 gw。
- `config/settings.yaml`：按 `config/settings.example.yaml` 现写（gw 那份取值与 example 相同，没抄）。
- 运行时目录：`raw/ data/ reports/ backups/ logs/` 从 gw 流式拷贝，不含 `data/cockpit.sqlite` 与 `temp/`。
- `C:\Users\aiomsvc\.ssh\known_hosts`：只预置 22 台设备的公钥行（取自 gw，覆盖全部 inventory）；校验不关，见 `docs/ops-ssh-hostkeys.md`。
- gw 上 3 个旧 stash 导成补丁，放在 aiom `C:\aiom-migration\gw-stash\`，不入库。
- 驾驶舱索引：`rebuild_cockpit_index.py --all-days` 重建。

## 阶段 A 验收

| 检查 | 方法 | 结果 |
| --- | --- | --- |
| 数据完整 | 两端对 5 个目录逐文件 sha256，比对清单 | 56,884 个文件一致 |
| 测试 | `pytest tests` / `pyright src scripts tests` / `lint_markdown.py` | 全部通过，pyright 0 errors |
| 日报一致 | 临时数据根（`AION_DATA_ROOT`）复算 11-18 至 11-20，比对 gw 产出的 `analysis.json` | 只差 `generated_at` |
| 登记表一致 | 同上，逐格比对 `registration.xlsx` | 只差表头生成时间 |
| 包装脚本 | `register_aiom_tasks.ps1 -Test`：以 `aiomsvc` 跑 report / registration 包装脚本，数据根指向临时目录 | 退出码 0，正式目录未改 |
| 驾驶舱 | 开发机经 `https://172.16.18.246/`：未登录跳门禁、`/api/*` 401；临时码登录后 `/`、`/api/days`、静态资源 200 | 通过；测试码已删除 |

basic / standard 包装脚本**没有**在 aiom 上跑过（无设备访问，也不应采集），留到切换后首轮验证。

## 阶段 B：切换前追平数据

gw 每天还在出新数据。需要 aiom 追上时，在开发机执行（避开 02:30–04:30 日批窗口），全量拷一次约 1–2 分钟：

```bash
ssh gw 'tar -cf - -C D:/ai-om-platform --exclude "data/cockpit.sqlite*" raw data reports backups logs' | ssh aiom 'tar -xf - -C C:/ai-om-platform'
```

然后在 aiom 程序根跑 `rebuild_cockpit_index.py --all-days`。闸门关闭期间 aiom 不产生运行时数据，被 gw 覆盖是预期行为。

## 阶段 C：切换（需 owner 批准）

2026-11-24 已按下列步骤执行，记录见本节末「执行记录」。

前置条件：网络侧已放行 `172.16.18.246` 到 22 台设备的 TCP 22；选在当天四个日批都已结束之后的白天。

1. gw：确认当天四个任务 `LastTaskResult=0`，然后 `Disable-ScheduledTask` 四个 `AI-OM-*`（不删，留作回退）。
2. 开发机：按阶段 B 做最后一次全量同步，并重新比对 sha256 清单；aiom 跑 `--all-days`。
3. aiom：把私钥放到 `C:\Users\aiomsvc\.ssh\`，权限只留 `aiomsvc`、SYSTEM、Administrators。
4. aiom：只做端口连通检查（`Test-NetConnection <管理地址> -Port 22`），不登录、不采集。主机密钥在首轮日批由预置的 `known_hosts` 校验，不一致即失败。
5. aiom：`register_aiom_tasks.ps1 -Enable`。
6. 次日：四个任务 `LastTaskResult=0`；`summary_basic.json` / `summary_standard.json` 设备数对；日报、登记表、驾驶舱当天正常。

回退：aiom 跑 `register_aiom_tasks.ps1 -Disable` 并移走私钥，gw 重新启用四个任务。  
**同一天只能有一台在跑日批**，两台同时采集会重复登录设备，数据也分叉。

执行记录（2026-11-24，owner 批准）：

| 步骤 | 结果 |
| --- | --- |
| 网络放行 | aiom → 22 台：TCP 22、握手、主机密钥比对全部通过 |
| 1 gw 停用 | 当天四个任务 `LastTaskResult=0` 后停用 |
| 2 同步 | 全量同步后 59,648 个文件 sha256 一致；`--all-days` 重建 103 天；空 DACL 文件 0 |
| 3 私钥 | `nmclaw_rsa` / `nmclaw_ecdsa` 由 gw 管道直传（不落开发机），哈希一致，权限只留 `aiomsvc`、SYSTEM、Administrators |
| 4 检查 | 除端口外加做一次仅认证检查（认证后即断开，不开 shell、不执行命令）：22/22 认证成功，known_hosts 未改 |
| 5 启用 | `register_aiom_tasks.ps1 -Enable`：四个任务 Ready，首轮 11-25 02:30 |
| 6 次日验收 | 11-25：四个任务均为 0；basic / standard 22/22；日报、登记表已生成。owner 定 11-28 进入阶段 D |

## 阶段 D：gw 下线

- aiom 首轮日批验收通过，并连续观察至少 3 天后再动 gw。
- 先把 gw 整个程序根（含 `temp/`、`资料库/`）归档到别处，校验后再清机。
- 设备私钥：开发机 `~/.ssh/keys/` 已有同一份（2026-11-25 核对文件哈希与 aiom 一致，覆盖 inventory 全部 22 台），删 gw 上的私钥前不必再另备。
- gw 是办公机，只清 AI-OM 相关内容（程序根、四个 `AI-OM-*` 任务、上述密钥），其它软件不动。

## 待决

- Windows 激活：KMS 客户端尚未激活，owner 暂缓。
- 清理任务（`docs/ops-windows-cleanup-schedule.md`）：gw 也没有注册，aiom 维持一致，不注册。

## 踩坑

- Server 2022 自带的 OpenSSH.Server 可选功能与 MSI 版共用服务名 `sshd`。累积更新重启时，可选功能从 Staged 转为 Installed，把 MSI 版的服务冲掉，22 端口失联。处置：移除该可选功能，只保留 MSI 版。
- OpenSSH 10.x 已不认 `GSSAPIAuthentication`，旧配置会让 sshd 一直停在启动中。升级 OpenSSH 前先跑 `sshd -t`。
- 通过 SSH（网络登录）调用 Windows Update 的 COM 接口会失败，要放进 SYSTEM 计划任务里跑。
- sshd 默认 shell 为 cmd 时，git over SSH 传来的 `'C:/…'` 单引号原样保留，仓库找不到；默认 shell 已改为 pwsh。cmd 下长命令也会超长。
- 替其他本地账户注册 S4U 任务被拒（管理员与 SYSTEM 都一样），改用 Password 登录类型。
- `icacls <目录> /inheritance:r /grant:r ...(OI)(CI)... /T` 会让目录下的**文件**变成空 DACL（谁都读不了）。只保护目录本身，再对子项 `icacls <目录>\* /reset /T`。
- 从 aiom 到设备 ping 通而 TCP 22 超时：是设备侧 SSH 放行（vty / 管理口 ACL、中间防火墙）没包含 `172.16.18.246`，不是 VM 问题。
- Windows PowerShell 5.1 往原生程序的 stdin 写 UTF-8 时会带 BOM（`$OutputEncoding`）。给 `demo_gate.py set-code --stdin` 喂码要用无 BOM 文件，或直接交互输入。
- aiom 上的代理 TUN 对 `github.com` 返回 fake-ip，ssh 检查主机 IP 时会卡住（现已不在 aiom 上访问 GitHub）。
- 复算对比要用 `AION_DATA_ROOT` 指向临时目录。`--root` 会把那个目录同时当程序根，读不到 `docs/device-inventory.json`，角色列为空。临时目录还要带上 `backups/` 和前几天的 `reports/`，否则配置变更与环比对不上。
