/**
 * System map for the architecture module (LAN-160).
 *
 * Every node is a real component of this repository (AGENTS.md "Architecture",
 * src/aion/*, scripts/*, deploy/cloud-demo/*); every edge is a real data or control
 * path. Coordinates live in a 1440 × 680 viewBox.
 */

export const VIEW_W = 1440;
export const VIEW_H = 680;
export const NODE_W = 176;
export const NODE_H = 62;

export const COLS = [32, 262, 492, 742, 992, 1232];
const ROWS = [92, 196, 300, 404];
const BAND = 572;

export type PhaseKey = "collect" | "report" | "registry" | "serve" | "demo";

export interface Phase {
  key: PhaseKey;
  at: string;
  en: string;
  name: string;
}

/** The nightly chain, then on-demand reads, then the manual demo publish. */
export const PHASES: Phase[] = [
  { key: "collect", at: "02:30", en: "BASIC", name: "基础巡检" },
  { key: "collect", at: "03:30", en: "STANDARD", name: "标准巡检" },
  { key: "report", at: "04:00", en: "REPORT", name: "拂晓简报研判" },
  { key: "registry", at: "04:15", en: "REGISTRY", name: "登记表 · 索引" },
  { key: "serve", at: "ON CALL", en: "SERVE", name: "驾驶舱查询" },
  { key: "demo", at: "MANUAL", en: "DEMO", name: "脱敏发布" },
];

export const COLUMN_HEADS = [
  { en: "FIELD", name: "现场" },
  { en: "SCHEDULE", name: "调度" },
  { en: "COLLECT", name: "采集" },
  { en: "PARSE · STORE", name: "解析落盘" },
  { en: "ANALYZE", name: "研判" },
  { en: "SERVE", name: "呈现" },
];

export interface ArchNode {
  id: string;
  no: string;
  x: number;
  y: number;
  title: string;
  sub: string;
  /** Source location in the repository. */
  src: string;
  /** One sentence: what it does and what it never does. */
  role: string;
  phases: PhaseKey[];
  standby?: boolean;
  band?: boolean;
}

const at = (col: number, row: number) => ({ x: COLS[col], y: ROWS[row] });
const band = (col: number) => ({ x: COLS[col], y: BAND, band: true });

export const NODES: ArchNode[] = [
  { id: "devices", no: "N01", ...at(0, 0), title: "网络设备", sub: "HUAWEI · H3C · DPTECH", src: "现场交换机 / 防火墙 / 负载均衡", role: "只读账号登录，只执行查看命令；从不下发配置、从不 save。", phases: ["collect"] },
  { id: "inventory", no: "N02", ...at(0, 2), title: "设备清单", sub: "device-inventory.json", src: "docs/device-inventory.json", role: "唯一的设备来源；采集不按主机名 / IP 猜测或硬编码。", phases: ["collect"] },
  { id: "scheduler", no: "N03", ...at(1, 0), title: "任务计划程序", sub: "4 STAGES · 02:30 → 04:15", src: "Windows Task Scheduler", role: "每日四段定时链；纯 Python 脚本执行，运行时不调用模型。", phases: ["collect", "report", "registry"] },
  { id: "lock", no: "N04", ...at(1, 1), title: "流水线锁", sub: "pipeline.lock", src: "scripts/run_*_daily.ps1 · _pipeline_lock.ps1", role: "四个包装脚本共用一把锁；冲突时退出码 3 并跳过，不排队。", phases: ["collect", "report", "registry"] },
  { id: "recovery", no: "N05", ...at(1, 3), title: "恢复协调器", sub: "STANDBY · 未注册", src: "src/aion/recovery/", role: "补采与异常恢复的协调代码已在主干，但尚未注册为定时任务。", phases: [], standby: true },
  { id: "ssh", no: "N06", ...at(2, 0), title: "SSH 会话层", sub: "PARAMIKO · HOST-KEY", src: "src/aion/ssh/client.py", role: "自研 Paramiko 客户端：主机密钥严格校验、分页处理、超时重试。", phases: ["collect"] },
  { id: "collect", no: "N07", ...at(2, 1), title: "采集编排", sub: "aion.collect", src: "src/aion/collect.py · scripts/collect*.py", role: "逐台顺序采集；原始输出与结构化结果同时落盘。", phases: ["collect"] },
  { id: "vendors", no: "N08", ...at(2, 2), title: "厂商插件", sub: "SUPPORTS · CMDS · PARSE", src: "src/aion/vendors/", role: "插件注册表：采集只查表，厂商差异不写死在流程里。", phases: ["collect"] },
  { id: "profiles", no: "N09", ...at(2, 3), title: "采集 Profile", sub: "BASIC 冻结 · STANDARD", src: "src/aion/profiles/", role: "命令表定义；basic 已冻结，standard 先实机点名验证再落地。", phases: ["collect"] },
  { id: "parsers", no: "N10", ...at(3, 1), title: "厂商解析器", sub: "6 PARSERS · 自研", src: "src/aion/parsers/", role: "三厂商 × basic / standard 输出解析，不依赖 ntc-templates。", phases: ["collect"] },
  { id: "storage", no: "N11", ...at(3, 2), title: "文件真源", sub: "raw/ · data/ · backups/", src: "src/aion/storage.py · paths.py", role: "日期优先 + 设备 id 的目录结构；原子写入，是全系统唯一真源。", phases: ["collect", "report", "registry"] },
  { id: "report", no: "N12", ...at(4, 0), title: "拂晓简报", sub: "analysis.json · html", src: "src/aion/report/", role: "只分析已落盘数据，生成正式拂晓简报 analysis.json 与 HTML。", phases: ["report", "registry"] },
  { id: "analysis", no: "N13", ...at(4, 1), title: "规则引擎", sub: "P0–P3 · HEALTHY RATE", src: "src/aion/analysis/ · health.py", role: "按 docs/reporting.md 定级、算健康设备率、给出处置建议。", phases: ["report"] },
  { id: "registration", no: "N14", ...at(4, 2), title: "登记表", sub: "registration.xlsx", src: "src/aion/registration/", role: "每日设备登记表；与拂晓简报同样只读落盘数据。", phases: ["registry"] },
  { id: "index", no: "N15", ...at(5, 1), title: "驾驶舱索引", sub: "cockpit.sqlite", src: "src/aion/cockpit/index.py · read_model.py", role: "把拂晓简报与结构化数据编入只读索引，供历史任意一天回溯。", phases: ["registry", "serve"] },
  { id: "api", no: "N16", ...at(5, 2), title: "只读 API", sub: "STDLIB HTTP · :8766", src: "scripts/serve_cockpit_api.py", role: "只绑 127.0.0.1；不采集、不调用模型、只放行 GET。", phases: ["serve", "demo"] },
  { id: "spa", no: "N17", ...at(5, 3), title: "驾驶舱前端", sub: "REACT · frontend/dist", src: "frontend/", role: "离线静态前端：无 Node 运行时、无外网依赖。", phases: ["serve"] },
  { id: "demo", no: "N18", ...band(3), title: "脱敏数据集", sub: "SANITIZE · LEAK SCAN", src: "scripts/build_demo_dataset.py · aion.demo.sanitize", role: "替换主机名、IP、MAC、序列号与账号；泄漏扫描干净才写清单。", phases: ["demo"] },
  { id: "gate", no: "N19", ...band(4), title: "门禁 + nginx", sub: "TLS · AUTH · :8767", src: "aion.demo.gate · deploy/cloud-demo/", role: "门禁码散列存储，错 2 次锁定地址；所有路径先过门禁。", phases: ["demo"] },
  { id: "cloud", no: "N20", ...band(5), title: "云端演示", sub: "SAME API · SAME UI", src: "deploy/cloud-demo/*.service", role: "同一套 API 与前端，数据根换成脱敏输出；不连现场、不采集。", phases: ["demo"] },
];

export type EdgeKind = "data" | "control" | "lookup" | "mirror" | "standby";

export interface ArchEdge {
  id: string;
  from: string;
  to: string;
  kind: EdgeKind;
  phases: PhaseKey[];
  /** Orthogonal polyline in viewBox units. */
  pts: [number, number][];
  label?: string;
  both?: boolean;
}

const mid = (col: number) => COLS[col] + NODE_W / 2;
const right = (col: number) => COLS[col] + NODE_W;
const cy = (row: number) => ROWS[row] + NODE_H / 2;

export const EDGES: ArchEdge[] = [
  { id: "e-sched-lock", from: "scheduler", to: "lock", kind: "control", phases: ["collect", "report", "registry"], pts: [[mid(1), ROWS[0] + NODE_H], [mid(1), ROWS[1]]] },
  { id: "e-lock-collect", from: "lock", to: "collect", kind: "control", phases: ["collect"], pts: [[right(1), cy(1)], [COLS[2], cy(1)]] },
  {
    id: "e-inv-collect",
    from: "inventory",
    to: "collect",
    kind: "data",
    phases: ["collect"],
    pts: [[right(0), cy(2)], [COLS[2] - 26, cy(2)], [COLS[2] - 26, cy(1) + 16], [COLS[2], cy(1) + 16]],
  },
  { id: "e-collect-ssh", from: "collect", to: "ssh", kind: "control", phases: ["collect"], pts: [[mid(2), ROWS[1]], [mid(2), ROWS[0] + NODE_H]] },
  {
    id: "e-ssh-devices",
    from: "ssh",
    to: "devices",
    kind: "data",
    phases: ["collect"],
    both: true,
    label: "READ-ONLY SSH",
    pts: [[mid(2), ROWS[0]], [mid(2), 66], [mid(0), 66], [mid(0), ROWS[0]]],
  },
  { id: "e-collect-vendors", from: "collect", to: "vendors", kind: "lookup", phases: ["collect"], pts: [[mid(2), ROWS[1] + NODE_H], [mid(2), ROWS[2]]] },
  { id: "e-vendors-profiles", from: "vendors", to: "profiles", kind: "lookup", phases: ["collect"], pts: [[mid(2), ROWS[2] + NODE_H], [mid(2), ROWS[3]]] },
  { id: "e-collect-parsers", from: "collect", to: "parsers", kind: "data", phases: ["collect"], pts: [[right(2), cy(1) - 8], [COLS[3], cy(1) - 8]] },
  {
    id: "e-collect-raw",
    from: "collect",
    to: "storage",
    kind: "data",
    phases: ["collect"],
    label: "raw/",
    pts: [[right(2), cy(1) + 12], [COLS[3] - 30, cy(1) + 12], [COLS[3] - 30, cy(2)], [COLS[3], cy(2)]],
  },
  { id: "e-parsers-storage", from: "parsers", to: "storage", kind: "data", phases: ["collect"], label: "data/", pts: [[mid(3), ROWS[1] + NODE_H], [mid(3), ROWS[2]]] },
  {
    id: "e-storage-analysis",
    from: "storage",
    to: "analysis",
    kind: "data",
    phases: ["report"],
    pts: [[right(3), cy(2) - 14], [COLS[4] - 32, cy(2) - 14], [COLS[4] - 32, cy(1)], [COLS[4], cy(1)]],
  },
  { id: "e-analysis-report", from: "analysis", to: "report", kind: "data", phases: ["report"], pts: [[mid(4), ROWS[1]], [mid(4), ROWS[0] + NODE_H]] },
  { id: "e-storage-reg", from: "storage", to: "registration", kind: "data", phases: ["registry"], pts: [[right(3), cy(2) + 8], [COLS[4], cy(2) + 8]] },
  {
    id: "e-report-index",
    from: "report",
    to: "index",
    kind: "data",
    phases: ["registry"],
    pts: [[right(4), cy(0)], [COLS[5] - 32, cy(0)], [COLS[5] - 32, cy(1) - 10], [COLS[5], cy(1) - 10]],
  },
  {
    id: "e-storage-index",
    from: "storage",
    to: "index",
    kind: "data",
    phases: ["registry"],
    pts: [[mid(3) + 30, ROWS[2] + NODE_H], [mid(3) + 30, ROWS[3] - 18], [COLS[5] - 18, ROWS[3] - 18], [COLS[5] - 18, cy(1) + 12], [COLS[5], cy(1) + 12]],
  },
  { id: "e-index-api", from: "index", to: "api", kind: "data", phases: ["serve"], pts: [[mid(5), ROWS[1] + NODE_H], [mid(5), ROWS[2]]] },
  { id: "e-api-spa", from: "api", to: "spa", kind: "data", phases: ["serve"], label: "GET /api", pts: [[mid(5), ROWS[2] + NODE_H], [mid(5), ROWS[3]]] },
  {
    id: "e-storage-demo",
    from: "storage",
    to: "demo",
    kind: "data",
    phases: ["demo"],
    label: "SANITIZE",
    pts: [[mid(3) - 30, ROWS[2] + NODE_H], [mid(3) - 30, BAND]],
  },
  { id: "e-demo-gate", from: "demo", to: "gate", kind: "data", phases: ["demo"], pts: [[right(3), BAND + NODE_H / 2], [COLS[4], BAND + NODE_H / 2]] },
  { id: "e-gate-cloud", from: "gate", to: "cloud", kind: "data", phases: ["demo"], pts: [[right(4), BAND + NODE_H / 2], [COLS[5], BAND + NODE_H / 2]] },
  {
    id: "e-api-cloud",
    from: "api",
    to: "cloud",
    kind: "mirror",
    phases: ["demo"],
    pts: [[right(5), cy(2)], [right(5) + 16, cy(2)], [right(5) + 16, BAND + NODE_H / 2], [right(5), BAND + NODE_H / 2]],
  },
  { id: "e-recovery-lock", from: "recovery", to: "lock", kind: "standby", phases: [], pts: [[mid(1), ROWS[3]], [mid(1), ROWS[1] + NODE_H]] },
];

export const BAND_Y = BAND;

/** Point at fraction t (0..1) along an orthogonal polyline. */
export function pointAt(pts: [number, number][], lens: number[], total: number, t: number): [number, number] {
  let d = t * total;
  for (let i = 0; i < lens.length; i++) {
    if (d <= lens[i] || i === lens.length - 1) {
      const k = lens[i] === 0 ? 0 : Math.min(1, d / lens[i]);
      const [x1, y1] = pts[i];
      const [x2, y2] = pts[i + 1];
      return [x1 + (x2 - x1) * k, y1 + (y2 - y1) * k];
    }
    d -= lens[i];
  }
  return pts[pts.length - 1];
}

export function segLengths(pts: [number, number][]): { lens: number[]; total: number } {
  const lens: number[] = [];
  for (let i = 0; i < pts.length - 1; i++) lens.push(Math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]));
  return { lens, total: lens.reduce((a, b) => a + b, 0) };
}

export function pathD(pts: [number, number][]): string {
  return pts.map(([x, y], i) => `${i ? "L" : "M"}${x},${y}`).join(" ");
}
