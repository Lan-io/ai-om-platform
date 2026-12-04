# 夜巡品牌规范（LAN-162）

本文件定义驾驶舱改名后的显示名称、标志、色彩与字体。它只管界面上看得见的东西，不改任何内部标识。

- 视觉参考：`docs/designs/mockups/yexun-brand.html`（本地浏览器直接打开；页面为预览加载了 Google Fonts，正式驾驶舱不得这样做）。
- 标志文件：`docs/designs/assets/`。
- 色板与字体 token 的单一来源是根目录 `DESIGN.md`；本文件给出命名和用法，不重复定义数值以外的规则。

## 命名

| 名称 | 用途 | 规则 |
| --- | --- | --- |
| 夜巡 | 平台名称 | 界面、大屏、PPT、预告片的主名称。单独出现时只用这两个字 |
| 夜巡 · 网络巡检驾驶舱 | 完整名称 | 首次出现、门禁页、PPT 封面使用，说明白天也能查询 |
| 拂晓简报 | 每日报告名称 | 04:00 生成的日报。界面里的"日报"入口、报告页眉与 HTML 标题使用 |
| NIGHTWATCH | 英文辅助名 | 只作小字标注（全大写、加宽字距），不单独作标题，不翻译"拂晓简报" |

日批时间以 `PROGRESS.md` 与 `docs/ops-windows-*-schedule.md` 为准：02:30 基础巡检、03:30 深度巡检、04:00 日报、04:15 登记表与驾驶舱索引。

### 不改的内部标识

`src/aion/`、`AION_DATA_ROOT`、Cookie `aion_gate`、`AION-web-*` 与 `AI-OM-*` 计划任务、`aion-cockpit.service`、`reports/YYYY-MM-DD/` 下的文件名（`analysis.json`、`daily_inspection.html`、`registration.xlsx`）。

## 标志

### 夜巡

一弯月牙加一盏橙色巡灯。巡灯圆心落在月牙外轮廓所在的圆上，位于缺口方向，表示巡检沿轨道补齐这一圈。

64 单位网格，标准版（40px 及以上）：

```svg
<path d="M26.65 10.66A22 22 0 1 0 51.66 41.88A20 20 0 1 1 26.65 10.66Z" fill="#f2f1ec"/>
<circle cx="49.17" cy="18.25" r="4" fill="#ff6a2b"/>
```

- 外轮廓 C1：圆心 (32,32)，半径 22。
- 切口 C2：圆心沿 −38.7° 偏移 9，即 (39.02,26.37)，半径 20；月牙最厚处 11。
- 巡灯：半径 4，圆心 (49.17,18.25)，在 C1 上。

小号（40px 以下，含 favicon）：月牙加厚到约 17，巡灯放大到 5.5，避免尖角在小尺寸下糊掉。

```svg
<path d="M30.62 10.04A22 22 0 1 0 53.13 38.14A18 18 0 0 1 30.62 10.04Z" fill="#f2f1ec"/>
<circle cx="49.18" cy="18.26" r="5.5" fill="#ff6a2b"/>
```

favicon 带 `#08090c` 圆角底（`rx=14`），保证浏览器浅色标签栏上也可见，见 `assets/favicon.svg`。

### 门禁页大标志（LAN-171）

只用于门禁页（`src/aion/demo/gate.py`）与 aiom 503 页，尺寸 ≥ 96px。几何与标准版完全相同，另加三样东西，文件见 `assets/yexun-mark-hero.svg`，设计说明见 `docs/designs/yexun-login.md`：

- 巡轨：缺口处 C1 的弧，0.6 线宽、`#4b4f59`，以巡灯为中心断开 ±13°：`M26.65 10.66A22 22 0 0 1 45.64 14.73M51.82 22.46A22 22 0 0 1 51.66 41.88`。
- 尖端圆角：月牙加同色 0.8 描边 + 圆角连接，两个尖端成 0.4 圆角（月牙每侧外扩 0.4）。
- 巡灯光晕：r11 的巡灯橙径向渐变，透明度随门禁页时相变化。

工作台、大屏、favicon 仍用标准版与小号，不画巡轨和光晕。

### 拂晓简报子标志

同一半径体系：半圆太阳坐在地平线上，地平线用巡灯橙。只用在日报相关位置。

```svg
<path d="M14 41A18 18 0 0 1 50 41Z" fill="#f2f1ec"/>
<rect x="6" y="44" width="52" height="4" rx="2" fill="#ff6a2b"/>
<path d="M18 53H46M25 59H39" stroke="#92918a" stroke-width="2.5" stroke-linecap="round"/>
```

### 字标

"夜巡""拂晓简报"用粗宋（Noto Serif SC 900，字距 0.14em）。驾驶舱离线运行，字标在代码里必须是 SVG 路径，不依赖字体加载。横版组合：标志 + 字标 + 竖线 + "网络巡检驾驶舱 / NIGHTWATCH" 两行小字；标志与字标间距等于巡灯直径的 2 倍。

## 色彩命名

数值见 `DESIGN.md`。品牌名只是给 token 起的别名，方便设计沟通：

| 品牌名 | DESIGN.md token | 用途 |
| --- | --- | --- |
| 夜幕 | `obsidian-bg` `#08090c` | 页面底色 |
| 夜幕面 | `obsidian-panel` `#101217` | 卡片、面板 |
| 月白 | `ink-primary` `#f2f1ec` | 标志、标题、关键数字 |
| 雾灰 | `ink-muted` `#92918a` | 说明文字、坐标轴、英文辅助名 |
| 巡灯 | `signal-orange` `#ff6a2b` | 唯一强调色，也是 P1 色。语义是"需要你看的东西" |
| 晓光 | `dawn` `#f6c28b` | 只用于拂晓简报与展示模式最后一屏，不进工作台日常界面 |

规则：

- 一屏只有一个橙色焦点。标志里的巡灯算一个，页面里的强调要克制；巡灯橙不做装饰色。
- P0–P3 语义色按 `DESIGN.md` 的 Semantic Status Roles 使用，语义以 `docs/reporting.md` 为准，不得用品牌色替代或新造等级。
- 只做深色主题。浅底标志（`*-light.svg`：月牙 `#15161a`、巡灯 `#d24c16`）只给打印件与浅色 PPT 用。

## 字体

| 角色 | 字体 | 说明 |
| --- | --- | --- |
| 字标、大标题 | Noto Serif SC 600 / 900 | SIL OFL。打包常用 3500 字 + 界面固定文案的子集 woff2；缺字时回退系统宋体 |
| 数字、地址、时间、接口名 | IBM Plex Mono 400 / 500 | SIL OFL，Latin 子集，`tabular-nums` |
| 正文与界面 | 系统黑体 | `"Microsoft YaHei UI","Microsoft YaHei","PingFang SC",system-ui,sans-serif`，不打包 |

替换 LAN-162 草稿里的 Atkinson Hyperlegible 与 B612 Mono。字体文件放 `frontend/src/assets/fonts/`，附 LICENSE 文本；子集化方式沿用仓库已有的 `frontend/tools/subset_display_font.py` 思路，不新增运行时依赖。

## 用法

- 标志四周留白不少于巡灯直径的 2 倍；最小 16px（小号）；横版组合最小宽度 160px。
- 大屏（1920×1080 画布）页眉：标志 44–48px，字标 28–32px，页眉高度不超过 96px。
- 不要旋转月牙、不要加渐变或发光、不要给巡灯换色、不要拉伸变形。唯一例外是门禁页大标志的巡灯光晕（负责人 2026-12-04 确认）。
