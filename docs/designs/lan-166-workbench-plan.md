# LAN-166 夜巡 · 工作台硬化 — 切片实施计划

> **状态**：仅规划（PLAN），已按 Claude 审阅意见修订（2026-12-02，见 §5），待确认后在独立 `git worktree` 按切片逐 PR 实施。
> **基线提交**：`main` @ `bc9ccbe`（`LAN-164` PR #131 与总览排版稿 PR #132 均已合入）。
> **输入基线**：Linear `LAN-166` · [DESIGN.md](../../DESIGN.md) · [PRODUCT.md](../../PRODUCT.md)（D1–D4、D8） · [yexun-overview.html](./mockups/yexun-overview.html) · [lan-162-upgrade-proposal.md](./lan-162-upgrade-proposal.md) · [docs/reporting.md](../reporting.md) · [docs/designs/yexun-brand.md](./yexun-brand.md)。

---

## 1. 目标与工程硬约束

解决夜巡工作台（`/deck/*`）在日常运维中的三类核心问题：**入口过深与首屏双倍请求瀑布流**、**`1440×900` 下的表格溢出与次级页面裁切**、**总览信息层级倒置与结论/KPI 数字矛盾**，同时零后端改动激活已有只读沉睡字段，确保所有实心徽标达到 WCAG AA（≥ 4.5:1）且 `impeccable detect` 全仓归零。

### 硬边界（不做与铁律）

- **不改后端 API 与风险规则**：不修改 `src/aion/` 下的接口契约、`docs/reporting.md` 的 P0–P3 规则或 `aion.health`；不在前端自定 P0–P3 等级或扣分；无简报（`fleet.analysis === null`）时不显示风险等级胶囊，不做风险研判。
- **稿件不是数据规格**：`docs/designs/mockups/yexun-overview.html` 的示例数据与文案仅作排版结构参考，所有字段严格以 `/api/fleet`、`analysis`、`runs`、`timeline`、`days` 为准。
- **不做 `/wall`（`LAN-165`）、不改品牌底座（`LAN-164`）、不改 Python 门禁（`LAN-163`）**。
- **禁用项**：禁止 CSS `zoom`（同步清除 `responsive.css` 中残留的 `zoom: 1.2 / 1.5`）；工作台禁用全局 `100dvh; overflow: hidden` 锁滚动，完整保留 `Ctrl+F`；不引入 HUD、`W` 值守模式、战术图标或声呐/表盘装饰；禁止外链资源（`CSP: default-src 'self'`，`assetsInlineLimit: 0`）；`frontend/dist/*` 不得出现大写 `AION` 或 `AXION`（`tests/test_cockpit_frontend.py` 强门禁）。
- **机械扫描基线**：`impeccable detect --scope layout frontend/src` 当前 `0` 项；全量 `./.impeccable/run.sh detect frontend/src --json` 仅剩 **4 项 `codex-grid-background`**（`components.css:224` `.ruler`、`gate.css:13` `.gate-grid`、`pages.css:11` `.landing-grid`、`v3.css:533` `.l-core::before`）；另查出 `responsive.css:19-33` 残留 `zoom: 1.2 / 1.5`，将在 Slice 1 一并清除。
- **协作与 Git 规则**：
  - 在独立 `git worktree` 中按切片拉分支工作，不改动主目录 `/Users/lan-io/项目/ai-om-platform`。
  - **PR 标题与 Commit 标题一律不写旧父票号**（统一归属 `LAN-166`）。
  - 切片 PR 1–3 正文写 `Part of LAN-166`；仅最后一片 PR 4 正文写 `Fixes LAN-166`。
  - 每个修改 `frontend/` 的 PR 必须同步运行 `cd frontend && npm run build` 并提交更新后的 `frontend/dist/*`。
  - 每个 PR 合并前留给 Claude 审查。
  - **解释器**：worktree 里没有 `.venv`，也不得另建。pytest / pyright / markdown lint 一律用主目录解释器 `/Users/lan-io/项目/ai-om-platform/.venv/bin/python`，pyright 加 `--pythonpath` 指向同一解释器（本文各切片「回归测试范围」已按此书写）。
  - **文档同步（`AGENTS.md`「文档同步与写入预算」）**：Slice 1 在 `PROGRESS.md` §1 登记 LAN-166（≤ 5 行：目标、边界、当前切片、下一步），并在 `CHANGELOG.md` `[Unreleased]` 顶部开一条 LAN-166 条目；Slice 2、3 只更新 §1 的「当前切片 / 下一步」并在同一 CHANGELOG 条目追加一行；Slice 4 从 §1 移出、§2 加一行，CHANGELOG 条目补验证结果（全条 ≤ 15 行）。测试数、哈希等细节写 PR 描述，不写 `PROGRESS.md`。
  - **本计划文件**随 Slice 1 PR 一并提交（目前只在主目录、未入库）。
  - **Slice 1 与 Slice 2 须紧挨着合并**：Slice 1 移除侧栏 `RailChain` 后，到 Slice 2 页头四站轨道上线前，界面上看不到夜间流水线。

### `wip/lan-162-tactical` 定向挑拣清单（严禁整体合并）

经 `git diff --stat main..wip/lan-162-tactical` 逐文件核查，仅从票里点名的 4 个文件定向挑拣有效逻辑，其余文件一律忽略：

| 文件 | 归属切片 | 保留（取） | 剔除 / 改写（舍） |
| --- | :---: | --- | --- |
| `frontend/src/state.tsx` | Slice 1 | URL 合法 `?date=` 直发请求、否则等 `/api/days` 返回 `latest ?? localToday()`、`setDate()` 原地保留筛选参数、启动态 `Loader` / `ErrorNote(onRetry)` | 删除 `Theme`/`toggleTheme` 过渡桩、`data-theme` 副作用与旧品牌注释 |
| `frontend/src/components/DeviceDrawer.tsx` | Slice 3 | 原生 `<dialog>`、`showModal()`、`?inspect=<id>`、`j`/`k`/`Esc`、404/加载/重试态、14 日趋势 | 彻底移除 `TacticalIcons`（三环仪表 `ReactorDial`、48 口面板 `SwitchFaceplate`、`RoleGlyph`、`RiskCodeGlyph`、`SeverityChevron`）、声呐文案与 `tactical.css` 类名；改用标准 `ui.tsx` 组件；修正 `error_in_sum`/`error_out_sum` 误用 `?? 0`（改为严格区分 `null` 与 `0`） |
| `frontend/src/pages/Fleet.tsx` | Slice 3 | URL `searchParams` 读写骨架（`q`/`vendor`/`role`/`status`/`view`/`inspect`）与 9 列复合表结构 | 移除 `TacticalIcons` 及“兵种/刀片墙/TARGET LOCK”文案；补齐 `CPU/MEM Δ`、原始误码、`power.supplying` 中性显示、`clock_unreliable`/`unevaluated` 警示与复用 `api.timeline(date, 30).slice(-14)` 14 日微条 |
| `frontend/src/pages/Risks.tsx` | Slice 3 | `R0` 语义多色条思路、`DeviceDrawer` 接入与行内检视 `<button>` | 移除 `TacticalIcons`；“日报”→“拂晓简报”；**补齐 `tab`/`sev`/`code`/`q` 写入 URL**（`wip` 中仍为 `useState`）；行展开改用语义 `<button aria-expanded>` |
| **禁止挑选** | — | — | `TacticalIcons.tsx`、`tactical.css`、`Overview.tsx`、`Shell.tsx`（含 `hud`）、`AionCore.tsx`、旧字体 |

---

## 2. 总览重排布局评估（`impeccable layout` · Operate 模式）

在设计总览切片（Slice 2）之前，按 `impeccable` `layout` 规程完成了双路隔离评估：

1. **视觉与结构实测（Assessment 1）**：在项目本地 `chrome-devtools-local`（Edge `--isolated`）中打开 `docs/designs/mockups/yexun-overview.html`，切换右下角稿件控件遍历 **6 台演示 / 22 台生产** × **有风险 / 无风险 / 无简报** × **`1440×900` / `1920×1080` / `2560×1440` / `390×844`（mobile emulate）**，核查盒模型与截图渲染。
2. **机械扫描（Assessment 2）**：运行 `impeccable detect --json --scope layout frontend/src` 与全量 `./.impeccable/run.sh detect frontend/src --json`，并复算全部实心徽标 WCAG 对比度。

### 2.1 七维度布局评估结论（Assessment 1）

| 维度 | 实测证据（稿件 + 现状对比） | 评估结论与落地修正项 |
| --- | --- | --- |
| **Reading order（阅读序 / 眯眼测试）** | `1440×900`（`22 台/有风险`）：`head(82px) + brief(405px) + kpis(130px) = 617px`，三栏内「结论句 → 今日需处理 P0–P2 → 30 日健康率 74%」主次极清；现状 `Overview.tsx` 总高 `3708px` 且处置建议压在 `3313px`。 | **修正 L1（压紧首屏高度预算）**：稿件中 5 条待办将 `.brief` 撑到 `405px`，使 `1440×900` 下设备矩阵仅露顶边 `16px`。落地时将待办行内边距微收至 `8px 0`（上限 `5` 条，不足 `4` 条时由 P3 补位至 `4` 条），把 `.brief` 控在 `320–360px`，让 `1440×900` 首屏露出更多首排故障设备卡片核心读数。 |
| **Grouping（分组与亲密性）** | 结论/待办/健康率共用一个 `.brief` 外框以 `1px` 细线分割，KPI 五格连体排布，A3 冗余面板删除后状态分布条并入矩阵标题，不再用重复卡片盒子补偿分组。 | **保持三段连体结构**，但需在真实实现中将结论句「涉及 N 台」与 KPI「风险设备」绑定到同一函数 `riskDeviceCount(fleet)`，避免同一视野内两组相邻数字矛盾。右栏「P0–P2 设备」只统计已巡检设备，与含采集失败设备的风险设备 KPI 口径不同，标签必须写明「已巡检中 P0–P2」，否则读者仍会看成矛盾。 |
| **Rhythm（节奏与留白）** | 4px 基数间距（`--s2: 8px` 卡片内、`--s6: 24px` 区段间、`--s8: 32px` 水平留白）节律清晰；但超宽屏（`1920/2560`）下 6 台演示暴露出右侧空列。 | **修正 L2（超宽屏列数与 6 台留白）**：稿件无 `max-width`，实测 `2560×1440` 下 `.board` 达 `11` 列（6 台演示右侧空 `5` 格），`1920×1080` 达 `8` 列（6 台右侧空 `2` 格）。产品保留 `.page { max-width: var(--content-max, 1760px) }`（移除 CSS `zoom`），并对矩阵区分数量：当 `4 <= shown.length <= 6` 且 `role === "all"` 时用 `repeat(auto-fit, minmax(220px, 1fr))` 铺满单行；其余情况（`> 6` 或筛选后 `<= 3`）用 `repeat(auto-fill, minmax(220px, 1fr))`，防止 1–3 张卡片被拉成超宽横条。 |
| **Structure（结构与真实数据适配）** | 稿件四站轨道 `.track` 在 `1440`（`448px`）与 `390`（`358px`）均零溢出；`无风险(calm)` 态用 `.calm` 一行说明+P3 补位替代空表；`无简报(noreport)` 收成两栏无空栏。 | **修正 L3（无简报态真实数据纪律）**：稿件在 `noreport` 下 30 日曲线误用 `m.rate ?? 70` 画了假折线、风险 KPI 副行仍显示 `P0 0 · P1 0 · P2 0 · P3 0`。产品实现中：① `timeline` 缺失简报日必须传 `null` 留断点；② 无简报时风险 KPI 显示 `—` 且副行写 `无简报 · 不研判`；③ 无简报时不显示风险等级胶囊，卡片直接展示后端 `card.status`（无 `risk_level` 不渲染 `Sev`）。 |
| **Density（密度与信息预算）** | 22 台在 `1440` 为 6 列×4 行（余 2 格）、`1920` 为 7–8 列×3 行；总览下半部分「趋势两栏 + 物理层/备份/批次三栏 + 处置建议两列」总高约 `2300–2500px`，显著优于现状 `3708px`。 | **修正 L4（激活沉睡字段不增行高）**：在设备矩阵卡片内仅以紧凑行内微标激活沉睡字段（`stack.members > 1` 贴在角色旁、`headroom_ratio >= 75%` 着色温度、`error_in+out > 0` 在底栏 `IF` 旁显式加 `ERR N` 琥珀标、区分 `null` 与 `0`、`alarms.outcome === "unevaluated"` 用紫标 `N/E`、`clock_unreliable` 加警示标），维持单卡最小高度 `~150px` 不膨胀。 |
| **Adaptation（多宽度自适应）** | 实测 `1440×900`、`1920×1080`、真实 `390×844`（mobile emulate）均达到 `docScrollW <= innerW`（零整页水平溢出）；但发现 3 处断点隐患。 | **修正 L5（56px 侧栏收起态文字裁切）**：截图可见稿件 `.rail` 收起为 `56px` 时，左下角 `.rail-foot` 的 `READ-ONLY` / `LOCAL` 被硬裁成半截 `REA` / `LOC`。落地时收起态隐藏所有展开文字（`opacity: 0; pointer-events: none`），底部仅保留状态圆点与锁定按钮。　**修正 L6（矩阵标题 `.sec` 与 `.legend` 挤压）**：8 种状态并存时 `.legend` 与 `.distro` 在 `1280–1440px` 易互相挤压，改为 `<= 1360px` 允许 `.legend` 自然折至次行左对齐。　**修正 L7（390px 角色筛选条触控与滚动提示）**：`390px` 下 `.filters` 水平可滚（`822px / 358px`），将移动端芯片高度提至 `36px` 并增加右侧淡出遮罩，防止误判为截断。 |
| **Extremes（极端值与空/错态）** | 长主机名、空数据日（`no_data`）、无前日基线（`trend.available === false`）、Demo 扣留 `registration.xlsx`、网络报错。 | **修正 L8**：所有主机名/问题句/备份变更设备名强制 `min-width: 0; overflow: hidden; text-overflow: ellipsis`；空数据日保留独立 `NO DATA FOR THIS DAY` 空态；无前日基线时「较前日变化」栏渲染 `无前日基线` 而非空白；Demo 扣留态在四站轨道 04:15 站与备份/导出区明确标注 `演示不发布`。 |

### 2.2 机械扫描与实心徽标 WCAG AA 对比度核查（Assessment 2）

- `impeccable detect --json --scope layout frontend/src`：**`0` 项**。
- `./.impeccable/run.sh detect frontend/src --json`：**`4` 项 `codex-grid-background`**（`components.css:224` `.ruler`、`gate.css:13` `.gate-grid`、`pages.css:11` `.landing-grid`、`v3.css:533` `.l-core::before`），全部在 Slice 1 彻底清零。
- `responsive.css:19-33` 残留 `@media (min-width: 2200px) { zoom: 1.2 }` 与 `min-width: 3000px { zoom: 1.5 }`，必须在 Slice 1 删除。
- **实心徽标（`.sev` / `.pill.solid`）精确对比度复算**：

按 WCAG 2.x 相对亮度公式重算（2026-12-02 审阅更正；原表数字有误，结论不变）：

| 状态 / 等级 | 背景色 Token | 旧文字色（对比度） | 新文字色（对比度） | 结论 |
| --- | --- | --- | --- | --- |
| `P0` / `critical` / `CRITICAL` | `#ff453a` | `#fff`（3.41:1 ❌） | **`#08090c`（5.84:1 ✅）** | 改深色字 |
| `collect_failed` | `#e64d8c` | `#fff`（3.62:1 ❌） | **`#08090c`（5.50:1 ✅）** | 改深色字 |
| `P1` / `warning` / `HIGH` | `#ff6a2b` | `#08090c`（6.97:1 ✅） | `#08090c`（6.97:1 ✅） | 保持 |
| `P2` / `MEDIUM` | `#f0b429` | `#08090c`（10.68:1 ✅） | `#08090c`（10.68:1 ✅） | 保持 |
| `parse_warning` | `#a389f4` | `#fff`（2.82:1 ❌） | **`#08090c`（7.06:1 ✅）** | 改深色字 |
| `P3` / `info` | `#5494f7` | `#fff`（3.02:1 ❌） | **`#08090c`（6.60:1 ✅）** | 改深色字 |
| `healthy` / `LOW` / `ok` | `#2d8a61` | `#fff`（4.27:1 ❌） | **`#08090c`（4.66:1 ✅）** | 改深色字（余量最小，今后不得调暗此色） |
| `not_run`（低亮度中性） | `#686d78` | `#fff`（5.19:1 ✅） | **`#f2f1ec`（4.59:1 ✅）** | 保留浅色字（深色字仅 3.84:1 ❌） |
| `no_data` / `none`（低亮度中性） | `#313640` | `#fff`（12.12:1 ✅） | **`#f2f1ec`（10.72:1 ✅）** | 保留浅色字（深色字仅 1.64:1 ❌） |

`.sev` 无 `data-s` 时回落底色 `--ink-4`（`#4b4f59`）：浅色字 `#f2f1ec` 为 7.25:1 ✅，深色字 `#08090c` 仅 2.43:1 ❌。因此回落态必须与 `not_run` / `no_data` 一样保持浅色字，不能套用默认深色字。

### 2.3 Spatial Thesis（总览页空间主张）

- **主任务路径**：早班值班员打开 `/deck` → 1 秒扫读页头四站轨道确认昨晚流水线是否完整 → 扫读三栏简报（全局定性 → 前 5 条 P0–P2 待办 → 30 日健康率锚点）→ 扫读 5 格 KPI 信号灯 → 下滑进入按严重度置顶的设备矩阵（用角色芯片收窄范围）→ 需要深度回溯时看下半部 30 日曲线/日变化、三栏物理与采集面、两列处置建议。
- **聚合与分离**：取消按角色强制分行的“整行留白”旧结构，将角色转为筛选芯片并把状态分布条并入矩阵标题；删除与矩阵分布重复的 `A3 设备结论` 面板；保持自然文档流，绝不嵌套内部滚动陷阱。
- **数据真相原则**：全部数字与状态严格源自 `/api/fleet`、`analysis`、`runs`、`timeline`、`days`；`analysis === null` 时无风险等级、无扣分、无假折线、无 `0` 占位。

---

## 3. 范围 1–11 与四切片（4 PR）映射总览

```mermaid
flowchart LR
  S1["Slice 1 (PR 1/4)<br/>底座：范围 1, 2, 3, 10, 11<br/>Part of LAN-166"] --> S2["Slice 2 (PR 2/4)<br/>总览重排：范围 8, 9 + 7(总览)<br/>Part of LAN-166"]
  S2 --> S3["Slice 3 (PR 3/4)<br/>分诊工作台：范围 4, 5 + 7(Fleet/Drawer)<br/>Part of LAN-166"]
  S3 --> S4["Slice 4 (PR 4/4)<br/>次级页收口与结项：范围 6 + 7(Device)<br/>Fixes LAN-166"]
```

| LAN-166 范围编号 | 范围摘要 | 落地切片 |
| :---: | --- | :---: |
| **1** | 首屏请求修复（合法 `?date=` 直发，否则等 `/api/days`）、`useResource.retry()`、`ErrorNote` 重试、`setDate()` 保留筛选 | **Slice 1** |
| **2** | `/` 与 `/home` 直达 `/deck`，删除 `Gate.tsx`、`Landing.tsx`、`gate.css` 及对应死样式 | **Slice 1** |
| **3** | 侧栏收窄至 `56px`，悬停/聚焦/锁定展开 `216px` 不挤压主区（并移除 `responsive.css` CSS `zoom`） | **Slice 1** |
| **4** | `Fleet` 收成 9 个复合列（`1440×900` 零横向溢出）；`Risks` 修 `R0` 语义多色与键盘可达 | **Slice 3** |
| **5** | 共享 `DeviceDrawer`（`440px`、`?inspect=<id>`）全站复用；`q`/`vendor`/`role`/`status`/`sev`/`code`/`tab`/`inspect` 写入地址栏；`j`/`k`/`Enter`/`Esc` 键盘流 | **Slice 3**（总览 `role` 写地址栏在 **Slice 2** 先行落地） |
| **6** | `Device` 单页重排（删宽条形码、故障与遥测置顶）；`Timeline` / `Operations`（含 Demo 扣留修复）/ `Architecture` 1080p & 1440p 不裁切 | **Slice 4** |
| **7** | 8 项沉睡字段按严格语义激活（`headroom_ratio`、`error_in/out_sum` 区分 `null`/`0` 不自定 P 级、`power.supplying` 中性、`stack.members > 1`、`clock_unreliable` / `unevaluated`、`continuing`、`memory_delta`、14 日微条） | 按页面归属分摊于 **Slice 2**（总览）、**Slice 3**（Fleet / Drawer）、**Slice 4**（Device） |
| **8** | 总览按排版稿重排（三栏/无简报两栏、连续严重度矩阵+角色芯片、删 A3 并入分布条、页头四站轨道、下半部分趋势两栏/三栏物理与采集/两列处置建议） | **Slice 2（独立一片）** |
| **9** | 修复结论句「涉及 N 台」与风险设备 KPI 矛盾（统一 `riskDeviceCount(fleet)`：主口径为 `a.risks` 按 `device_id` 去重，回退 `day.counts.risk_total`，再缺失显示 `—`，不得显示 `0`；不再读 `counts.risk_devices`） | **Slice 2（独立一片）**；`Architecture` / `Timeline` 同口径收口在 **Slice 4** |
| **10** | 实心徽标统一深色字 `#08090c`（`not_run`/`no_data` 深灰底保持 `#f2f1ec`），全量 ≥ 4.5:1，同步更新 `DESIGN.md` | **Slice 1** |
| **11** | 清除 `impeccable detect` 全部 4 处 `codex-grid-background`（`components.css`、`gate.css`、`pages.css`、`v3.css`） | **Slice 1** |

---

## 4. 逐切片详细实施计划

### Slice 1（PR 1/4）：工作台底座 — 首屏请求修复、去冗余入口、56px 窄侧栏、实心徽标 AA 与 detect 清零

- **覆盖范围**：LAN-166 范围 **1、2、3、10、11**
- **Worktree 与分支**：`../ai-om-platform-lan-166-s1` · 分支 `feat/lan-166-shell-foundation`（基于最新 `main`）
- **PR 元信息**：
  - PR 标题示例：`feat(cockpit): fix initial fetch waterfall, narrow 56px rail, remove gate/landing, and pass AA/detect`
  - PR 正文末尾：`Part of LAN-166`

#### 文件边界（Exact Allowlist）

- **Delete**：
  - `frontend/src/pages/Gate.tsx`
  - `frontend/src/pages/Landing.tsx`
  - `frontend/src/styles/gate.css`
- **Modify**：
  - `frontend/src/api/client.ts`
  - `frontend/src/state.tsx`（定向挑拣 `wip/lan-162-tactical:frontend/src/state.tsx` 有效部分并清理旧桩）
  - `frontend/src/App.tsx`
  - `frontend/src/main.tsx`（移除 `./styles/gate.css` 导入）
  - `frontend/src/components/ui.tsx`（`ErrorNote` 接 `onRetry`）
  - `frontend/src/components/Shell.tsx`（56px/216px 窄侧栏 + 锁定 toggle + 移除 `/home` 链接与 `RailChain`）
  - `frontend/src/pages/Overview.tsx`、`Fleet.tsx`、`Risks.tsx`、`Timeline.tsx`、`Operations.tsx`、`Device.tsx`（仅将各页 `<ErrorNote error={...} />` 接入 `onRetry={...retry}`，不改页面布局）
  - `frontend/src/styles/tokens.css`（`--rail-w: 56px`、`--rail-open: 216px`、`--top-h: 48px`、`--badge-ink: #08090c`）
  - `frontend/src/styles/components.css`（56px/216px 窄侧栏非回流 overlay + 固定引脚态、收起态隐藏展开文本防 `REA`/`LOC` 裁切、实心徽标 `#08090c` + `not_run`/`no_data` 例外 `#f2f1ec`、移除 `.ruler` 渐变网格）
  - `frontend/src/styles/pages.css`（删除 `.landing` / `.landing-grid` / `.l-*` 死样式）
  - `frontend/src/styles/v3.css`（删除 `.l-core` / `.l-how` / `.l-pulse` / `.rail-chain` 等死样式）
  - `frontend/src/styles/responsive.css`（删除 `@media (min-width: 2200px / 3000px)` 的 `zoom: 1.2 / 1.5` 与 `.l-*` 死样式；保持 `<= 900px` 底部 tab dock）
  - `DESIGN.md`（补充 Semantic Status Roles 实心徽标对比度规则：所有语义实心色统一 `#08090c` 深色字，深灰中性底 `not_run`/`no_data` 及 `--ink-4` 回落底用 `#f2f1ec`）
  - `frontend/dist/*`（`npm run build` 产物）
  - `PROGRESS.md`（§1 登记 LAN-166，≤ 5 行）
  - `CHANGELOG.md`（`[Unreleased]` 顶部开 LAN-166 条目，技术英文）
  - `docs/designs/lan-166-workbench-plan.md`（本计划，随本片入库）

#### 改动要点

1. **首屏请求与重试（范围 1）**：
   - `client.ts`：`Resource<T>` 增加 `retry: () => void`；调用 `retry()` 时先 `cache.delete(url)` 再递增 `nonce` 触发重拉。
   - `state.tsx`：URL `?date=YYYY-MM-DD` 合法时立即透传 `date`；否则当 `days.loading` 时渲染居中 `<Loader text="读取巡检日期索引" />` 阻断子路由发 `localToday()` 废请求；当 `!validParam && days.error && !days.data` 时渲染 `<ErrorNote error={days.error} onRetry={days.retry} />`；索引就绪后解析 `days.data?.latest ?? localToday()`（空数据仓 `latest === null` 正常回落渲染 `NO DATA FOR THIS DAY`）。
   - `state.tsx`：`setDate(next)` 基于 `new URLSearchParams(location.search)` 原地仅覆盖 `date`，保留所有筛选与 `inspect` 参数；`link(path, d)` 仅带 `?date=...` 避免跨模块串扰。
   - `ui.tsx`：`ErrorNote` 接受可选 `onRetry?: () => void`，渲染显式「重试」按钮。
2. **入口收敛（范围 2）**：
   - `App.tsx`：`/` 与 `/home` 使用辅助组件 `<RedirectToDeck />` 执行 `<Navigate to={{ pathname: "/deck", search: location.search }} replace />`；`NotFound` 返回链接改为 `/deck`。
   - `Shell.tsx`：品牌 Logo、面包屑根节点与移动端更多抽屉中指向 `/home` 的链接全部改为 `/deck`。
3. **56px 窄侧栏（范围 3）**：
   - 桌面端 `.shell` 主列始终占 `grid-template-columns: var(--rail-w) minmax(0, 1fr)`（默认 `56px`；当用户点击「锁定侧栏」持久化至 `localStorage("yexun-rail-pinned")` 时可切换为 `216px`，悬停/键盘 `:focus-within` 展开 `216px` 时通过 `position: fixed / z-index` 浮层展开，**不触发主内容区回流挤压**）。
   - 收起态仅显示 `28px` `<YexunMark />`、两位模块序号 `00`–`05`（带 `title` / `aria-label`）和底部健康状态圆点 + 展开/锁定按钮；展开态淡入完整 `<YexunLockup compact />`、中文模块名、快捷键提示与底部 `MODE / DATA / MODEL / LOCAL` 读数（杜绝 `REA`/`LOC` 半截裁切）。
   - 删除 `Shell.tsx` 中的 `RailChain`（夜间流水线在 Slice 2 迁至总览页头右侧四站轨道；`lib/chain.ts` 保留不动）。
4. **实心徽标对比度与 `detect` 清零（范围 10–11）**：
   - `components.css`：`.sev` 和 `.pill.solid` 默认 `color: var(--badge-ink)`（`#08090c`），仅 `.pill.solid[data-s="not_run"]`、`.pill.solid[data-s="no_data"]`、`.pill.solid[data-s="none"]` 以及无 `data-s` 的 `.sev`（回落底 `--ink-4`）设 `color: var(--ink)`（`#f2f1ec`），全量达到 WCAG AA ≥ 4.5:1。
   - 删除 `components.css:224` `.ruler` 渐变底纹以及全部 Landing/Gate 网格背景，使 `impeccable detect` 达到 **0 findings**。

#### 回归测试范围

- `cd frontend && npm run build`（含 `tsc --noEmit`，0 errors）
- `DO_NOT_TRACK=1 IMPECCABLE_LIVE_COPY_AGENT=off ./.impeccable/run.sh detect frontend/src --json` → `[]`（0 findings）
- `/Users/lan-io/项目/ai-om-platform/.venv/bin/python -m pytest tests/test_cockpit_frontend.py tests/test_cockpit_offline_runtime.py tests/test_cockpit_code_labels.py tests/test_cockpit_api.py`
- `/Users/lan-io/项目/ai-om-platform/.venv/bin/python -m pyright --pythonpath /Users/lan-io/项目/ai-om-platform/.venv/bin/python src scripts tests`（0 errors）
- `/Users/lan-io/项目/ai-om-platform/.venv/bin/python scripts/lint_markdown.py`（检查 `DESIGN.md`）

#### 浏览器截图与验收清单

- 启动本地 `serve_cockpit_api.py`（挂载预览数据集 + 空目录测试），用 `chrome-devtools-local` 验证：
  1. **网络瀑布流验收**：首次访问 `http://127.0.0.1:<port>/` 自动重定向至 `/deck`，Network 面板确认 `/api/fleet` **仅请求 1 次**；携带 `?date=YYYY-MM-DD` 直开时并发请求不阻塞。
  2. **56px/216px 窄侧栏截图**：`1440×900` 与 `1920×1080` 下截收起态（确认无 `REA`/`LOC` 裁切、主区宽 `1384px`）与悬停/锁定展开态（确认不挤压主区）；`2560×1440` 确认无 CSS `zoom` 变形；`390×844` 确认底部 6 格 tab bar 正常且 `scrollWidth <= innerWidth`。
  3. **五态中的 3 态首验**：空数据仓渲染 `NO DATA FOR THIS DAY`；未知路由 404 可返回 `/deck`；断网/模拟 500 时 `ErrorNote` 展示「重试」按钮且点击后清除缓存重发请求。
  4. **实心徽标对比度核查**：核验 P0、采集失败、P1、P2、`parse_warning`、P3、`healthy` 实心徽标文字均为 `#08090c`，`not_run`/`no_data` 为 `#f2f1ec`。
  5. **安全与零外链**：0 Console error，0 外部网络请求。

---

### Slice 2（PR 2/4）：总览重排（独立一片）— 排版稿落地、结论/KPI 口径统一与总览沉睡字段

- **覆盖范围**：LAN-166 范围 **8、9** + 范围 **7（总览部分）**
- **前置依赖**：Slice 1 已合并（或基于 Slice 1 分支 rebase）
- **Worktree 与分支**：`../ai-om-platform-lan-166-s2` · 分支 `feat/lan-166-overview-layout`
- **PR 元信息**：
  - PR 标题示例：`feat(cockpit): redesign overview layout per mockup and unify risk device counts`
  - PR 正文末尾：`Part of LAN-166`；PR 描述附 `impeccable layout` 评估摘要 + `impeccable critique` 评分及修正项。

#### 文件边界（Exact Allowlist）

- **Modify**：
  - `frontend/src/lib/fleet.ts`（新增统一口径函数 `riskDeviceCount(fleet)`、修正 `errIn`/`errOut` 聚合统计 `errReportedDevices` 区分 `null` 与 `0`、补充 `psuSupplying` 与 `psuSupplyingKnown`、`headroomHot`、`roleCounts`）
  - `frontend/src/components/Fleetviz.tsx`（新增连续严重度排序网格 `OverviewBoard` 与紧凑 `OverviewCard`：按 `STATUS_ORDER` 排序、卡片显示角色标与激活的沉睡字段微标）
  - `frontend/src/pages/Overview.tsx`（完整按排版稿 + §2 布局评估重排）
  - `frontend/src/styles/pages.css`、`frontend/src/styles/v3.css`、`frontend/src/styles/responsive.css`
  - `frontend/dist/*`
  - `PROGRESS.md`（仅更新 §1 当前切片 / 下一步）、`CHANGELOG.md`（LAN-166 条目追加一行）

#### 改动要点与精确 API 字段映射

1. **页头与夜间流水线四站轨道（范围 8）**：
   - 左侧：`00 / 总览 · YYYY-MM-DD 周X · 规则引擎 · 只读` + 标题 `全网态势`。
   - 右侧：复用 `nightlyChain(fleet, dayRow)` 渲染 4 站轨道（`02:30 基础巡检` → `03:30 标准巡检` → `04:00 拂晓简报` → `04:15 登记表·索引`），点击跳转 `/deck/ops`。
   - 巡灯（`#ff6a2b`）停在最后一个 `done === true` 的站点；当采集有数据但 `fleet.analysis === null` 时，04:00 站标为 `.miss`（`--st-failed`）；Demo 扣留 `registration.xlsx` 时 04:15 站文案显示 `演示不发布`。
2. **结论区三栏 / 无简报两栏（范围 8、9）**：
   - **有简报（`a !== null`）**：三栏 `minmax(0, 1.05fr) minmax(0, 1.25fr) minmax(250px, 0.72fr)`（`<= 1180px` 中栏折至第二行，`<= 640px` 单列堆叠）：
     - **左栏（拂晓简报结论）**：`拂晓简报 · ${timeOf(a.generated_at)}` + `风险等级` 实心胶囊（取 `a.risk_level`，`DAY_RISK_LABEL`）；结论句「今日巡检 X/Y 台，…」与「规则研判 M 条风险，涉及 **N** 台」，**N 严格取 `riskDeviceCount(fleet)`**（缺失显示 `—`，绝不显示 `0`）；尾注显示 `较前日新增/消失` 与健康设备率；CTA 按钮 `查看风险台账 →`、`设备矩阵 ↓` + `规则引擎 · 不调用模型`。
     - **中栏（今日需处理 · P0–P2）**：从 `a.risks` 筛选 P0–P2 按严重度、再按新增/持续天数排序取前 **5** 条（不足 4 条由 P3 淡化补位至 4 条；无 P0–P2 时渲染一行 `.calm` 说明「今日无 P0–P2 风险」+ 最多 3 条 P3）。每行展示：等级 `<Sev />`、主机名 + 管理地址、问题摘要（`codeLabel(r.code)` + `r.problem`）、新增或持续天数（关联 `a.trend?.continuing` 补齐连续天数）；若 `r.clock_unreliable` 为真，附可键盘聚焦的时钟不可信小提示。底部链接 `全部 ${a.risks.length} 条 → 风险台账`。（本片点击行先跳 `/deck/device/${r.device_id}`，Slice 3 接入共享 `DeviceDrawer`。）
     - **右栏（健康设备率 · 30 日）**：大数字 `a.healthy_rate`（`null` 显示 `—`）、副行 `${healthyN}/${inspectedN} 台无 P0–P2 风险`、30 日迷你折线图（取真实 `timeline.series.map(s => s.healthy_rate ?? null)`，带 90% 参考虚线，无数据日断开不填默认值）、底部三指标：`较前日`（`healthDelta`）、`已巡检中 P0–P2`（`inspectedN - healthyN`，标签必须带「已巡检中」，与含采集失败设备的风险设备 KPI 区分口径）、`风险条目`（`a.risks?.length ?? "—"`）。
   - **无简报（`a === null`）**：自动收为两栏 `minmax(0, 1fr) minmax(250px, 0.72fr)`：
     - **绝不渲染风险等级胶囊**；左栏说明「今日采集已落盘 X 台，拂晓简报尚未生成」，提供 `查看采集作业 →` 与 `切到前一日`（若存在前一日）；
     - 右栏健康设备率大数字显示 `—`（「无简报，不计算」），底部三指标切换为真实采集计数：`采集成功` / `采集失败` / `未运行`。
3. **结论句与 KPI 口径统一（范围 9）**：
   - **根因**：`a.counts.risk_devices`（`risk_engine.py:680`）只统计 `inspected[]` 中 `outcome === "risk"` 的设备；采集失败的设备不进 `inspected[]`，却带 `collect_fail` 风险行（`risk_engine.py:252`）。因此只要有采集失败设备，`risk_devices` 就小于风险行涉及的设备数，演示数据的「3 条风险，涉及 0 台」只是其中最极端的情形。只修「为 `0`」的情形会留下「5 台 vs 7 台」这类部分矛盾。
   - 在 `frontend/src/lib/fleet.ts` 新增唯一真相函数 `riskDeviceCount(fleet): number | null`：
     - 当 `a === null` 返回 `null` → 两处均显示 `—`。
     - **主口径**：`a.risks` 为数组时，返回其 `device_id` 去重后的数量（空数组返回 `0`，此时确实无风险）。
     - **回退**：`a.risks` 缺失时取 `fleet.day.counts.risk_total`。它在 `index.py:533` 是 P0–P3 风险设备 id 的并集，属于设备数（不是风险条目数），与主口径同义。
     - 仍缺失返回 `null` 显示 `—`，**绝不回落为 `0`**。
     - **不再用 `a.counts.risk_devices`** 作为「风险设备」标签的数据源；同步替换 `Overview.tsx:160` 的 KPI 着色判断（改为 `(riskDeviceCount(fleet) ?? 0) > 0`）。
     - 验证：前端没有单测框架，不为此另建；在 PR 描述中给出 3 组手算核对（全部巡检成功 / 含采集失败设备 / `risks` 缺失回退）。
   - **5 格 KPI 条**：① 巡检覆盖（`inspected / inventory_total` + 状态格条 + 厂商统计）；② 风险设备（值 = `riskDeviceCount(fleet) ?? "—"`，有简报展示 P0–P3 叠条与计数，无简报展示空轨与 `无简报 · 不研判`）；③ 告警设备（有活跃告警台数 + 格条 + `ACTIVE N · 未评估 M`，`unevaluated` 显紫不判健康）；④ 资源超阈（有简报用 `a.counts.resource_high ?? "—"`，无简报统计实测 `cpu>=80 || mem>=80` 并在副标题注明「采集实测」不定级 + CPU/MEM 均值条）；⑤ 信号（4 盏灯：采集失败 / NTP 未同步 / 配置变更 / 解析待确认，无简报时解析待确认取 `devices.filter(d => d.parse_warning).length`）。
4. **删除 A3 并重排设备矩阵（范围 8 + 范围 7）**：
   - 删除原 `Panel idx="A3" title="设备结论"`；状态分布比例条（`.distro`）与状态图例并入 `01 设备矩阵` 标题区（`<= 1360px` 允许图例自然折行）。
   - **单张连续网格 + 角色筛选按钮**：按 `STATUS_ORDER` 再按 `device_id` 排序，不再按角色强制分行。角色筛选按钮组读写 URL `?role=<role>`（`"all"` 时删除键，`replace: true`）。
   - 网格自适应（落实 §2.1 修正 L2）：`4 <= shown.length <= 6 && role === "all"` 时用 `auto-fit` 铺满单行；其余用 `auto-fill, minmax(220px, 1fr)`。
   - 卡片激活沉睡字段（范围 7）：卡片头部标注角色与堆叠标（仅 `(card.stack?.members ?? 0) > 1` 显示 `[CSS×2]`）；温度按 `headroom_ratio` 着色（`>= 0.85` 橙、`>= 0.75` 琥珀、`abnormal > 0` 红，`null` 仅显示 `${max_c}°`）；底部 `IF up/total` 在 `(error_in_sum ?? 0) + (error_out_sum ?? 0) > 0` 时附加琥珀微标 `ERR N`（`null` 不算 0，不标 P 级不扣分）；`ALM` 遇 `outcome === "unevaluated"` 显示紫色 `N/E`；`clock_unreliable === true` 时 `NTP` 旁加可聚焦警示提示。
5. **下半部分（范围 8 + 范围 7）**：
   - `02 趋势与变化`：两栏 `2fr : 1fr`——左为 30 日健康设备率（真实 `LineChart` + `Columns` 叠柱，点击切日）；右为「较前日变化」（含新增、消失、激活 `continuing` 持续计数/摘要）+ 资源变化最大紧凑视图支持 `[CPU Δ]` / `[MEM Δ]` 切换（激活 `memory_delta`）。
   - `03 物理层与采集面`：三栏 `repeat(3, 1fr)`——① 电源与风扇（槽位格条 + 中性显示 `供电 ${psuSupplying}/${psuPresent}`，不误判 Huawei `NotSupply` + 最高温与 `hottest` 传感器）；② 配置备份（已备份台数、变更设备名、`backup_summary`）；③ 采集批次（`basic` / `standard` 窗口与成功率、命令成功数、原始输出体积 + `详情 → /deck/ops`）。
   - `处置建议`：独立通栏面板，桌面两列列表（`<= 900px` 单列），无简报时明确提示「无拂晓简报，没有处置建议」。

#### 回归测试范围

- `cd frontend && npm run build` & `impeccable detect`（0 findings）
- `/Users/lan-io/项目/ai-om-platform/.venv/bin/python -m pytest tests/test_cockpit_frontend.py tests/test_cockpit_offline_runtime.py tests/test_cockpit_deck.py tests/test_cockpit_quality.py`
- `/Users/lan-io/项目/ai-om-platform/.venv/bin/python -m pyright --pythonpath /Users/lan-io/项目/ai-om-platform/.venv/bin/python src scripts tests`

#### 浏览器截图与验收清单（LAN-166 验收 6 & 7）

1. `1440×900` 与 `1920×1080` 下各截 **6 台演示**、**≥20 台（22 台）**、**无简报态**（共 6 组），外加 `2560×1440` 与 `390×844`；确认无整行或整栏空白。
2. 结论句「涉及 N 台」与 KPI「风险设备」数值 100% 一致（6 台与 22 台均核对）。
3. 点击角色筛选芯片后地址栏写入 `?role=...`，刷新保持筛选；无简报态下顶部与结论区均不出现风险等级胶囊，健康率与风险设备均显示 `—`；`[CPU Δ]` / `[MEM Δ]` 切换正常。
4. 0 Console error、0 外部请求；PR 描述附 `impeccable layout` 核查与 `critique` 评分及修正项。

---

### Slice 3（PR 3/4）：高频分诊工作台 — 9 列零溢出 Fleet、语义化 Risks、共享 `DeviceDrawer` 与地址栏同步

- **覆盖范围**：LAN-166 范围 **4、5** + 范围 **7（Fleet / Drawer 沉睡字段）**
- **前置依赖**：Slice 2 已合并
- **Worktree 与分支**：`../ai-om-platform-lan-166-s3` · 分支 `feat/lan-166-triage-workbench`
- **PR 元信息**：
  - PR 标题示例：`feat(cockpit): add 9-column Fleet, URL-synced filters, semantic Risks, and shared DeviceDrawer`
  - PR 正文末尾：`Part of LAN-166`

#### 文件边界（Exact Allowlist）

- **Create**：
  - `frontend/src/components/DeviceDrawer.tsx`（从 `wip/lan-162-tactical` 清洗挑拣）
- **Modify**：
  - `frontend/src/pages/Fleet.tsx`（挑拣 `wip/lan-162-tactical` URL 同步骨架并按提案 §5.2.4 落地 9 列复合表）
  - `frontend/src/pages/Risks.tsx`（挑拣 `wip/lan-162-tactical` 语义色与抽屉接入，补全 `tab`/`sev`/`code`/`q` 写入 URL 及键盘可达展开按钮）
  - `frontend/src/pages/Overview.tsx`（设备矩阵卡片与今日需处理行接入共享 `DeviceDrawer` `?inspect=<id>`）
  - `frontend/src/components/Shell.tsx`（`isEditableTarget` 与 `Esc` 优先级栈）
  - `frontend/src/styles/components.css`、`frontend/src/styles/pages.css`、`frontend/src/styles/responsive.css`
  - `frontend/dist/*`
  - `PROGRESS.md`（仅更新 §1 当前切片 / 下一步）、`CHANGELOG.md`（LAN-166 条目追加一行）

#### 改动要点

1. **共享 `DeviceDrawer`（440px，原生 `<dialog>`，`?inspect=<id>`）**：支持 `j`/`k` 在当前已筛选列表步进切换与 `Esc` 关闭；含 `headroom_ratio`/`hottest`、中性 `power.supplying`、原始物理误码（区分 `null`/`0`，不自定 P 级）、`stack.members > 1`、`clock_unreliable`/`unevaluated` 可聚焦警示、14 日设备趋势（`api.deviceTrend(id, date, 14)`）、风险与建议、404 空态与错误重试；零战术装饰。
2. **`Fleet.tsx` 9 列零溢出主表**：按提案 §5.2.4 收成 9 列（`#`、`设备/IP`、`状态`、`风险/分`、`CPU/Δ`、`MEM/Δ`、`热裕度`、`链路/误码`、`硬件/NTP/14d`），其中 `14d` 状态微条复用 `api.timeline(date, 30)` 缓存 `.slice(-14)`（**0 新增 HTTP 请求**，缺 `device_score` 仅着色）；`q`/`vendor`/`role`/`status`/`view`/`abn`/`inspect` 全写入地址栏。
3. **`Risks.tsx` 语义多色、URL 同步与键盘可达**：`R0` `StackBar` 改按 `code` 语义分组着色（淘汰灰阶 `color-mix`）；`tab`/`sev`/`code`/`q`/`inspect` 全写入地址栏；行展开与设备检视使用语义 `<button>` + `aria-expanded`；「告警原文」「较前日变化」「解析提示」页签同步支持打开 `DeviceDrawer`。
4. **全局键盘优先级栈**：`Shell.tsx` 统一 `isEditableTarget` 守卫（跳过 `INPUT`/`TEXTAREA`/`SELECT`/`[contenteditable]`）；`Esc` 严格按 `Palette` → `msheet` → `DeviceDrawer` 逐层消费；`Overview.tsx` 矩阵卡片与待办行接入共享 `DeviceDrawer`。

#### 回归测试范围

- `cd frontend && npm run build` & `impeccable detect`（0 findings）
- `/Users/lan-io/项目/ai-om-platform/.venv/bin/python -m pytest tests/test_cockpit_frontend.py tests/test_cockpit_offline_runtime.py tests/test_cockpit_code_labels.py tests/test_cockpit_quality.py`
- `/Users/lan-io/项目/ai-om-platform/.venv/bin/python -m pyright --pythonpath /Users/lan-io/项目/ai-om-platform/.venv/bin/python src scripts tests`

#### 浏览器截图与验收清单

- `1440×900` 下 `Fleet` 实测 `.tbl-wrap.scrollWidth <= .tbl-wrap.clientWidth`（零横向滚动）且 14 日微条 0 新增请求；
- `/deck`、`/deck/fleet`、`/deck/risks` 打开 `DeviceDrawer` 截图，验证 `?inspect=`、`j`/`k`/`Esc`、切日保留筛选、未知设备 404 抽屉态；
- `Risks` `R0` 语义多色截图与 URL 刷新保持；`390×844` Fleet 卡片、Risks 卡片与全宽抽屉零溢出；
- 核对 `error_in_sum`/`error_out_sum` 为 `null` 时显示 `—`、非零时仅作原始误码提示不标 P 级、`unevaluated` 显紫不显示为正常。

---

### Slice 4（PR 4/4）：次级页面收口与结项（范围 6 + 范围 7 Device + 文档同步）

- **覆盖范围**：LAN-166 范围 **6** + 范围 **7（Device 细节补齐）** + 结项交付（`PROGRESS.md`、`CHANGELOG.md` 全量回归）
- **前置依赖**：Slice 3 已合并
- **Worktree 与分支**：`../ai-om-platform-lan-166-s4` · 分支 `feat/lan-166-secondary-pages-closeout`
- **PR 元信息**：
  - PR 标题示例：`feat(cockpit): reorder Device dossier, fix Timeline/Ops/Arch clipping, and close LAN-166`
  - PR 正文末尾：**`Fixes LAN-166`**（仅此最后一片写 `Fixes LAN-166`）

#### 文件边界（Exact Allowlist）

- **Modify**：
  - `frontend/src/pages/Device.tsx`
  - `frontend/src/pages/Timeline.tsx`
  - `frontend/src/pages/Operations.tsx`
  - `frontend/src/pages/Architecture.tsx`
  - `frontend/src/components/Fleetviz.tsx`（`StatusMatrix` tooltip 补充 `分数未评估`）
  - `frontend/src/styles/pages.css`、`frontend/src/styles/arch.css`、`frontend/src/styles/responsive.css`
  - `frontend/dist/*`
  - `PROGRESS.md`（按预算从 §1 移出 LAN-166 并在 §2 新增 1 行索引，总长 ≤ 150 行）
  - `CHANGELOG.md`（补全 Slice 1 开好的 LAN-166 条目的验证结果，全条 ≤ 15 行，技术英文）

#### 改动要点

1. **`Device.tsx` 单页重排（D4 + 范围 6、7）**：保持单页自然流与左侧粘性目录（完整支持 `Ctrl+F`），按运维排障优先级重排 10 节顺序：风险与建议 → 环境（电源中性 `供电/在位/槽位`、风扇、温度含 `headroom_ratio`/`hottest`） → 计算资源 → 接口（突出 `IN ERR`/`OUT ERR` 区分 `null`/`0`） → 告警与日志（显式 `unevaluated` 与 `clock_unreliable`） → 时钟 NTP → 堆叠 → 配置备份 → 身份铭牌（**删除装饰性 `<Barcode />`**） → 采集命令；规范 `设备分 88` 间距。
2. **`Timeline.tsx` 状态矩阵前置（范围 6）**：将「设备 × 日期 状态矩阵」提至 KPI 下方主视野首区，`?days=` 写入 URL，`StatusMatrix` 缺分日标注「分数未评估」。
3. **`Operations.tsx` 紧凑分栏与 Demo 扣留态修复（范围 6）**：桌面端（`>= 1280px`）升级为左 Gantt（55%）+ 右落盘存档（45%）紧凑双栏（下方全宽逐台明细）；**修复 `Operations.tsx:168` Demo `withheld_exports` 漏判**，扣留 `registration.xlsx` 时显示 `演示不发布` 而非 `□ 无`。
4. **`Architecture.tsx` / `arch.css` 防裁切（范围 6）**：优化 `.arch-phasebar`、`.arch-map` 视口自适应高度上限与 `.arch-detail` 间距，确保 `1920×1080` 与 `1440×900` 底部 `NodeDetail` 完整可见不裁切；严守 `NO MODEL AT RUNTIME`；`Architecture.tsx:534` 的「风险设备」改为复用 `riskDeviceCount(fleet)`。
5. **`Timeline.tsx:67` 风险设备序列口径**：逐日 `TimelinePoint` 只有 `counts.risk_devices`（只含已巡检设备），不改后端就无法与总览 `riskDeviceCount` 对齐。本片把该序列标签改为「已巡检风险设备」，并在 PR 描述中说明口径差异；不在前端另算。
6. **结项文档同步**：按 `AGENTS.md` 预算把 LAN-166 从 `PROGRESS.md` §1 移出、在 §2 加一行索引；`CHANGELOG.md` 中 Slice 1 开好的 LAN-166 条目补最终验证结果一行（全条 ≤ 15 行）。

#### 回归测试范围（全仓终验）

- `cd frontend && npm run build` & `impeccable detect`（0 findings）
- `/Users/lan-io/项目/ai-om-platform/.venv/bin/python -m pytest tests`（全量 100% 通过）
- `/Users/lan-io/项目/ai-om-platform/.venv/bin/python -m pyright --pythonpath /Users/lan-io/项目/ai-om-platform/.venv/bin/python src scripts tests`（0 errors）
- `/Users/lan-io/项目/ai-om-platform/.venv/bin/python scripts/lint_markdown.py`（0 errors）

#### 浏览器截图与验收清单（全路由终验）

- 全路由（`/deck`、`/deck/fleet`、`/deck/risks`、`/deck/timeline`、`/deck/ops`、`/deck/arch`、`/deck/device/:id`）在 `1920×1080`、`1440×900`、`2560×1440`、`390×844` 下 `scrollWidth <= innerWidth`；
- 验证 `Device` 首屏见故障与环境无条形码、`Timeline` 首屏见状态矩阵、`Operations` Demo 扣留态显示 `演示不发布`、`Architecture` 双桌面分辨率 `NodeDetail` 不裁切；
- 五态终验（空数据 / 无简报 `—` / 404 / 错误重试 / Demo 扣留态）、0 Console 报错、0 外链。

---

## 5. 待确认项与审阅结论

Claude 已于 2026-12-02 对照 Linear 票、代码与实跑结果审阅本计划，结论如下；用户确认后即可开工 Slice 1。

1. **4 切片（4 PR）拆分与顺序**（底座 → 总览重排独立一片 → 分诊工作台 → 次级页收口与结项）：**同意**。
2. **结论句与 KPI 口径对齐**：**同意，但按修订后的口径**。`riskDeviceCount(fleet)` 以 `a.risks` 按 `device_id` 去重为主口径，回退 `day.counts.risk_total`，再缺失显示 `—`；不再读 `counts.risk_devices`（只含已巡检设备，漏掉带 `collect_fail` 的采集失败设备，见 Slice 2 第 3 点）。右栏改标「已巡检中 P0–P2」。`Architecture` 复用该函数，`Timeline` 序列改名「已巡检风险设备」（Slice 4）。
3. **实心徽标 AA 例外**：**同意**。数字已按实算更正（§2.2）：语义实心色深色字最低为 `healthy` 4.66:1；`not_run` 浅色字 4.59:1、`no_data` 10.72:1；另补 `.sev` 无 `data-s` 回落态保持浅色字（7.25:1）。同步写入 `DESIGN.md`。
4. **Slice 1 → Slice 2 过渡**：**同意**，前提是两片紧挨着合并（见 §1 协作规则）。

### 审阅中已核实无误的事实

- `impeccable detect` 实跑正好 4 项 `codex-grid-background`，行号与 §2.2 一致；`responsive.css` 的 `zoom: 1.2 / 1.5` 位置一致。
- `wip/lan-162-tactical:frontend/src/state.tsx` 的等待 / 重试 / `setDate` 保留参数与待删 `Theme` 桩与 §1 挑拣表一致。
- 8 个沉睡字段后端均有输出；`api.deviceTrend` 与 `timeline.matrix` 已存在，14 日微条无需新增请求。
- `Gate.tsx` 只是前端启动页，删除不影响 Python 端 `/_gate`（LAN-163）；`tests/test_cockpit_deck.py` 的 `/home` SPA 回退测试仍会通过。
- `Operations.tsx:168` 确实未判断 `withheld_exports`；`lib/chain.ts` 已支持「演示不发布」，Slice 2 无需改它。
