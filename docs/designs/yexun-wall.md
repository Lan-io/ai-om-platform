# 夜巡展示模式 `/wall` 规格（LAN-162）

展示模式用于汇报、大屏和投影：固定 1920×1080 画布、五屏、手动翻页。工作台（`/deck/*`）的自然流布局与 `Ctrl+F` 不受影响。

- 可交互样稿：`docs/designs/mockups/yexun-wall.html`（本地浏览器打开；←/→ 翻页，B 显示信息预算，H 显示说明）。样稿数字为演示化名与示意值，字段来源以本文件为准。
- 品牌与色彩：`docs/designs/yexun-brand.md`、`DESIGN.md`。

## 边界

要做：

- 新路由 `/wall`，只读现有 GET 接口：`/api/days`、`/api/fleet?date=`、`/api/timeline?date=&days=14`。
- 五屏：今晚结论、设备全景、需要处理、最近 14 天、一夜的工作。

不做：

- 不改后端、不加接口、不加字段、不新增指标或风险等级。
- 不自动轮播，不做定时刷新动画；讲到哪一屏由讲的人决定。
- 不在大屏上做下钻、筛选、抽屉。细节去工作台。
- 不做浅色主题。
- 不恢复 LAN-162 草稿里的 `?hud=1` / `W` 模式、战术图标、雷达/仪表盘装饰（草稿存档在分支 `wip/lan-162-tactical`）。

## 路由与参数

| 参数 | 值 | 说明 |
| --- | --- | --- |
| `scene` | `overview` `fleet` `risks` `trend` `delivery` | 起始屏，缺省 `overview` |
| `lock` | `1` | 锁定当前屏：不响应翻页，不显示页脚。多屏投放时每块屏开一个窗口 |
| `date` | `YYYY-MM-DD` | 缺省取 `/api/days` 的 `latest` |

示例：`/wall?scene=fleet&lock=1`。翻页时用 `history.replaceState` 同步 `scene`，刷新后停在当前屏。`/wall` 走与驾驶舱相同的门禁与 CSP。Python 侧 `serve_frontend` 对非资源路径回退 `index.html`，`/wall` 不需要改后端；补一条测试断言 `/wall` 返回 `index.html`。

## 画布与缩放

- 舞台固定 1920×1080 CSS 像素，`transform: scale(min(vw/1920, vh/1080))` 居中，四周黑边 `obsidian-sunk`，不裁切、不变形、无滚动条。
- 舞台及其祖先不得设置 `will-change: transform`，也不得常驻 3D 变换，否则浏览器会先按 1080 栅格化再放大，4K 下会糊。
- 舞台内不得出现位图。图表用 SVG；如必须用 canvas，按 `devicePixelRatio × 缩放系数` 设置画布尺寸。
- 四周 60px 安全区，内容不进安全区（兼容电视过扫描）。
- 最小字号 24px（按 1920 画布计），分隔线不细于 1.5px（Windows 150% 缩放时 1px 会发虚）。
- 大屏上不允许省略号截断。放不下时按下文"信息预算"降级，而不是截断文字。
- 这是 `DESIGN.md` 中"不要 100dvh 锁死滚动"的唯一例外，只限 `/wall`。

## 按键

| 键 | 作用 |
| --- | --- |
| `→` `PgDn` `空格` | 下一屏（翻页笔发 PgDn / PgUp） |
| `←` `PgUp` | 上一屏 |
| `1`–`5` | 跳到某一屏 |
| `F` | 全屏（失败静默） |
| `H` / `?` | 显示/隐藏操作说明 |
| `Esc` | 关闭说明 |

点击画面右三分之一下一屏、左三分之一上一屏。`lock=1` 时只响应 `F`、`H`、`Esc`。样稿里的 `B`（信息预算标注）只是评审工具，正式版不做。

## 页眉、页脚与短名

- 页眉 96px：小号标志 44px、"夜巡"字标、当前屏名称；右侧巡检日与拂晓简报生成时间（`analysis.generated_at` 的时分）。演示数据集（`/api/days` 的 `dataset.mode === "demo"`）在页眉右侧加"演示数据 · 已脱敏"。
- 页脚 72px：五段进度与屏名，右侧按键提示。`lock=1` 时隐藏。
- 设备短名：大屏只显示短名，完整主机名只在"需要处理"卡片和工作台出现。
  - 规则：类型标签 + 两位序号。`device_type` 为 `firewall`/`loadbalancer`/`wlc` 时用"防火墙/负载/无线控制器"，否则按 `role`：`core` 核心、`border` 边界、`aggregation` 汇聚、`access` 接入，其余"设备"。
  - 序号：同一标签内按 `device_id` 升序编号，保证每天稳定。
  - 厂商显示名：Huawei 华为、H3C 新华三、DPtech 迪普。

## 五屏

### 1 今晚结论 `overview`

| 区块 | 来源 |
| --- | --- |
| 今晚巡检 N 台 + 厂商分布 | `analysis.inspected_count`；厂商计数来自 `devices[]` 中已巡检设备的 `vendor` |
| 健康设备 N + 健康率 | `analysis.healthy_devices`、`analysis.healthy_rate`（整数 %，原样显示，不在前端另算小数） |
| 需要处理 N + 各等级台数 | `inspected_count − healthy_devices`；颜色跟随 `analysis.risk_level`（CRITICAL→P0、HIGH→P1、MEDIUM→P2、LOW→健康色） |
| 一句结论 | 由 `analysis.risks` 中 P0–P2 行生成：1–2 台时写"短名 + problem"，3 台及以上写"短名、短名 等 N 台需要处理"，0 台写"N 台全部健康"；末尾"其余 M 台运行正常" |
| 夜间时间线 | `runs.basic` / `runs.standard` 的 `started_at` 与 `succeeded_count/attempted_count`；04:00 用 `analysis.generated_at`；04:15 显示计划时间，`day.exports.registration_xlsx` 为真时标记完成 |

预算：3 个数字（≥200px）、1 句结论（≤40 字，超出改用"等 N 台"句式，不截断）、1 条时间线。

### 2 设备全景 `fleet`

按层级分行：核心、边界、汇聚、接入（其余归"其他"）。每台一块，显示短名、厂商型号（`vendor` + `model`）和状态。

| 状态 | 判定 | 显示 |
| --- | --- | --- |
| 正常 | `status === "healthy"` 且无风险行 | 健康色圆点 |
| P3 提示 | 只有 P3 行 | 信息色圆点 + 风险码中文标签，仍计入健康 |
| P2 / P1 / P0 | 设备最高等级 | 等级色描边 + 等级 + 风险码中文标签 |
| 采集失败 / 无数据 / 解析提示 | `status` 与 `parse_warning` | 对应语义色，不得当作健康 |

风险码中文标签复用 `frontend/src/lib/status.ts`。异常块用等级色描边与文字标识，不用左侧色条（`impeccable detect` 会报）。

密度分档（按当天设备数）：

- ≤ 24 台：每台一块（短名、厂商型号、状态，异常时加一行原因）。
- 25–60 台：每台一格，只显示短名与状态点。
- > 60 台：每个层级一行计数（正常/提示/P2/P1/P0），异常设备单独列出，最多 12 台。

### 3 需要处理 `risks`

- `analysis.risks` 中 P0–P2 行，按 P0→P2、主机名排序（与日报一致），最多 4 张卡片。超出时第 4 张位置写"另有 N 条，见拂晓简报"。
- 卡片：等级、短名、`hostname · management_ip · 厂商`、`problem`、证据数字、`recommendation`（日报规则要求建议带主机名和管理地址，原样使用）。
- 证据数字只取设备卡片已有字段，不另算：CPU/内存类风险取 `cpu`、`cpu_delta`、`memory`；电源/风扇类取 `power.supplying/count`、`fans`；其余不显示证据行，显示 `impact`。
- P3 只给分类计数（按风险码聚合），注明"不影响健康率"。

### 4 最近 14 天 `trend`

- 来源：`/api/timeline?date=&days=14` 的 `series[]`。
- 头部：今日健康率、14 天最低、14 天平均（`healthy_rate` 的算术平均，取整）、有 P0 的天数（`severity.P0 > 0`）。
- 主图：健康率折线（纵轴 80–100%，低于 80% 时自动下探到 10 的整数倍）。
- 副图：需处理台数柱（`inspected − healthy_devices`），当天柱用等级色。
- `has_analysis` 为假的日期画空心点并留缺口，不插值。
- 横轴日期全部显示；放不下时隔天显示，不旋转、不重叠。

### 5 一夜的工作 `delivery`

- 四步：02:30 基础巡检、03:30 标准巡检、04:00 拂晓简报、04:15 登记表与驾驶舱。时间优先取实际值（`runs.*.started_at`、`analysis.generated_at`），缺失时显示计划时间并标"计划"。
- 三条原则（固定文案）：只读，不改任何配置；不调用模型，结果可复现；数据留在本机。
- 收尾：横版标志 + "夜里它巡，拂晓你看。"（"拂晓"用晓光色）。这一屏也是预告片结尾。

## 状态

- 加载中：显示页眉与空白画布，不显示骨架动画。
- 该日无 `analysis.json`：五屏都显示"该日还没有拂晓简报"，并给出最近一个有数据的日期。
- 接口错误：画面中央一行错误说明与"按 R 重试"。

## 验收

1. 分辨率：1920×1080、2560×1440、3840×2160（系统缩放 100% 与 200% 各一次）、1366×768、1024×768（4:3 黑边）。每屏截图，确认无滚动条、无省略号、无重叠、无裁切。
2. 4K 下放大检查文字与标志边缘清晰；确认舞台无 `will-change`。
3. 翻页笔（或模拟 PgDn/PgUp）可翻页；`?scene=fleet&lock=1` 锁定生效。
4. 0 Console 报错、0 外部请求，字体全部来自 `frontend/dist`。
5. `cd frontend && npm run build` 0 错误并同步 `frontend/dist`；`impeccable detect` 0 findings（本页的固定画布已在本文件声明为例外，如被报出在 PR 中说明）。
6. pytest、pyright 0 errors、`scripts/lint_markdown.py` 通过；前端相关断言补在 `tests/test_cockpit_frontend.py` / `tests/test_cockpit_offline_runtime.py`。
