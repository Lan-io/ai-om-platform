# LAN-162 升维重构规格书：《AXION · 枢轴》现代专业级网络运维驾驶舱

**2026-12-02 部分作废**：品牌改为「夜巡」，新增 `/wall` 展示模式，字体改为 Noto Serif SC 子集 + IBM Plex Mono。凡与 `docs/designs/yexun-brand.md`、`docs/designs/yexun-wall.md`、`PRODUCT.md`（D6–D9）冲突之处，以后者为准。本文的实测问题清单（溢出、对比度、请求瀑布流、沉睡字段）仍作为工作台子票的输入。

> **文档定位**：`TASK-B0` 需求重审与架构升维提案（Spec-Driven Design Proposal · 经 EGM 三路独立盲审修正定稿）。在用户选定决策选项并明确回复批准前，**不修改现有业务源码，不覆盖 Linear `LAN-162` 原票**。
>
> **关联基线**：[PROJECT.md](../../PROJECT.md) · [PRODUCT.md](../../PRODUCT.md) · [DESIGN.md](../../DESIGN.md) · [AGENTS.md](../../AGENTS.md) · [PROGRESS.md](../../PROGRESS.md) · [docs/reporting.md](../reporting.md) · [docs/ops-windows-cockpit.md](../ops-windows-cockpit.md) · [docs/ops-cloud-demo.md](../ops-cloud-demo.md)

---

## 1. 现状全量摸底与双引擎独立诊断

### 1.1 既有架构与票据上下文

通过 Linear MCP 与代码核对确认：

- **LAN-155（PR #105，已合入）**：重建了 `/` 根路径只读驾驶舱与 `build_demo_dataset.py` 脱敏链路；固化了 `127.0.0.1:8766`、`GET`-only API、无 Node 运行时与 `frontend/dist/` 入库契约。
- **LAN-160（PR #118，已合入）**：引入了 v3 工业仪器排版、`AionCore`、`05 系统架构` SVG 蓝图、`useTip` Portal 修复及 `AionDisplay`（得意黑）+ `Oxanium` 字体。
- **LAN-162（Todo，阻塞 Phase 7 `LAN-75`–`LAN-78`）**：原票定位为品牌切换至 `AXION · 枢轴`、自研切角字体 `AxionDisplay-Subset.woff2`、纯暗色 `Graphite`、`gate.py` 双环境统一、`05 系统架构` 四阶因果泳道与全站 `100dvh` 零滚动改造。当前项目处于 **Phase 6**，Phase 7 本地模型尚未开工（`Architecture.tsx:65` 诚实标注 `NO MODEL AT RUNTIME`）。

### 1.2 Chrome DevTools MCP（Microsoft Edge `--isolated`）实测数据

基于本地 `serve_cockpit_api.py --port 8766`（挂载符合 `docs/device-inventory.json` 22 台机型结构与 29 天跨度的脱敏预览数据集，经 `aion.demo.sanitize` + `cockpit.sqlite` 重建）与空数据仓双状态实测：

| 路由 | 1920×1080 `scrollHeight` (比值) | 1440×900 `scrollHeight` (比值) | DOM 节点 | 实测核心硬伤 |
| :--- | :---: | :---: | :---: | :--- |
| `/` (`Gate`) | 1080px (`1.00×`) | — | 218 | 纯仪式性 `PLATE 00` 制图海报 + `520ms` 遮罩；与 `gate.py` 蓝底圆角卡片及 `/home` 构成“三步入口税”。 |
| `/home` (`Landing`) | 1371px (`1.27×`) | 1371px (`1.52×`) | 1242 | 底部 `04 PRESENT` 卡片（`29 天可回溯`）在 1080p 下被视口底边腰斩；`30D 健康率` 柱条全亮橙造成告警疲劳。 |
| `/deck` (`Overview`) | 3708px (`3.43×`) | 3936px (`4.37×`) | 2708 | `Daily Brief` + `5 KPI` + 冗余 `A3` 占据 80% 首屏；**处置建议 `C1` 被压在 `3313px`（第 3.1 屏）**；1440p 下 `信号 SIGNALS` 文本换行。 |
| `/deck/fleet` (`Fleet`) | 1350px (`1.25×`) | 1350px (`1.50×`) | 2224 | **1440×900 下 15 列表格横向溢出 `455px`（`scrollW=1617 / clientW=1162`）**，`PSU/FAN`、`告警/日志`、`NTP`、`配置`、`运行时长` 5 列直接消失且无提示。 |
| `/deck/risks` (`Risks`) | 1080px (`1.00×`) | 900px (`1.00×`) | 447 | `R0 风险构成` 为近单色灰阶 `color-mix` 条，无法辨识类别占比；缺少右侧详情检视区，下半屏大面积空黑。（注：`CODE_LABEL` 与后端风险码在 `tests/test_cockpit_code_labels.py` 已 100% 覆盖；真正缺口是 `error_in_sum`/`error_out_sum` 物理接口计数未上列表与总览。） |
| `/deck/timeline` | 1717px (`1.59×`) | — | 1870 | 6 张大图占满 1.5 屏，价值最高的 `设备 × 日期 状态矩阵` 被压在折叠线以下。 |
| `/deck/ops` | 3609px (`3.34×`) | — | 1501 | 单向垂直堆叠导致 `Gantt`、逐台明细与 `落盘存档` 横跨 3.3 屏。 |
| `/deck/arch` | 1212px (`1.12×`) | 1001px (`1.11×`) | 779 | 底部 `NodeDetail` 在 1080p 与 1440p 均被视口底边裁切。 |
| `/deck/device/dev-14` | 4837px (`4.48×`) | 4919px (`5.47×`) | 1728 | 首屏 85% 面积被 `01 身份铭牌` 和占满全宽的 `01.C` 装饰性条形码占据，**P1 风扇故障与温度/电源遥测被压出首屏**；`设备分88` 缺少空格。 |

**网络、控制台与 CSP 实测发现**：

1. **零外部请求与零 CSP 报错**：所有静态资源与 `.woff2` 字体均来自 `127.0.0.1:8766`，`nonLocalReqs: []`，`securitypolicyviolation` 为 0。
2. **首屏双倍请求瀑布流（Performance Bug）**：访问 `/home` 或 `/deck` 时，由于 `DeckProvider`（`frontend/src/state.tsx:51`）在 `/api/days` 返回前先用 `localToday()`（`2026-11-30`）初始化 `date`，页面先请求 `/api/fleet?date=2026-11-30` 与 `/api/timeline?date=2026-11-30&days=30`（共约 168 KB、97ms），拿到 `latest=2026-11-29` 后立刻再发一遍 `2026-11-29` 的全量请求（237 KB、145ms），浪费约 50% 首屏网络吞吐。
3. **空数据态表现**：当 repo `data/` 为空时，`/deck` 正常返回 200 并渲染 `NO DATA FOR THIS DAY`（`domCount: 197`，无报错）。

### 1.3 Impeccable 静态反模式扫描（Assessment B）与设计总监挑刺（Assessment A）

**Assessment B（`./.impeccable/run.sh detect frontend/src --json` 共 7 项发现）**：

1. `overused-font`（Warning ×2）：`tokens.css:2` & `tokens.css:9` 使用的 `Geist` 与 `Geist Mono` 被判定为 AI 生成界面高频套路字体。
2. `side-tab`（Warning ×1）：`pages.css:807` 的 `.delta-row, .change-row` 使用 `border-left: 2px solid var(--c)` 侧边色条。
3. `codex-grid-background`（Advisory ×4）：`components.css:178` 的 `.ruler`（水平刻度渐变背景）、`.gate-grid`（`gate.css:13`）、`.landing-grid`（`pages.css:11`）、`.l-core::before`（`v3.css:533`）使用了被 `detect` 标记的渐变线条/点阵背景（注：`arch.css` 的 SVG 蓝图画布网格属合法画布例外）。

**Assessment A（隔离设计总监评审，Nielsen 10 原则总分 `24 / 40`，认知负荷 `6 / 8` 项失败）**：

1. **旧版 LAN-162 的盲区 #1 — 全局 `100dvh; overflow: hidden` 教条陷阱**：强制 *所有页面* 在 `1080p` / `2K` / `4K` 下零滚动并嵌套内部滚动条，会直接破坏浏览器原生 `Ctrl+F` 搜索、`Space`/`PgDn` 键盘浏览以及 Windows 125%–200% 缩放可用性，在 `1440×900` 笔记本上把工作台压成互抢空间的微型滚动盒。**正确解**：常态采用“首屏高密分诊折叠区 + 自然文档流（绝不嵌套小滚动盒）”；若保留大屏值守，仅 `W` 键静态全屏视图（无冗余自动轮巡）。
2. **旧版 LAN-162 的盲区 #2 — 虚荣工程（`AxionDisplay-Subset.woff2` 自研切角中文字体）**：通过 `fontTools` 对中文子集做 45° 机械切角会带来高昂维护成本与动态设备名/业务词缺字回退（“半句切角体 + 半句微软雅黑”的视觉割裂）。品牌辨识度应由 **手绘几何 SVG 徽标 + 精简离线 SIL OFL 字体家族** 承担。
3. **旧版 LAN-162 的盲区 #3 — 缺失原地快检工作流**：`Fleet` 与 `Risks` 的筛选状态未进 URL `searchParams`，点击即整页跳走并丢失筛选与滚动位置；值班员排查 5 台异常设备需要跳转/返回 10 次。
4. **旧版 LAN-162 的盲区 #4 — 砍掉亮色主题却未修正暗色对比度**：`tokens.css` 暗色 `--ink-3`（`#7b7770`）对比度仅 ~4.17:1、`--ink-4`（`#4d4a45`）仅 ~2.19:1，在 `10.5px` 微型标签上违反 WCAG AA（`4.5:1`）。
5. **旧版 LAN-162 的盲区 #5 — 三步入口税与 `gate.py` 审美割裂**：`gate.py` 圆角蓝卡、`Gate.tsx` 制图海报、`Landing.tsx` 冗余首页与 `/deck` 重复展示信息。

---

## 2. 后端已有高价值数据资产盘点（零伪造扩展基础）

逐行审计 `src/aion/cockpit/deck.py`、`src/aion/cockpit/models.py` 与 `src/aion/cockpit/read_model.py` 后，确认以下 **8 项高价值只读字段已在 API 响应中下发，但前端尚未充分可视化**。以下同步给出每个字段的**空值、语义边界与缓存契约**（严禁把原始物理遥测伪造为 `P0–P3` 风险或自算扣分）：

| # | 后端 API 来源与字段路径 | 当前前端现状 | 升维可视化规则与空值/语义防御契约 |
| --- | :--- | :--- | :--- |
| 1 | `/api/fleet` → `card.temperature.headroom_ratio` & `hottest`（`.sensor/.current_c/.upper_c`） | 仅展示孤立 `max_c` | 当 `headroom_ratio !== null` 时渲染热裕度条：`>= 85%` 亮橙（`warning`），`75–84%` 琥珀（`medium`），`< 75%` 静默中性；`temperature.abnormal === true` 标红。**空值回退**：当设备传感器缺少 `upper_c` 时，`headroom_ratio` 与 `hottest` 均为 `null`，降级显示 `${max_c}°C (上限未标)` 或 `—`。 |
| 2 | `/api/fleet` → `card.interfaces.error_in_sum` & `error_out_sum` | 仅深藏于 `Device` 05 区；`fleet.ts` 用 `sum()` 把 `null` 归零 | **严禁编造 `P2` 或扣分**：仅以“原始物理链路遥测徽标”（如 `ERR 148`，琥珀提示）呈现 `UP` 端口隐性误码。**空值区分**：`interfaces === null` 或两项均为 `null` 显示 `—`；仅明确数值 `0` 显示静默 `0`；`fleet.ts` 汇总须统计“有效上报设备数”而非把 `null` 静默累加为 `0`。 |
| 3 | `/api/fleet` → `card.power.supplying` & `power.states` / `fans.states` | `Fleet` 仅显示 `present/count`，丢弃 `supplying` | 依据 `PROGRESS.md` §5（Huawei `NotSupply` 语义尚未最终拍板）：在列表/抽屉中性展示 `供电 ${supplying}/${present}`（缺值展示 `—`），仅当后端 `risk_engine` 发出 `env_power_fault` / `env_fan_fault` 时点亮 `P1` 故障色，避免把合法冗余冷备误报为故障。 |
| 4 | `/api/fleet` → `card.stack.type` & `card.stack.members` | 仅总览计数，未在列表行标识 | **严格前置守卫**：仅当 `(card.stack?.members ?? 0) > 1` 时渲染 `[${type ?? "STACK"}×${members}]` 结构徽标（与 `fleet.ts:88` 一致），杜绝单机 `stack.json`（`members: 0 \| 1`）误贴堆叠徽标。 |
| 5 | `/api/fleet` → `card.clock_unreliable` & `card.alarms.outcome === "unevaluated"` | 仅底部文字或悬停 `title` | 在异常队列、矩阵角标与抽屉顶部显式加注可键盘聚焦的语义警示徽章（`#9d82f2` 紫）。**无日报降级**：当 `fleet.analysis === null`（半天无日报）时，总览衍生风险计数/未评估 KPI 统一显示 `—`（禁止显示 `0`）。 |
| 6 | `/api/fleet` → `analysis.trend.continuing` | `Overview` `B2` 忽略 `continuing` 列表渲染 | 在 `Overview` 异常优先队列按 `(device_id, code)` 关联 `analysis.risks` 补充 `deduction` / `recommendation`；若 `continuing` 为多端口拆分行或未匹配到 `risks`，则仅展示 `consecutive_days` 连续天数徽章（如 `连续 30d`）与 `—` 扣分占位。 |
| 7 | `/api/fleet` → `analysis.trend.resources[].memory_delta` | `Overview` `B5` 仅展示 `cpu_delta` | 支持 `B5` 在 `[CPU Δ]` 与 `[MEM Δ]` 之间切换，捕捉内存慢涨趋势。 |
| 8 | `/api/timeline` → `matrix.devices[].cells[].device_score` & `status` | 仅在 `Timeline` 渲染色块 | **缓存严格命中契约**：`Fleet` 与 `Overview` 统一调用完全相同的 `api.timeline(date, 30)`（匹配 `client.ts` 的 URL 字符串 `Map` 缓存，实现真正的 **0 新增 HTTP 请求**），前端 `.slice(-14)` 截取最近 14 天。**空值回退**：当部分日/无日报日省略 `device_score`（`undefined`）时，Spark-Strip 仅按 `status` 着色且 Tooltip 标注 `分数未评估`。 |

### 可选后端增强评估（经 EGM 盲审收敛）

- **原 E1（`/api/fleet` 新增 `spark_7d` 字段）— 已淘汰**：由于 `client.ts` 已对 `api.timeline(date, 30)` 做会话级 `Map` 缓存，前端 `.slice(-14)` 即可 0 请求成本呈现 14 日趋势；在 `deck.py` `_card()` 增加 `spark_7d` 会引入额外磁盘读取与契约冗余，因此**不予采用**。
- **可选增强 E2（`gate.py` 新增 `--mode prod|demo` 区分生产/演示门禁文案）— 建议拆为独立跟进小票（或 Slice 4B）**：`src/aion/demo/gate.py` 当前由 `aiom :443`（Windows 采集 VM，通过 **`deploy/aiom/setup_aion_web.ps1:100-108`** 注册 Windows 计划任务 `AION-web-gate`，**不存在 systemd 模板**）与 `cloud :443`（`deploy/cloud-demo/` systemd）共用。建议将 `gate.py --mode prod|demo` 与 `setup_aion_web.ps1` / `nginx-aion-aiom.conf` / `sanitize.py` / `docs/ops-cloud-demo.md` 的文案与样式统一独立拆票或归入 Slice 4B，避免把刚于 11-24 割接的 `aiom` 运维脚本耦合进核心前端改版切片。

---

## 3. 两套高水准视觉与交互构想方案（`impeccable shape` · `Operate` 模式）

两套方案均严格遵守：**① 绝对离线自包含（0 CDN / 0 远程字体 / `CSP: default-src 'self'`）**、**② 100% 真实只读数据映射（严禁把物理误码伪造为 P2 风险，Phase 6 保持 `NO MODEL AT RUNTIME`）**、**③ 消除 `impeccable detect` 全部 7 项告警**、**④ 暗色次要文本对比度 `>= 4.5:1`（WCAG AA）**。

---

### 方向 A：「黑曜石全域态势指挥台 · Obsidian Telemetry Wall」

- **核心视觉隐喻**：航空航天测控台 / 静默作战壁板（Silent-Healthy, Lit-Fault）。平时 90% 健康资产保持低饱和静默深绿，仅真实故障（P0–P2）、采集失败、热裕度逼近与物理链路误码点亮高对比信号。
- **色彩语义体系（纯暗色 · Calibrated Obsidian）**：
  - 画布底座：`--bg: #090a0c` · 凹陷轨道 `--bg-sunk: #050607` · 面板 `--panel: #111214` · 浮起表头 `--panel-2: #17191c` · 钨钢边框 `--line: #23262b` / `--line-2: #383c44`。
  - 文字阶梯（WCAG AA 校准）：主读数 `--ink: #f2f1ec`（>16:1）、次正文 `--ink-2: #c4c1b8`（~9.8:1）、标注/表头 `--ink-3: #929089`（~5.2:1）、纯装饰分隔 `--ink-4: #454850`（禁用于文本）。
  - 品牌与语义色：`--signal: #ff6a2b`、`P0/critical: #ff453a`、`collect_failed: #e04f8a`、`P1/warning: #ff6a2b`、`P2/medium: #f0b429`、`parse_warning/unevaluated: #9d82f2`、`P3/info: #4f8ff7`、**静默健康 `--st-healthy: #2d8a61`**。
- **精简离线字体策略（3 `.woff2` 封顶，彻底消除 `overused-font` 与自研缺字风险）**：
  - **品牌字标**：手绘 `AXION · 枢轴` SVG 矢量化标识（45° 切角外腔 + 四向总线 + `#ff6a2b` 菱形核）直接内联。
  - **UI 与正姿标题**：本地打包 SIL OFL **`Atkinson Hyperlegible`**（专为高可读仪表区分 `I/l/1` 与 `0/O`）+ `PingFang SC` / `Microsoft YaHei UI`（彻底废除 `Geist` 与 `AxionDisplay-Subset.woff2`）。
  - **遥测数字与等宽代码**：本地打包 SIL OFL **`B612 Mono`**（空客驾驶舱专用高辨识等宽体）+ 保留现有 **`Oxanium-Variable.woff2`**（大号 KPI 数字，可按决策裁剪）。全局强制 `font-variant-numeric: tabular-nums`。
- **ASCII 核心线框（`1920×1080` 首屏态势墙 + 按需滑出抽屉）**：

```text
+---------------------------------------------------------------------------------------------------+
| [◇ AXION] 00总览 01设备群 02风险 03历史 04作业 05架构 | < 2026-11-29 > [Ctrl+K] [W值守]           |
+---------------------------------------------------------------------------------------------------+
| [!] 异常优先处置队列 (ANOMALY TRIAGE · P0-P3 5)         | 健康率 80% (17/21)  | 覆盖 21/22 | 告警2/未评2 |
| > P1 FAN1故障   dev-14 S5120-28C · 连续30d   [检视 ->] | 较前日 -10pt  P0:0 P1:2 P2:2 P3:1 | 失败1 NTP1 |
| > P1 FAN1故障   dev-15 S5120-52C · 连续30d   [检视 ->] |-----------------------------------------------|
| > P2 CPU 85%    dev-07 USG9560   · 新增 Δ+13 [检视 ->] | 30日健康率与风险叠柱 (双轴联动 SVG · 点击切日)   |
| > FAIL SSH超时  dev-12 S5720     · 基本巡检失败        | [||||||||||||||||||||||||||||||] AVG 90%      |
| > [PHY ERR 148] dev-05 LSW6600   · 原始误码(非P级风险) +-----------------------------------------------+
+--------------------------------------------------------+-----------------------------------------------+
| [01] 22 台全网微遥测刀片矩阵 (按角色分组 · 异常置顶)                   | 物理热裕度 & 处置建议                   |
|  [dev-12 FAIL] [dev-14 P1 88分] [dev-15 P1 88分] [dev-07 P2 94%热]  |  01 dev-14 核查FAN1备件更换           |
|  [dev-05 ERR ] [dev-17 N/E]     [dev-18 N/E]     [dev-19 P3 NTP✕]   |  02 dev-07 核查USG9560并发会话        |
|  [dev-01 OK]   [dev-02 CSS×2]   [dev-03 OK]      ... (静默低饱和绿)  |  03 dev-05 核查GE上联尾纤物理误码148  |
+---------------------------------------------------------------------+---------------------------------+
  (点击任意行或刀片 -> 右侧 440px 滑出抽屉 ?inspect=dev-14，支持 j/k 步进、Esc 逐层返回)
```

---

### 方向 B：「石墨精密工程检视台 · Warm Graphite Engineering Workbench」

- **核心视觉隐喻**：Keysight 精密逻辑分析仪 × Linear 极简高密度工程控制台。剥离一切装饰角标与网格底纹，以 `56px` 超窄导轨（全宽 `1384px` 可用宽度）与极清 `1px` 分割线，把屏幕让给可键盘盲操的高密工程表格与按需快检抽屉。
- **色彩语义体系（纯暗色 · Warm Anodized Graphite）**：
  - 画布底座：`--bg: #0e0e0d` · 嵌槽 `--bg-sunk: #090908` · 面板 `--panel: #151513` · 表头 `--panel-2: #1c1c19` · 分割线 `--line: #2a2925` / `--line-2: #3e3c36`。
  - 文字阶梯：`--ink: #efede8`、`--ink-2: #c2beb5`、`--ink-3: #959086`（>5.1:1）、强调色 `--signal: #ff6a2b`。
  - 语义色：去饱和工程色（`P0 #f05248`、`P1 #ff7438`、`P2 #e8b030`、`P3 #5c98f5`、`collect_failed #d95592`、`parse_warning #9e88eb`、`healthy #399e6b`）。
- **精简离线字体策略（仅 2 `.woff2` 极限精简，资产最轻）**：
  - **UI 标题与正文**：本地打包 SIL OFL **`Source Sans 3`**（Variable）+ `PingFang SC` / `Microsoft YaHei UI`，靠字重（`600` vs `400`）与 `1.15` 紧凑字阶建层级。
  - **代码、IP、端口、KPI 大数字**：本地打包 SIL OFL **`JetBrains Mono`**（Variable，显式 `font-feature-settings: "calt" 0` 关闭编程连字）+ `tabular-nums`，统一承担等宽与 KPI 读数（同时删去 `Geist`、`Geist Mono`、`AionDisplay` 与 `Oxanium`）。
- **ASCII 核心线框（`56px` 窄导轨 · `1440×900` 全宽无溢出 + 按需快检抽屉）**：

```text
+----+----------------------------------------------------------------------------------------------+
| AX |  00 总览 · 2026-11-29 周日 [HIGH]   < 2026-11-29 >  [Ctrl+K 查找]  [仅看异常]  [日报↓] [登记↓] |
| -- +----------------------------------------------------------------------------------------------+
| 00 | 健康率 80% (17/21 · -10pt) | 风险 5条(P1:2 P2:2 P3:1) | 采集 21/22(失1) | 未评估 2 | 变更 1 | NTP 1 |
| 01 +-----------------------------------------------------------+----------------------------------+
| 02 | 异常与物理提醒聚焦 (NEW 2 · CONT 3 · RES 1)               | 30日趋势 · 健康率 & 分级柱        |
| 03 |  [P1] FAN1故障 · dev-14 S5120-28C        30d   [-12] [>]  | 100%|_______________________     |
| 04 |  [P1] FAN1故障 · dev-15 S5120-52C        30d   [-12] [>]  |  80%|                       \__  |
| 05 |  [P2] CPU 85% / MEM 86% · dev-07 USG9560  1d    [-8] [>]  |     10-31                   11-29 |
| -- |  [FAIL] SSH连接超时 · dev-12 S5720        1d     [—] [>]  +----------------------------------+
|    |  [PHY] ERR 148 (非P级) · dev-05 LSW6600   —      [—] [>]  | Top 资源 & 增量排行 [CPU][MEM][Δ] |
|    +-----------------------------------------------------------+----------------------------------+
|    | [全网设备检视主表 (56px 导轨下独占 1384px 宽度 · 9复合列 · 1440×900 零横向溢出)]             |
|    | #   设备/IP          状态   风险/分   CPU/Δ   MEM/Δ   热裕度    物理/误码   供电/扇/NTP/配置   |
|    | 12  dev-12           失败   — / —     —       —       —         —           —                 |
|    | 05  dev-05 LSW6600   正常   — / 100   31/-3   40/+1   75%·41°   48U·ERR148  供2/2·扇OK·NTP·同  |
|    | 07  dev-07 USG9560   风险   P2×1/92   85/+13  86/+7   94%·47°   12U·0err    供2/2·扇OK·NTP·变  |
|    | 14  dev-14 S5120     风险   P1×1/88   55/+3   59/+1   63%·38°   24U·0err    供2/2·扇✕1·NTP·同 |
+----+----------------------------------------------------------------------------------------------+
  (注：EGM 盲审证实常驻 62:38 分栏会使 Fleet 在 1440px 仅剩 858px 而再次溢出；故 Fleet 全宽 1384px +
   按需滑出 440px DeviceDrawer，Risks 风险条数较少可复用同一 DeviceDrawer 或分栏，j/k 键盘连续步进)
```

---

### 推荐融合收敛方案：方向 A+B 精简实战版（已通过空间账本与 EGM 审查）

结合 `egm-zoom-out` 与 `egm-implementation-readiness` 对“虚假妥协”和“1440×900 宽度算术”的压测修正，推荐方案不再同时堆叠互斥模式，而是锁定唯一收敛架构：

1. **视觉皮层取 A**：黑曜石深色基底（`#090a0c` / `#111214` / `#ff6a2b`）+ Silent-Healthy 低饱和绿（`#2d8a61`）+ Lit-Fault 语义色 + WCAG AA（`--ink-3: #929089`, >5.2:1）+ `AXION · 枢轴` SVG 矢量化字标。
2. **空间与交互核取 B**：`56px` 收起 / `216px` 展开导轨（`1440×900` 主区独占 **`1384px`**）+ **全站统一使用按需滑出 `440px` `DeviceDrawer`（`?inspect=<id>`）**（放弃在 `Fleet` 上挤压宽度的常驻 `62%:38%` 分栏）+ URL `searchParams` 全同步 + `j`/`k`/`Enter`/`Esc` 键盘流 + Hybrid 视口（常态保留 `Ctrl+F` 与 Windows 125–200% DPI 兼容）。
3. **做彻底的 YAGNI 减法**：默认直达 `/deck`（直接删除 `Gate.tsx` 与 `Landing.tsx` 减负 ~530 行）；不加 `30s` 自动轮巡；`Architecture.tsx` 守住 `NO MODEL AT RUNTIME` 事实真相（只修高度裁切，不虚构 `Local 35B-MoE`）；精简字体至 **2 套核心 `.woff2`**（或可选保留 `Oxanium`）；后端 `gate.py`/`setup_aion_web.ps1` 独立拆入 Slice 4B / 跟进票。

---

## 4. 新旧 LAN-162 关键变更对比表

| 维度 | 旧版 LAN-162（保守草案） | 升维收敛版 LAN-162（经盲审修正） | 实际运维体验跃升 |
| :--- | :--- | :--- | :--- |
| **入口与登录流** | `gate.py` → `/` 制图海报 → `/home` → `/deck`（3 层跳转） | 打开 `/` 即重定向直达 `/deck`（建议直接移除 `Gate.tsx`/`Landing.tsx` 冗余页） | 消除 3 步“入口税”，早班值班 0 秒进入排障态 |
| **视口与滚动策略** | **全局强锁 `100dvh; overflow: hidden`** | **Hybrid 视口**：首屏折叠区一屏分诊 + 自然文档流（兼容 `Ctrl+F` 与系统 DPI 缩放）；`W` 键静态全屏可选 | 消除小框嵌套冲突与搜索失效，笔记本/4K 皆可用 |
| **1440×900 适配** | 保持 `232px` 固定侧栏，未解决 `Fleet` 溢出 `455px` | **`56px` 窄导轨（主区 `1384px`）+ 9 列高密度复合主表 + 按需 `440px` 抽屉** | 1440×900 零横向溢出，核心硬件与物理误码同屏尽览 |
| **字体与品牌实现** | `fontTools` 自研切角中文字体 `AxionDisplay-Subset.woff2` | `AXION · 枢轴` SVG 矢量化徽标 + 2–3 个本地 SIL OFL `.woff2` 字体 | 消除缺字割裂风险与 `overused-font` 告警，构建轻量可控 |
| **色彩与无障碍** | 仅删浅色主题，沿用 `--ink-3`（4.17:1）弱对比度 | **Silent-Healthy 低饱和绿** + `--ink-3 >= 5.1:1`（WCAG AA） | 长时间盯屏不刺眼，弱视觉环境文字清晰达标 |
| **分诊交互路径** | 点击行整页跳转至 `/deck/device/:id` 并丢失筛选 | **URL `searchParams` 全同步 + 全站 `DeviceDrawer`（`j`/`k`/`Esc`）** + `Device` 故障置顶重排 | 排查 5 条风险从 10 次整页跳转降至 30 秒单屏连续分诊 |
| **后端数据挖掘** | 未激活 `headroom_ratio` / `supplying` / `error_in_sum` 等 | 0 后端改动激活 **8 项沉睡只读字段**（严格不自定 P 级）+ 修复 `DeckProvider` 双倍请求 | 立即捕捉过温裕度与物理误码，首屏网络吞吐减半 |
| **架构诚实与门禁** | 虚构 `35B-MoE` 就绪；无静态反模式门禁 | 守住 `NO MODEL AT RUNTIME` 真相；强制 `impeccable detect` **0 findings** + 双视口 0 报错 | 杜绝虚假状态与 AI 模板味，每片独立构建可回滚 |

---

## 5. 强约束工程与细节验收标准（Spec-Driven Contract）

### 5.1 核心执行命令（Windows 与 macOS 双环境一致）

```bash
# 1. 前端编译与产出（每个修改 frontend/ 的 Slice 结束时必须执行并更新 frontend/dist/*）
cd frontend && npm run build

# 2. Impeccable 离线 62 规则反模式门禁
./.impeccable/run.sh detect frontend/src --json

# 3. Python 全量测试、类型检查与 Markdown Lint（Windows 使用 .venv\Scripts\python.exe）
# Windows:
.venv\Scripts\python.exe -m pytest tests
.venv\Scripts\python.exe -m pyright src scripts tests
.venv\Scripts\python.exe scripts/lint_markdown.py

# macOS 开发机:
.venv/bin/python -m pytest tests
.venv/bin/python -m pyright src scripts tests
.venv/bin/python scripts/lint_markdown.py
```

### 5.2 状态机、URL 同步与键盘流精确契约（Zero-Decision Spec）

#### 5.2.1 `DeckProvider`（`frontend/src/state.tsx`）防瀑布流状态机与 `useResource.retry()`（`frontend/src/api/client.ts`）

- `useResource<T>` 扩展返回值：`{ data, error, loading, retry }`，`retry()` 调用前先执行 `cache.delete(url)` 再递增内部 `nonce` 重发请求；`ErrorNote`（`ui.tsx`）新增 `onRetry?: () => void` 渲染显式“重试”按钮。
- **日期解析规则**：若 URL `?date=YYYY-MM-DD` 合法，立即透传 `date` 并发请求（不等待 `/api/days`）；若无 URL `?date=` 且 `days.loading === true`，`DeckProvider` 先渲染 `<Loader text="读取巡检日期索引" />` 阻断子组件发错误日期请求；若 `days.error` 非空，渲染 `<ErrorNote error={days.error} onRetry={days.retry} />`；当 `!days.loading && !days.error` 时确定为 `days.data?.latest ?? localToday()`（空数据仓 `latest === null` 正常回落至 `localToday()` 渲染 `NO DATA FOR THIS DAY`，绝不死锁）。
- `setDate(next)`：基于当前 `useSearchParams()` **原地仅覆盖 `date` 参数**，保留 `q`、`vendor`、`role`、`status`、`sev`、`code`、`tab`、`abn`、`inspect` 等全部筛选态；`link(path, d)` 默认仅带 `?date=${d ?? date}`，避免跨页串扰筛选参数。

#### 5.2.2 URL `searchParams` Schema

| 参数名 | 适用路由 | 类型与默认值省略规则 | 历史栈写入模式 | 切换日期行为 |
| :--- | :--- | :--- | :--- | :--- |
| `date` | 全部路由 | `YYYY-MM-DD`（与 `latest` 一致时可省略） | `push` | — |
| `q` | `/deck/fleet`, `/deck/risks` | 字符串，空串时删除键 | `replace`（防逐字污染回退栈） | 保留 |
| `vendor`, `role`, `status` | `/deck/fleet` | 字符串枚举，`"all"` 时删除键 | `replace` | 保留 |
| `view` | `/deck/fleet` | `"table" \| "tiles"`，默认响应式不写 | `replace` | 保留 |
| `abn` | `/deck/fleet`, `/deck` | `"1"`（仅看异常），`false` 时删除 | `replace` | 保留 |
| `tab`, `sev`, `code` | `/deck/risks` | `tab` 默认 `"risks"`，`sev`/`code` 默认 `"all"` 省略 | `replace` | 保留 |
| `inspect` | `/deck`, `/deck/fleet`, `/deck/risks` | `device_id`（如 `dev-14`），关闭抽屉时删除 | `push` | 保留；若新日期无该设备则抽屉内展示 404 空态并允许关闭 |

#### 5.2.3 键盘交互与弹窗栈优先级矩阵

- 统一守卫 `isEditableTarget(e.target)`：命中 `INPUT` / `TEXTAREA` / `SELECT` / `[contenteditable="true"]` 时跳过全部单键快捷键；当 `paletteOpen` 或移动端 `msheet` 打开时屏蔽底层页面级 `0-5`、`[`/`]`、`j`/`k`/`W`/`Enter`。
- **`Esc` 严格逐层消费顺序**：`Palette` → `msheet`（移动抽屉） → `DeviceDrawer`（清除 `inspect`） → `Watch Mode`（如启用）。
- **`j` / `k` / `Enter` 作用域**：仅在当前视图存在列表且焦点不在 `a, button, input, select, summary` 时响应 `Enter` 打开当前焦点/选中项的 `inspect`；当 `DeviceDrawer` 已打开时，`j` / `k` 在当前已筛选设备列表内步进切换 `?inspect=<prev|next>`。

#### 5.2.4 `Fleet` 1440×900 零溢出精确 9 列复合表定义（总览 `1384px` 可用宽，零横向滚动）

| # | 列名 | 复合数据映射与空值规则 | 排序键 `sort` | 宽度约束 |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `#` | `devNo(device_id)`（等宽 `tabular-nums`） | `device_id` | `44px` |
| 2 | `设备 / IP` | 主行 `hostname`（`ellipsis`）+ 次行 `management_ip · vendor model · [CSS×2]`（仅 `stack.members > 1` 显示堆叠标） | `hostname` | `minmax(180px, 1.5fr)` |
| 3 | `状态` | `<StatusPill short />` + `clock_unreliable` / `alarms.outcome === "unevaluated"` 语义小角标 | `statusRank` | `100px` |
| 4 | `风险 / 分` | `[Sev] ×count · 首条 codeLabel` + `device_score`（无分数显示 `—`） | `severityRank * 100 - risk_count` | `150px` |
| 5 | `CPU / Δ` | `pct(cpu)` + 刻度条 + `signed(cpu_delta, 1)`（全等宽对齐） | `cpu` | `108px` |
| 6 | `MEM / Δ` | `pct(memory)` + 刻度条 + `signed(memory_delta, 1)` | `memory` | `108px` |
| 7 | `热裕度` | `headroom_ratio` 进度条 + `${max_c}°`（`headroom_ratio === null` 时降级 `${max_c}° / —`） | `headroom_ratio ?? max_c` | `124px` |
| 8 | `链路 / 误码` | `PortStrip`（精简 `24` 格）+ `${up}/${total}` + `ERR ${error_in+out}`（`null -> "—"`，`0 -> 0`） | `error_in_sum + error_out_sum` | `146px` |
| 9 | `硬件 / NTP / 14d` | 供电/风扇短状态 + NTP 同步标 + 配置状态 + 复用 `api.timeline(date, 30).slice(-14)` 14 日状态微条（缺失 `device_score` 仅着色） | `alarms_active` | `204px` |

*(注：完整电源槽位列表、风扇转速、串口/命令与运行长文本明细放入 `DeviceDrawer` 与 `/deck/device/:id`，确保总表宽度稳定 < `1200px`，在 `1440×900` 留足安全余量。)*

#### 5.2.5 `R0` 风险构成语义配色映射与 `base.css` 字体特性迁移

- `R0` `StackBar` 禁止 monochrome `color-mix`：改为按 `code` 前缀/类型映射真实语义变量（`env_*` → `--st-warning`、`cpu_*`/`mem*`/`temp*` → `--st-medium`、`alarm_*` → `--st-critical`、`collect_fail` → `--st-failed`、`ntp_*`/`backup_*` → `--st-info`、`*_unparsed`/`json_*`/`missing_*`/`command_*`/`capability_*` → `--st-parse`）。
- `base.css:20,78` 移除 Geist 专属 `font-feature-settings: "ss01", "cv11"` 与 `"zero", "ss02"`；若选中 **`JetBrains Mono`**，显式设置 `font-feature-settings: "calt" 0, "zero" 1`；若选中 **`B612 Mono`** + **`Atkinson Hyperlegible`**，设为 `normal` 并统一全局 `font-variant-numeric: tabular-nums`。

### 5.3 三级安全边界与细节验收清单

- **Always**：所有数值全局 `tabular-nums`；容器设 `min-width: 0` 与单行 `ellipsis` / 日志 `overflow-wrap: anywhere`；`assetsInlineLimit: 0` 与 `CSP: default-src 'self'`；更新 `tests/test_cockpit_frontend.py:168`、`tests/test_cockpit_offline_runtime.py:77` 中的 `"AION"` 断言，确保每个切片都能独立跑通全部后端/打包单测。
- **Never**：严禁公网 CDN、在线字体、图标库、`pandas`/`matplotlib`/`playwright`/`weasyprint`、CSS `zoom`、篡改 `docs/reporting.md` P0–P3 语义或自定风险扣分。
- **四态 + Demo 扣留导出完备性验收**：
  1. 空数据日（`no_data`）；
  2. 无日报半天（`has_analysis: false` → 衍生 KPI 显示 `—` 而非 `0`）；
  3. 未知设备（`404`）；
  4. 网络错误（`ErrorNote` 带显式 `重试` 按钮，调用 `cache.delete` + `retry`）；
  5. **Demo 扣留态（`withheld_exports: ["registration.xlsx"]`）**：在顶部操作区与 `Operations.tsx` 存档列表中均显式展示 `演示环境不发布`（同步修复现状 `Operations.tsx:168` 漏判）；
  6. `alarm_outcome === "unevaluated"` 与 `clock_unreliable === true` 可键盘聚焦警示。
- **双端与静态门禁**：Chrome DevTools / Edge 实测 `1920×1080`、`1440×900`、`2560×1440`、`3840×2160`、`390×844` 零水平溢出（`scrollWidth <= innerWidth`）、`1440×900` `Fleet` 零横向溢出、0 Console 报错、0 外部请求；`./.impeccable/run.sh detect frontend/src` **0 findings**；`pytest` / `pyright` / `lint_markdown.py` 全绿。

---

## Detailed Implementation Plan

采用 **可独立编译（`npm run build` 更新 `frontend/dist/*`）、可独立跑通 `pytest`、可单切片回滚的垂直切片路径**（在用户对 §Appendix B 决策表拍板后，文档内任何待选分支将收敛为唯一文件清单）：

> [!IMPORTANT]
> **每片强制门禁**：凡修改 `frontend/` 的切片，结束前**必须**运行 `cd frontend && npm run build` 提交同步更新的 `frontend/dist/*`，确保 `tests/test_cockpit_frontend.py` 与 `tests/test_cockpit_offline_runtime.py` 始终全绿；`impeccable detect` 门禁按切片渐进消零并在收口时全仓归零。

### Slice 1：品牌重构、离线 SIL OFL 字体栈、WCAG AA 暗色 Token 与状态/缓存底座

- **目标与范围**：完成品牌向 `AXION · 枢轴` SVG 标识与 `favicon.svg` 迁移；删除被 `overused-font` 标记的旧字体与 `Oxanium`/`AionDisplay`，导入 `Atkinson Hyperlegible` 与 `B612 Mono` 本地 `.woff2` 字体（附 SIL OFL 许可）+ 修正 `base.css` `font-feature-settings`；移除 `Paper` 浅色主题与 CSS `zoom`（在 `state.tsx` 为暂未改造页面保留过渡 `theme: "dark"` / `toggleTheme: () => {}` 兼容桩，待 Slice 2 删除 `Gate.tsx`/`Landing.tsx` 后删去，保证 `tsc --noEmit` 零报错）；`AionCore.tsx` 保持导出别名直至 Slice 4A；修复 `DeckProvider` 双倍请求瀑布流、`setDate` 保留 `searchParams`、`useResource.retry()` + `ErrorNote` 重试；将桌面侧栏收窄至 `56px`（悬停/Pinned 展开 `216px`）；移除 `components.css:178` `.ruler` 渐变线条。
- **文件边界（Exact Allowlist）**：
  - `Delete`: `frontend/src/assets/fonts/Geist-Variable.woff2`, `frontend/src/assets/fonts/GeistMono-Variable.woff2`, `frontend/src/assets/fonts/AionDisplay-Subset.woff2`, `frontend/src/assets/fonts/Oxanium-Variable.woff2`, `frontend/src/assets/fonts/LICENSE-Geist.txt`, `frontend/src/assets/fonts/LICENSE-AionDisplay-SmileySans.txt`, `frontend/src/assets/fonts/LICENSE-Oxanium.txt`
  - `Create`: `frontend/src/assets/fonts/atkinson-hyperlegible-latin-400-normal.woff2`, `frontend/src/assets/fonts/atkinson-hyperlegible-latin-700-normal.woff2`, `frontend/src/assets/fonts/b612-mono-latin-400-normal.woff2`, `frontend/src/assets/fonts/b612-mono-latin-700-normal.woff2`, `frontend/src/assets/fonts/LICENSE-AtkinsonHyperlegible.txt`, `frontend/src/assets/fonts/LICENSE-B612Mono.txt`
  - `Modify`: `frontend/index.html`, `frontend/public/favicon.svg`, `frontend/src/styles/tokens.css`, `frontend/src/styles/base.css`, `frontend/src/styles/components.css`, `frontend/src/styles/responsive.css`, `frontend/src/styles/v3.css`, `frontend/src/api/client.ts`, `frontend/src/state.tsx`, `frontend/src/components/ui.tsx`, `frontend/src/components/Shell.tsx`, `frontend/src/components/AionCore.tsx`, `tests/test_cockpit_frontend.py`, `tests/test_cockpit_offline_runtime.py`, `frontend/dist/*`
- **独立验证**：`npm run build` + `pytest tests/test_cockpit_frontend.py tests/test_cockpit_offline_runtime.py` + `impeccable detect`（`overused-font` 清零、`.ruler` 清零）+ DevTools 验证首次打开 `/deck` 仅发起 1 次 `/api/fleet` 请求。

### Slice 2：去冗余入口与 `00 总览` 态势指挥墙（激活沉睡遥测）

- **目标与范围**：取消 3 步入口税（`/` 重定向至 `/deck${location.search}`；依据最终决策直接删除 `Gate.tsx` / `Landing.tsx` / `gate.css` / `.arrive-shutter` 或重构精简）；重构 `Overview.tsx` 首屏为“异常优先与物理链路提醒队列（激活 `continuing` 连续天数、`clock_unreliable`/`unevaluated`）+ 健康率与 KPI（`analysis === null` 降级 `—`）+ 22 台矩阵（激活 `headroom_ratio`、`power.supplying`、`stack.members > 1`）+ 30 日双轴趋势与 `CPU/MEM Δ` 切换 + 处置建议”；移除 `pages.css:807` `.delta-row` 侧边条与 `.landing-grid`/`.gate-grid`/`.l-core::before` 背景网格；修正 `fleet.ts` 误码聚合对 `null` 静默归零的缺陷；若保留 `W` 值守模式则实现静态全屏切换。
- **文件边界（Exact Allowlist）**：
  - `Delete`（按决策）: `frontend/src/pages/Gate.tsx`, `frontend/src/pages/Landing.tsx`, `frontend/src/styles/gate.css`
  - `Modify`: `frontend/src/App.tsx`, `frontend/src/state.tsx`（清理 `theme` 过渡桩）, `frontend/src/pages/Overview.tsx`, `frontend/src/components/Fleetviz.tsx`, `frontend/src/lib/fleet.ts`, `frontend/src/styles/pages.css`, `frontend/src/styles/v3.css`, `frontend/dist/*`
- **独立验证**：`npm run build` + `pytest` + `impeccable detect`（此时前端样式/组件实现 **0 findings**）+ DevTools `1920×1080` 与 `1440×900` 截图验收异常首屏直达。

### Slice 3：高频键盘流分诊工作台（`01 设备群`、`02 风险台账`、快检抽屉与 `06 设备档案`）

- **目标与范围**：将 `Fleet.tsx` 与 `Risks.tsx` 全部筛选参数同步至 URL `searchParams`；将 `Fleet.tsx` 收口为 §5.2 定义的 **9 列复合表**（复用 `api.timeline(date, 30).slice(-14)` 渲染 14 日微条，1440×900 零横向溢出）；创建共享快检抽屉 `DeviceDrawer.tsx`（`?inspect=<id>`，支持 `j`/`k`/`Esc`/`Enter` 与统一聚焦优先栈）；修复 `Risks.tsx` `R0` 语义多色条与键盘可达行按钮；重构 `Device.tsx`（移除宽条形码与 `设备分88` 空格缺失，将故障与物理遥测提到首屏；按决策采纳“单页重排保留 `Ctrl+F`”或“5-Tab + 全览切换”）。
- **文件边界（Exact Allowlist）**：
  - `Create`: `frontend/src/components/DeviceDrawer.tsx`
  - `Modify`: `frontend/src/pages/Fleet.tsx`, `frontend/src/pages/Risks.tsx`, `frontend/src/pages/Device.tsx`, `frontend/src/pages/Overview.tsx`（接入 `DeviceDrawer`）, `frontend/src/components/Shell.tsx`（`Esc` 优先级栈与快捷键守卫）, `frontend/src/styles/pages.css`, `frontend/src/styles/components.css`, `frontend/dist/*`
- **独立验证**：`npm run build` + `impeccable detect`（0 findings）+ DevTools 验证 `1440×900` 下 `Fleet` `scrollW <= clientW`、URL 刷新保持筛选、`j`/`k`/`Esc` 连续切换及 `390×844` 卡片模式。

### Slice 4A：`03 时间线`、`04 采集作业` 与 `05 系统架构` 前端收口

- **目标与范围**：将 `Timeline.tsx` 的 `设备 × 日期 状态矩阵` 提至主视野首区；将 `Operations.tsx` 升级为 `55% : 45%` 左 Gantt 右明细/归档分栏并修复 Demo `withheld_exports`（`registration.xlsx` -> `演示环境不发布`）漏判；调整 `Architecture.tsx` 与 `arch.css` 容器高度配比，消除 `1080p` 与 `1440×900` 底部 `NodeDetail` 裁切（**严格保持 `NO MODEL AT RUNTIME`**，不虚构 `Local 35B-MoE`）；清理 `AionCore` 兼容别名并构建最终 `frontend/dist/*`。
- **文件边界（Exact Allowlist）**：
  - `Modify`: `frontend/src/pages/Timeline.tsx`, `frontend/src/pages/Operations.tsx`, `frontend/src/pages/Architecture.tsx`, `frontend/src/components/AionCore.tsx`, `frontend/src/styles/pages.css`, `frontend/src/styles/arch.css`, `frontend/dist/*`
- **独立验证**：`npm run build` + `impeccable detect`（0 findings）+ `pytest` + `pyright` + DevTools 全路由双视口 + `3840×2160` + `390×844` 验收 0 裁切、0 溢出、0 Console 报错。

### Slice 4B（已拆为独立跟进票 `LAN-163`）：门禁与脱敏品牌统一

- **目标与范围**：已按 `D5` 决策从 `LAN-162` 拆出至 Linear **`LAN-163`**，涵盖 `src/aion/demo/gate.py --mode prod|demo`、`deploy/aiom/setup_aion_web.ps1`、`deploy/aiom/nginx-aion-aiom.conf`（`@gate_down`）、`src/aion/demo/sanitize.py` 页脚与 `docs/ops-cloud-demo.md:45` 及对应单测。

---

## Appendix A：已同步至 Linear `LAN-162` 的终选规格正文

> 以下规格已按用户 `TASK-B0` 拍板定案（`D1–D5` + `Atkinson Hyperlegible` + `B612 Mono` + 门禁对齐拆至 `LAN-163`）同步至 Linear `LAN-162`。

```markdown
## 背景与目标

承接 `LAN-160`（PR `#118`）与巡检修复合入，在进入 Phase 7（`LAN-75`–`LAN-78` 本地知识库与离网模型）之前，对只读驾驶舱执行**体验升维与工程硬化重构**：消除“三步入口税”、`1440×900` 表格截断、WCAG 对比度不足与首屏双倍请求瀑布流，落地高信息密度的现代精密运维控制台（门禁与脱敏脚本双环境对齐已拆至独立跟进票 `LAN-163`）。

> [!IMPORTANT]
> **架构铁律与终选定案（`TASK-B0` D1–D5 拍板锁定）**：
>
> * **品牌标识**：`AXION · 枢轴`（Option B1 45° 切角离网外腔 + 四向正交总线 + `#ff6a2b` 菱形核，SVG 字标 + 矢量 `favicon.svg`）。保留后端包 `src/aion/`、`AION_DATA_ROOT`、Cookie `aion_gate` 与 `AION-web-*` / `aion-*.service` 不变。
> * **绝对离线自包含**：零公网 CDN、零在线字体、零外部图标库与遥测，严守 `Content-Security-Policy: default-src 'self'` 与 `assetsInlineLimit: 0`。
> * **终选视觉与交互范式（D1–D4）**：**方向 A+B 精简融合版**（Calibrated Obsidian `#08090c` / `#0c0e13` / `#101217` / `#ff6a2b` / Silent-Healthy `#2d8a61` / WCAG AA `--ink-3: #92918a` >= 5.2:1）+ **`56px` 收起 / `216px` 展开导轨** + **全站统一 `440px` 按需滑出 `DeviceDrawer`（`?inspect=<id>`）** + `/` 与 `/home` 直达 `/deck`（删除 `Gate.tsx`/`Landing.tsx`）+ **Hybrid 自然流视口（保留 `Ctrl+F`，取消 `W` 值守模式与 30s 轮巡，使用浏览器原生 `F11`）** + **单页重排 `Device.tsx`**。
> * **离线双字体封顶（D5）**：本地 SIL OFL **`Atkinson Hyperlegible` + `B612 Mono`** 配合系统正姿黑体，废除 `Geist`、`Geist Mono`、`AionDisplay` 与 `Oxanium`。
> * **AI 与实现真相边界**：日批采集（02:30 / 03:30）、日报（04:00）与登记表（04:15）保持纯 Python 确定性底座；Phase 6 期间严格保留 **`NO MODEL AT RUNTIME`**，不虚构未落地的 Phase 7 本地模型节点。

---

## 核心重构范围

### 1. 品牌重塑、精简离线 SIL OFL 字体栈与纯暗色校准
* 全局切换至 `AXION · 枢轴` 矢量化 SVG 徽标与 `favicon.svg`；移除 `Paper` 浅色主题、`theme` 切换入口与 `localStorage("aion-theme")`（Slice 1 保留过渡桩防编译断裂）。
* 废弃高缺字风险的 `AxionDisplay-Subset.woff2` 自研切角中文字体及被 `impeccable detect` 标记的 `Geist` / `Geist Mono`；打包纯本地 SIL OFL 离线 `.woff2` 字体栈（封顶 2–3 套，[选定：Source Sans 3 + JetBrains Mono / Atkinson Hyperlegible + B612 Mono] + 系统正姿黑体），显式清理 `base.css` `font-feature-settings` 并全局强制 `font-variant-numeric: tabular-nums`。
* 暗色次要文本（`--ink-3`）对比度校准至 `>= 4.5:1`（WCAG AA），移除 `.ruler` 渐变线、非画布装饰性网格背景与 `.delta-row` 侧边色条，确保 `./.impeccable/run.sh detect frontend/src` **0 findings**。

### 2. 修复首屏请求瀑布流、消除入口税与激活沉睡后端遥测
* 修复 `DeckProvider` 首屏先用 `localToday()` 请求再切 `latest` 导致的双倍请求瀑布流（URL 含合法 `?date=` 直发请求；无参数待 `/api/days` 返回 `latest ?? localToday()`）；`useResource` 新增 `retry()` 并为 `ErrorNote` 接入重试按钮。
* 消除 `gate.py` -> `/` 海报 -> `/home` 落地页 -> `/deck` 的三步入口税，打开 `/` 或登录后重定向直达 `/deck`（[确认是否直接删除 `Gate.tsx` 与 `Landing.tsx`]）。
* 零后端修改激活 `src/aion/cockpit/deck.py` 已有高价值只读字段：`temperature.headroom_ratio`（`null` 回退无上限提示）、`interfaces.error_in_sum / error_out_sum`（仅以原始物理误码提醒展示，**严禁自定 `P2` 或扣分**，区分 `null` 与 `0`）、`power.supplying`（中性显示，不误判 Huawei `NotSupply`）、`stack.members > 1` 结构徽标、`clock_unreliable` 与 `alarms.outcome === "unevaluated"` 语义警示、`analysis.trend.continuing`（关联 `risks` 补全或降级 `—`）、`memory_delta` 切换。

### 3. 高频键盘流分诊工作台（`01 设备群` / `02 风险台账` / `06 设备档案`）
* `Fleet`、`Risks` 与快检抽屉全部状态（`q` / `vendor` / `role` / `status` / `sev` / `code` / `tab` / `abn` / `inspect`）同步至 URL `searchParams`，并修正 `DeckProvider.setDate()` 原地保留筛选条件。
* 桌面侧栏收窄至 `56px`（悬停/锁定展开 `216px`），主工作区在 `1440×900` 独占 `1384px` 宽；`Fleet` 收口为 9 个高密度复合列并复用 `api.timeline(date, 30).slice(-14)` 渲染 14 日状态微条（`device_score` 缺失时仅着色），实现 **`1440×900` 零横向溢出**。
* 全站落地按需滑出 `440px` `DeviceDrawer`（`?inspect=<id>`），支持 `j` / `k` / `Enter` / `Esc` 键盘流与完整焦点/弹窗优先级栈；修正 `Risks` `R0` 语义多色条与可达按钮行。
* `06 设备档案` 移除宽装饰条形码、修正 `设备分 88` 间距，并将故障与物理遥测置顶（[选定：单页重排保留 `Ctrl+F` / 5-Tab + 全览切换]）。

### 4. `03 时间线` / `04 作业` / `05 系统架构` 收口与门禁同步
* `03 历史时间线` 将 `状态矩阵` 提至首区；`04 采集作业` 升级为 `55% : 45%` 左 Gantt 右明细/归档分栏并补齐 Demo `withheld_exports`（`演示环境不发布`）提示。
* `05 系统架构`（`/deck/arch`）调整布局与高度消除 `1080p`/`1440p` 底部 `NodeDetail` 裁切（保持 `NO MODEL AT RUNTIME`）。
* [独立跟进或 Slice 4B] 统一 `src/aion/demo/gate.py`（`--mode prod|demo`）、`deploy/aiom/setup_aion_web.ps1`、`deploy/aiom/nginx-aion-aiom.conf`、`src/aion/demo/sanitize.py` 与 `docs/ops-cloud-demo.md` 至 `AXION · 枢轴` 暗色工业风（保持零 `<script>`、零外链）。

---

## 垂直切片交付路径（每片均同步 `npm run build` 更新 `frontend/dist/*`）

1. **Slice 1**：品牌 SVG/`favicon.svg`、精简离线字体栈与 `base.css` 清理、WCAG AA 暗色 Token、`DeckProvider` 瀑布流/`setDate`/`retry` 修复与 `56px` 窄导轨（含耦合单测更新 + `dist/`）。
2. **Slice 2**：`/` 直达 `/deck`、移除非画布网格与 `.delta-row`、`00 总览` 态势墙与 8 项沉睡遥测激活（`impeccable detect` 归零 + `dist/`）。
3. **Slice 3**：URL `searchParams` 同步、`1440×900` 零溢出 9 列 `Fleet`、`Risks` `R0` 语义多色、共享 `DeviceDrawer`（`j`/`k`/`Esc`）与 `Device` 故障置顶重排（+ `dist/`）。
4. **Slice 4A**：`Timeline` / `Ops`（含 Demo `withheld_exports`）/ `Arch` 防裁切收口与最终 `frontend/dist/`。
5. **Slice 4B（独立小票或末尾合入）**：`gate.py` / `sanitize.py` / `deploy/aiom/setup_aion_web.ps1` / `nginx-aion-aiom.conf` / `docs/ops-cloud-demo.md` 品牌统一与 `PROGRESS.md`/`CHANGELOG.md` 登记。

---

## 强约束验收标准

1. 每个修改前端的切片均执行 `cd frontend && npm run build` 零错误并同步提交 `frontend/dist/*`。
2. `./.impeccable/run.sh detect frontend/src --json` 返回 **0 findings**。
3. `.venv\Scripts\python.exe -m pytest tests`（macOS `.venv/bin/python`）、`pyright src scripts tests`（0 errors）、`scripts/lint_markdown.py` 100% 通过。
4. Chrome DevTools / Edge 实测 `1920×1080`、`1440×900`、`2560×1440`、`3840×2160` 与 `390×844`：零水平溢出（`scrollWidth <= innerWidth`）、`1440×900` `Fleet` 零横向滚动、`tabular-nums` 对齐、长文本截断、五态完备（空数据/无日报 `—`/404/错误重试/Demo 扣留态）、0 Console 报错与 0 外部请求。
5. 完成后按预算登记 `PROGRESS.md`、`CHANGELOG.md` 并同步生产与云端演示实例。
```

---

## Appendix B：独立盲审（EGM Review）风险核查与待拍板决策

完整汇总存档：[consolidated_review_report.md](file:///Users/lan-io/.gemini/antigravity/brain/8b31769a-5949-4956-996d-94bd38cb0570/scratch/egm_review/consolidated_review_report.md)。三路无历史包袱独立 Goldfish 评审（`egm-codebase-details`：5 Blocker / 7 Major / 2 Nit；`egm-zoom-out`：3 Blocker / 5 Major / 1 Nit；`egm-implementation-readiness`：4 Blocker / 6 Major / 1 Nit）已将其核查出的代码矛盾与就绪缺口 **全部直接修正回本文 §1–§5 与 Appendix A**，核心修正包括：

1. **纠偏虚构代码与越权风险判定**：撤回初稿中虚构的 `interface_errors` 风险码映射任务及线框中自编的 `[P2] CRC误码148 [-6]`（严守 `AGENTS.md` 不得篡改 `P0–P3` 语义），将其正名为中性/告警物理遥测并严格区分 `null`（`—`）与 `0`。
2. **纠偏 Phase 7 幻觉与 Windows 脚本路径**：撤回 `AIR-GAPPED · LOCAL LLM READY` 与虚构 `Local 35B-MoE` 节点（保持 `NO MODEL AT RUNTIME`），并将 E2 的目标运维脚本从不存在的 `deploy/aiom/` systemd 修正为 `deploy/aiom/setup_aion_web.ps1`。
3. **解决 `1440×900` 空间数学悖论**：验证指出若在 `1384px` 宽度上强加 `62%:38%` 常驻分栏，左栏表格仅余 `~858px` 会再次溢出；故收敛为 **`Fleet` 独占全宽 `1384px` + 按需 `440px` `DeviceDrawer`**。
4. **打通缓存与状态机断点**：淘汰冗余的后端 E1（`spark_7d`），规定复用 `api.timeline(date, 30)` 会话缓存前端切片 14 日；补齐 `DeckProvider` 状态机、`setDate` 保留 `searchParams`、`useResource.retry()`、Demo `withheld_exports` 扣留态、`base.css` `font-feature-settings` 清理、以及“**每个切片强制 `npm run build` 更新 `frontend/dist/*`**”。

### 已拍板锁定的 5 项决策（2026-12-01 用户确认）

| 决策编号 | 取舍议题 | 终选定案 |
| :--- | :--- | :--- |
| **D1** | **视觉与布局终选方案** | **方向 A+B 精简融合版**：Calibrated Obsidian 色板 + `56px` 窄导轨 + 全宽 `Fleet` + 全站统一 `DeviceDrawer`（`j`/`k`/`Esc`） |
| **D2** | **`/` 入口与 `Gate.tsx` / `Landing.tsx` 去留** | **`/` 与 `/home` 重定向直达 `/deck`**，在 Slice 2 直接删除 `Gate.tsx` 与 `Landing.tsx` |
| **D3** | **`W` 键大屏值守模式** | **直接取消 `W` 模式与 30s 轮巡**（投屏直接使用浏览器原生 `F11`） |
| **D4** | **`06 设备档案（Device.tsx）` 交互形态** | **单页区块重排**（删去宽装饰条形码、故障与物理遥测置顶，**100% 保留浏览器原生 `Ctrl+F`**） |
| **D5** | **离线字体选型 & `Slice 4B` 边界** | **2 套本地 SIL OFL `.woff2`（`Atkinson Hyperlegible` + `B612 Mono`）**，并将 `Slice 4B`（门禁/脱敏/脚本）拆至 **`LAN-163`** |
