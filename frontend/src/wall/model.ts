import type {
  AnalysisView,
  DayRow,
  DeviceCard,
  FleetPayload,
  RiskRow,
  TimelinePayload,
} from "../api/types";
import { nightlyChain } from "../lib/chain";
import { SEV_COLOR, STATUS_COLOR } from "../lib/fleet";
import { shortDate, signed, timeOf } from "../lib/format";
import { codeLabel, severityRank } from "../lib/status";

export const WALL_SCENES = [
  { id: "overview", name: "今晚结论" },
  { id: "fleet", name: "设备全景" },
  { id: "risks", name: "需要处理" },
  { id: "trend", name: "最近 14 天" },
  { id: "delivery", name: "一夜的工作" },
] as const;

export type WallSceneId = (typeof WALL_SCENES)[number]["id"];

export function parseSceneId(raw: string | null): WallSceneId {
  return WALL_SCENES.some((s) => s.id === raw) ? (raw as WallSceneId) : "overview";
}

const VENDOR_CN: Record<string, string> = {
  huawei: "华为",
  h3c: "新华三",
  dptech: "迪普",
};

const VENDOR_ORDER = ["华为", "新华三", "迪普"];

export function vendorLabel(vendor: string | null | undefined): string {
  if (!vendor) return "—";
  return VENDOR_CN[vendor.trim().toLowerCase()] ?? vendor.trim();
}

function shortLabelOf(d: DeviceCard): string {
  switch ((d.device_type ?? "").trim().toLowerCase()) {
    case "firewall":
      return "防火墙";
    case "loadbalancer":
      return "负载";
    case "wlc":
      return "无线控制器";
    default:
      break;
  }
  switch ((d.role ?? "").trim().toLowerCase()) {
    case "core":
      return "核心";
    case "border":
      return "边界";
    case "aggregation":
      return "汇聚";
    case "access":
      return "接入";
    default:
      return "设备";
  }
}

/** Stable short names per day: type/role label + 2-digit sequence sorted by device_id. */
export function buildShortNameMap(devices: DeviceCard[]): Map<string, string> {
  const groups = new Map<string, DeviceCard[]>();
  for (const d of devices) {
    const label = shortLabelOf(d);
    const list = groups.get(label) ?? [];
    list.push(d);
    groups.set(label, list);
  }
  const map = new Map<string, string>();
  for (const [label, list] of groups) {
    const sorted = [...list].sort((a, b) => a.device_id.localeCompare(b.device_id));
    sorted.forEach((d, idx) => {
      map.set(d.device_id, `${label}${String(idx + 1).padStart(2, "0")}`);
    });
  }
  return map;
}

export function dayRiskColor(riskLevel: string | null | undefined): string {
  switch ((riskLevel ?? "").toUpperCase()) {
    case "CRITICAL":
      return SEV_COLOR.P0;
    case "HIGH":
      return SEV_COLOR.P1;
    case "MEDIUM":
      return SEV_COLOR.P2;
    case "LOW":
      return STATUS_COLOR.healthy;
    default:
      return "var(--ink)";
  }
}

export function sortP0P2Risks(risks: RiskRow[] | undefined): RiskRow[] {
  return [...(risks ?? [])]
    .filter((r) => {
      const sev = (r.severity ?? "").toUpperCase();
      return sev === "P0" || sev === "P1" || sev === "P2";
    })
    .sort(
      (a, b) =>
        severityRank(a.severity) - severityRank(b.severity) ||
        (a.hostname ?? "").localeCompare(b.hostname ?? "") ||
        (a.code ?? "").localeCompare(b.code ?? ""),
    );
}

export function formatHM(stamp: string | null | undefined): string {
  const t = timeOf(stamp);
  return t && t !== "—" ? t.slice(0, 5) : "—";
}

export interface VerdictSegment {
  text: string;
  color?: string;
}

export interface OverviewStep {
  key: string;
  time: string;
  planned: boolean;
  label: string;
  done: boolean;
  isLast: boolean;
}

export interface OverviewModel {
  inspectedCount: number;
  vendorBreakdown: { name: string; count: number }[] | null;
  healthyDevices: number;
  healthyRate: number | null;
  needsAttentionCount: number;
  needsAttentionColor: string;
  severityCounts: { level: "P0" | "P1" | "P2"; count: number; color: string }[];
  collectFailedCount: number;
  verdictSegments: VerdictSegment[];
  steps: OverviewStep[];
}

export function buildOverviewModel(
  fleet: FleetPayload,
  analysis: AnalysisView,
  dayRow: DayRow | undefined,
  shortNames: Map<string, string>,
): OverviewModel {
  const inspectedCount = analysis.inspected_count ?? 0;
  const healthyDevices = analysis.healthy_devices ?? 0;
  const healthyRate = typeof analysis.healthy_rate === "number" ? analysis.healthy_rate : null;
  const needsAttentionCount = Math.max(0, inspectedCount - healthyDevices);
  const needsAttentionColor = dayRiskColor(analysis.risk_level);
  const collectFailedCount = fleet.devices.filter((d) => d.status === "collect_failed").length;

  // Vendor counts across inspected devices (status != not_run / no_data).
  // Fallback: if sum != inspectedCount, omit vendor breakdown and show total only.
  const vendorCounts = new Map<string, number>();
  let vendorTotal = 0;
  for (const d of fleet.devices) {
    if (d.status === "not_run" || d.status === "no_data") continue;
    const name = vendorLabel(d.vendor);
    vendorCounts.set(name, (vendorCounts.get(name) ?? 0) + 1);
    vendorTotal += 1;
  }
  const vendorBreakdown =
    vendorTotal === inspectedCount && vendorTotal > 0
      ? [...vendorCounts.entries()]
          .sort((a, b) => {
            const ia = VENDOR_ORDER.indexOf(a[0]);
            const ib = VENDOR_ORDER.indexOf(b[0]);
            return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || b[1] - a[1];
          })
          .map(([name, count]) => ({ name, count }))
      : null;

  // P0–P2 device counts by worst severity per device.
  const sortedRisks = sortP0P2Risks(analysis.risks);
  const worstByDevice = new Map<string, RiskRow>();
  for (const r of sortedRisks) {
    if (!worstByDevice.has(r.device_id)) {
      worstByDevice.set(r.device_id, r);
    }
  }
  const sevBuckets: Record<"P0" | "P1" | "P2", number> = { P0: 0, P1: 0, P2: 0 };
  for (const r of worstByDevice.values()) {
    const sev = (r.severity ?? "").toUpperCase();
    if (sev === "P0" || sev === "P1" || sev === "P2") {
      sevBuckets[sev] += 1;
    }
  }
  const severityCounts = (["P0", "P1", "P2"] as const)
    .filter((level) => sevBuckets[level] > 0)
    .map((level) => ({ level, count: sevBuckets[level], color: SEV_COLOR[level] }));

  // Verdict <= 40 chars without ellipsis truncation.
  const uniqueDevices = [...worstByDevice.values()];
  const verdictSegments = buildVerdict(
    uniqueDevices,
    inspectedCount,
    healthyDevices,
    needsAttentionCount,
    shortNames,
    collectFailedCount,
  );

  // Nightly chain via shared chain.ts; success ratio calculated here.
  const chain = nightlyChain(fleet, dayRow);
  const ratioOf = (r: FleetPayload["runs"]["basic"]) =>
    // LAN-172: succeeded / eligible, the same basis as lib/chain.ts and the other pages.
    r ? `${r.succeeded_count ?? 0}/${r.eligible_count ?? r.attempted_count ?? 0}` : "";

  const steps: OverviewStep[] = chain.map((stage, idx) => {
    const done =
      stage.key === "registry"
        ? stage.done || Boolean(fleet.day.exports?.registration_xlsx)
        : stage.done;
    const time = stage.actual ?? stage.at;
    const planned = stage.key === "registry" ? true : !stage.actual;
    let label = stage.name;
    if (stage.key === "basic") {
      const r = ratioOf(fleet.runs?.basic ?? null);
      label = r ? `${stage.name} ${r}` : stage.name;
    } else if (stage.key === "standard") {
      const r = ratioOf(fleet.runs?.standard ?? null);
      label = r ? `${stage.name} ${r}` : stage.name;
    } else if (stage.key === "report") {
      label = done ? "拂晓简报生成" : "拂晓简报";
    } else if (stage.key === "registry") {
      label = stage.note ? `登记表与驾驶舱（${stage.note}）` : "登记表与驾驶舱更新";
    }
    return {
      key: stage.key,
      time,
      planned,
      label,
      done,
      isLast: idx === chain.length - 1,
    };
  });

  return {
    inspectedCount,
    vendorBreakdown,
    healthyDevices,
    healthyRate,
    needsAttentionCount,
    needsAttentionColor,
    severityCounts,
    collectFailedCount,
    verdictSegments,
    steps,
  };
}

function segmentLength(segs: VerdictSegment[]): number {
  return segs.reduce((sum, s) => sum + s.text.length, 0);
}

function buildVerdict(
  devices: RiskRow[],
  inspectedCount: number,
  healthyDevices: number,
  needsAttentionCount: number,
  shortNames: Map<string, string>,
  collectFailedCount = 0,
): VerdictSegment[] {
  // LAN-172: zero inspected devices is a failed night, not a healthy one.
  if (inspectedCount === 0) {
    return [
      collectFailedCount > 0
        ? { text: `${collectFailedCount} 台采集失败，今晚没有完成巡检的设备。`, color: SEV_COLOR.P1 }
        : { text: "今晚没有完成巡检的设备。" },
    ];
  }
  if (needsAttentionCount === 0) {
    return [{ text: `${inspectedCount} 台全部健康。` }];
  }
  const tail = `，其余 ${healthyDevices} 台运行正常。`;
  if (devices.length === 0) {
    return [{ text: `有 ${needsAttentionCount} 台需要处理${tail}` }];
  }
  const nameOf = (r: RiskRow) => shortNames.get(r.device_id) ?? r.hostname ?? r.device_id;
  const colorOf = (r: RiskRow) => SEV_COLOR[(r.severity ?? "").toUpperCase()] ?? "var(--ink)";

  if (devices.length <= 2) {
    const fullSegs: VerdictSegment[] = [];
    devices.forEach((r, idx) => {
      if (idx > 0) fullSegs.push({ text: "、" });
      const prob = (r.problem ?? codeLabel(r.code)).trim();
      fullSegs.push({ text: `${nameOf(r)} ${prob}`, color: colorOf(r) });
    });
    fullSegs.push({ text: tail });
    if (segmentLength(fullSegs) <= 40) return fullSegs;

    const codeSegs: VerdictSegment[] = [];
    devices.forEach((r, idx) => {
      if (idx > 0) codeSegs.push({ text: "、" });
      codeSegs.push({ text: `${nameOf(r)} ${codeLabel(r.code)}`, color: colorOf(r) });
    });
    codeSegs.push({ text: tail });
    if (segmentLength(codeSegs) <= 40) return codeSegs;
  }

  const twoNames: VerdictSegment[] = [];
  const headList = devices.slice(0, 2);
  headList.forEach((r, idx) => {
    if (idx > 0) twoNames.push({ text: "、" });
    twoNames.push({ text: nameOf(r), color: colorOf(r) });
  });
  twoNames.push({ text: ` 等 ${needsAttentionCount} 台需要处理${tail}` });
  if (segmentLength(twoNames) <= 40) return twoNames;

  const first = devices[0];
  return [
    { text: nameOf(first), color: colorOf(first) },
    { text: ` 等 ${needsAttentionCount} 台需要处理${tail}` },
  ];
}

// ---------------------------------------------------------------- Fleet Scene

export type FleetDensity = "cards" | "compact" | "summary";

export type WallTileTone =
  | "healthy"
  | "P3"
  | "P2"
  | "P1"
  | "P0"
  | "collect_failed"
  | "parse_warning"
  | "not_run"
  | "no_data";

export interface WallFleetTile {
  deviceId: string;
  shortName: string;
  vendorModel: string;
  tone: WallTileTone;
  color: string;
  bordered: boolean;
  reason: string | null;
  isAbnormal: boolean;
  rank: number;
}

export interface WallFleetTier {
  key: string;
  label: string;
  columns: number;
  tiles: WallFleetTile[];
  counts: {
    total: number;
    healthy: number;
    p3: number;
    p2: number;
    p1: number;
    p0: number;
    collectFailed: number;
    parseWarning: number;
    other: number;
  };
}

const TIER_DEFS = [
  { key: "core", label: "核心", columns: 4 },
  { key: "border", label: "边界", columns: 4 },
  { key: "aggregation", label: "汇聚", columns: 4 },
  { key: "access", label: "接入", columns: 7 },
  { key: "other", label: "其他", columns: 4 },
] as const;

const TONE_RANK: Record<WallTileTone, number> = {
  P0: 0,
  collect_failed: 1,
  P1: 2,
  P2: 3,
  parse_warning: 4,
  P3: 5,
  not_run: 6,
  no_data: 7,
  healthy: 8,
};

function primaryRiskCodeMap(analysis: AnalysisView): Map<string, string> {
  const best = new Map<string, { rank: number; code: string }>();
  for (const r of analysis.risks ?? []) {
    if (!r.device_id || !r.code) continue;
    const rank = severityRank(r.severity);
    const cur = best.get(r.device_id);
    if (!cur || rank < cur.rank) {
      best.set(r.device_id, { rank, code: r.code });
    }
  }
  const out = new Map<string, string>();
  for (const [id, v] of best) out.set(id, v.code);
  return out;
}

function classifyDeviceTile(
  d: DeviceCard,
  shortName: string,
  primaryCodes: Map<string, string>,
): WallFleetTile {
  const vendor = vendorLabel(d.vendor);
  const model = (d.model ?? "").trim();
  const vendorModel = model ? `${vendor} ${model}` : vendor;
  const code = primaryCodes.get(d.device_id) ?? d.risk_codes?.[0] ?? null;

  let tone: WallTileTone = "healthy";
  let color = STATUS_COLOR.healthy;
  let bordered = false;
  let reason: string | null = null;
  let isAbnormal = false;

  switch (d.status) {
    case "collect_failed":
      tone = "collect_failed";
      color = STATUS_COLOR.collect_failed;
      bordered = true;
      reason = "采集失败";
      isAbnormal = true;
      break;
    case "no_data":
      tone = "no_data";
      color = STATUS_COLOR.no_data;
      reason = "无数据";
      isAbnormal = true;
      break;
    case "not_run":
      tone = "not_run";
      color = STATUS_COLOR.not_run;
      reason = "未运行";
      isAbnormal = true;
      break;
    case "critical":
      tone = "P0";
      color = SEV_COLOR.P0;
      bordered = true;
      reason = code ? `P0 · ${codeLabel(code)}` : "P0";
      isAbnormal = true;
      break;
    case "warning": {
      const lvl = (d.risk_level ?? "").toUpperCase() === "P2" ? "P2" : "P1";
      tone = lvl;
      color = SEV_COLOR[lvl];
      bordered = true;
      reason = code ? `${lvl} · ${codeLabel(code)}` : lvl;
      isAbnormal = true;
      break;
    }
    case "info":
      tone = "P3";
      color = SEV_COLOR.P3;
      reason = code ? `P3 · ${codeLabel(code)}` : "P3 提示";
      break;
    case "parse_warning":
      tone = "parse_warning";
      color = STATUS_COLOR.parse_warning;
      bordered = true;
      reason = "解析待确认";
      isAbnormal = true;
      break;
    case "healthy":
    default:
      tone = "healthy";
      color = STATUS_COLOR.healthy;
      break;
  }

  return {
    deviceId: d.device_id,
    shortName,
    vendorModel,
    tone,
    color,
    bordered,
    reason,
    isAbnormal,
    rank: TONE_RANK[tone],
  };
}

export interface FleetModel {
  tiers: WallFleetTier[];
  initialDensity: FleetDensity;
  extraLegend: { label: string; color: string }[];
  abnormalTiles: WallFleetTile[];
}

export function buildFleetModel(
  fleet: FleetPayload,
  analysis: AnalysisView,
  shortNames: Map<string, string>,
  locked: boolean,
): FleetModel {
  const primaryCodes = primaryRiskCodeMap(analysis);
  const grouped = new Map<string, WallFleetTile[]>();
  for (const def of TIER_DEFS) grouped.set(def.key, []);

  for (const d of fleet.devices) {
    const rawRole = (d.role ?? "").trim().toLowerCase();
    const key =
      rawRole === "core" || rawRole === "border" || rawRole === "aggregation" || rawRole === "access"
        ? rawRole
        : "other";
    const tile = classifyDeviceTile(d, shortNames.get(d.device_id) ?? d.device_id, primaryCodes);
    grouped.get(key)!.push(tile);
  }

  const tiers: WallFleetTier[] = [];
  const presentTones = new Set<WallTileTone>();
  const abnormalTiles: WallFleetTile[] = [];

  for (const def of TIER_DEFS) {
    const tiles = (grouped.get(def.key) ?? []).sort((a, b) => a.deviceId.localeCompare(b.deviceId));
    if (tiles.length === 0) continue;
    const counts = {
      total: tiles.length,
      healthy: 0,
      p3: 0,
      p2: 0,
      p1: 0,
      p0: 0,
      collectFailed: 0,
      parseWarning: 0,
      other: 0,
    };
    for (const t of tiles) {
      presentTones.add(t.tone);
      if (t.isAbnormal) abnormalTiles.push(t);
      if (t.tone === "healthy") counts.healthy += 1;
      else if (t.tone === "P3") counts.p3 += 1;
      else if (t.tone === "P2") counts.p2 += 1;
      else if (t.tone === "P1") counts.p1 += 1;
      else if (t.tone === "P0") counts.p0 += 1;
      else if (t.tone === "collect_failed") counts.collectFailed += 1;
      else if (t.tone === "parse_warning") counts.parseWarning += 1;
      else counts.other += 1;
    }
    tiers.push({
      key: def.key,
      label: def.label,
      columns: def.columns,
      tiles,
      counts,
    });
  }

  abnormalTiles.sort((a, b) => a.rank - b.rank || a.deviceId.localeCompare(b.deviceId));

  const extraLegend: { label: string; color: string }[] = [];
  if (presentTones.has("collect_failed")) extraLegend.push({ label: "采集失败", color: STATUS_COLOR.collect_failed });
  if (presentTones.has("parse_warning")) extraLegend.push({ label: "解析待确认", color: STATUS_COLOR.parse_warning });
  if (presentTones.has("not_run")) extraLegend.push({ label: "未运行", color: STATUS_COLOR.not_run });
  if (presentTones.has("no_data")) extraLegend.push({ label: "无数据", color: STATUS_COLOR.no_data });

  // Initial density estimation (refined by DOM scrollHeight measurement in FleetScene).
  const totalDevices = fleet.devices.length;
  const availableH = locked ? 864 : 792;
  const legendReserve = 50;
  let initialDensity: FleetDensity = "cards";

  if (totalDevices > 60) {
    initialDensity = "summary";
  } else if (totalDevices > 24) {
    initialDensity = "compact";
  } else {
    const estCardsHeight =
      tiers.reduce((acc, tier, idx) => {
        const rows = Math.ceil(tier.tiles.length / tier.columns);
        const rowH = tier.columns >= 7 ? 140 : 111;
        return acc + rows * rowH + Math.max(0, rows - 1) * 14 + (idx > 0 ? 18 : 0);
      }, 0) + legendReserve;
    if (estCardsHeight > availableH) {
      initialDensity = "compact";
    }
  }

  return { tiers, initialDensity, extraLegend, abnormalTiles };
}

// ---------------------------------------------------------------- Risks Scene

export interface EvidenceMetric {
  value: string;
  label: string;
}

/**
 * Same rule as ``load_day._env_fault_ids``: a fault word in the state and not an
 * empty slot. Absent / NotSupply / "-" are not evidence of a fault (LAN-172).
 */
function isFaultState(state: string): boolean {
  const s = state.trim().toLowerCase();
  if (!s || s.includes("absent")) return false;
  return ["fault", "fail", "abnormal", "error"].some((tok) => s.includes(tok));
}

export function extractRiskEvidence(risk: RiskRow, card: DeviceCard | undefined): EvidenceMetric[] {
  if (!card) return [];
  const code = (risk.code ?? "").toLowerCase();

  if (code === "cpu_critical" || code === "cpu_high" || code === "mem_critical" || code === "mem_high" || code === "memory_high") {
    const out: EvidenceMetric[] = [];
    if (typeof card.cpu === "number") out.push({ value: `${card.cpu}%`, label: "CPU" });
    if (typeof card.cpu_delta === "number") out.push({ value: signed(card.cpu_delta, 0), label: "较昨日（百分点）" });
    if (typeof card.memory === "number") out.push({ value: `${card.memory}%`, label: "内存" });
    return out;
  }

  if (code === "env_power_fault" || code === "alarm_power_fault" || code === "alarm_power_absent") {
    const out: EvidenceMetric[] = [];
    // LAN-172: empty slots are not missing supplies; divide by modules present.
    const powerBase = typeof card.power?.present === "number" ? card.power.present : card.power?.count;
    if (card.power && typeof card.power.supplying === "number" && typeof powerBase === "number") {
      out.push({ value: `${card.power.supplying} / ${powerBase}`, label: "电源在供电" });
    }
    const badState = Object.entries(card.power?.states ?? {}).find(
      ([state]) => isFaultState(state) || (code === "alarm_power_absent" && /absent/i.test(state)),
    );
    if (badState) {
      out.push({ value: `${badState[0]} × ${badState[1]}`, label: "异常电源状态" });
    }
    return out;
  }

  if (code === "env_fan_fault") {
    const out: EvidenceMetric[] = [];
    if (card.fans && typeof card.fans.present === "number" && typeof card.fans.count === "number") {
      out.push({ value: `${card.fans.present} / ${card.fans.count}`, label: "风扇在位" });
    }
    const badState = Object.entries(card.fans?.states ?? {}).find(([state]) => isFaultState(state));
    if (badState) {
      out.push({ value: `${badState[0]} × ${badState[1]}`, label: "异常风扇状态" });
    }
    return out;
  }

  return [];
}

export interface P3GroupSummary {
  total: number;
  groups: { code: string; label: string; count: number }[];
}

export function buildP3Summary(risks: RiskRow[] | undefined): P3GroupSummary {
  const map = new Map<string, number>();
  let total = 0;
  for (const r of risks ?? []) {
    if ((r.severity ?? "").toUpperCase() !== "P3") continue;
    const code = r.code ?? "alarm_other";
    map.set(code, (map.get(code) ?? 0) + 1);
    total += 1;
  }
  const groups = [...map.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .map(([code, count]) => ({ code, label: codeLabel(code), count }));
  return { total, groups };
}

// ---------------------------------------------------------------- Trend Scene

export interface TrendPointModel {
  date: string;
  shortDate: string;
  hasAnalysis: boolean;
  healthyRate: number | null;
  needAction: number | null;
  barColor: string;
  isCurrent: boolean;
}

export interface TrendModel {
  todayRate: number | null;
  avgRate: number | null;
  minRate: number | null;
  p0Days: number;
  yMin: number;
  yTicks: number[];
  maxNeedAction: number;
  points: TrendPointModel[];
}

export function buildTrendModel(
  timeline: TimelinePayload,
  fleet: FleetPayload | null,
  currentDate: string,
): TrendModel {
  const series = timeline.series ?? [];
  const validRates: number[] = [];
  let p0Days = 0;
  let maxNeedAction = 0;

  const points: TrendPointModel[] = series.map((p, idx) => {
    const hasAnalysis = Boolean(p.has_analysis);
    const rate = hasAnalysis && typeof p.healthy_rate === "number" ? p.healthy_rate : null;
    if (rate !== null) validRates.push(rate);
    if (hasAnalysis && (p.severity?.P0 ?? 0) > 0) p0Days += 1;

    const needAction =
      hasAnalysis && typeof p.inspected === "number" && typeof p.healthy_devices === "number"
        ? Math.max(0, p.inspected - p.healthy_devices)
        : null;
    if (needAction !== null && needAction > maxNeedAction) {
      maxNeedAction = needAction;
    }

    const isCurrent = p.date === currentDate || (idx === series.length - 1 && !series.some((s) => s.date === currentDate));
    return {
      date: p.date,
      shortDate: shortDate(p.date),
      hasAnalysis,
      healthyRate: rate,
      needAction,
      barColor: isCurrent ? dayRiskColor(p.risk_level) : "#3a3d45",
      isCurrent,
    };
  });

  const lastWithAnalysis = [...points].reverse().find((p) => p.healthyRate !== null);
  const todayRate =
    typeof fleet?.analysis?.healthy_rate === "number"
      ? fleet.analysis.healthy_rate
      : (lastWithAnalysis?.healthyRate ?? null);
  const avgRate = validRates.length
    ? Math.round(validRates.reduce((a, b) => a + b, 0) / validRates.length)
    : null;
  const minRate = validRates.length ? Math.min(...validRates) : null;

  const yMin = minRate !== null && minRate < 80 ? Math.max(0, Math.floor(minRate / 10) * 10) : 80;
  let yTicks: number[];
  if (yMin < 80) {
    const step = 100 - yMin > 60 ? 20 : 10;
    yTicks = [];
    for (let v = yMin; v <= 100; v += step) {
      yTicks.push(v);
    }
    if (yTicks[yTicks.length - 1] !== 100) yTicks.push(100);
  } else {
    yTicks = [80, 85, 90, 95, 100];
  }

  return {
    todayRate,
    avgRate,
    minRate,
    p0Days,
    yMin,
    yTicks,
    maxNeedAction: Math.max(maxNeedAction, 4),
    points,
  };
}

// ---------------------------------------------------------------- Delivery Scene

export interface DeliveryStep {
  key: string;
  time: string;
  planned: boolean;
  title: string;
  lines: string[];
  note?: string;
  done: boolean;
  isLast: boolean;
}

export function buildDeliverySteps(fleet: FleetPayload, dayRow: DayRow | undefined): DeliveryStep[] {
  const chain = nightlyChain(fleet, dayRow);
  const basic = fleet.runs?.basic ?? null;
  const standard = fleet.runs?.standard ?? null;
  const inspected = fleet.analysis?.inspected_count ?? fleet.day.counts.inspected ?? fleet.devices.length;
  const ratio = (r: FleetPayload["runs"]["basic"], fallbackCount: number) =>
    r ? `${r.succeeded_count ?? 0}/${r.eligible_count ?? r.attempted_count ?? fallbackCount}` : `${fallbackCount} 台设备`;

  return chain.map((stage, idx) => {
    const done =
      stage.key === "registry"
        ? stage.done || Boolean(fleet.day.exports?.registration_xlsx)
        : stage.done;
    const time = stage.actual ?? stage.at;
    const planned = stage.key === "registry" ? true : !stage.actual;

    if (stage.key === "basic") {
      return {
        key: stage.key,
        time,
        planned,
        title: stage.name,
        lines: [`${ratio(basic, inspected)}，只读命令采集`, "原始输出与结构化数据同时落盘"],
        done,
        isLast: idx === chain.length - 1,
      };
    }
    if (stage.key === "standard") {
      return {
        key: stage.key,
        time,
        planned,
        title: stage.name,
        lines: ["告警、环境、光模块、端口", `标准采集 ${ratio(standard, inspected)}`],
        done,
        isLast: idx === chain.length - 1,
      };
    }
    if (stage.key === "report") {
      return {
        key: stage.key,
        time,
        planned,
        title: stage.name,
        lines: ["风险分级 P0–P3、健康设备率", "处理建议带主机名和管理地址"],
        done,
        isLast: idx === chain.length - 1,
      };
    }
    return {
      key: stage.key,
      time,
      planned,
      title: "登记表与驾驶舱",
      lines: [
        stage.note ? `设备登记表：${stage.note}` : "设备登记表更新",
        "驾驶舱数据刷新，上班即可查看",
      ],
      note: stage.note,
      done,
      isLast: idx === chain.length - 1,
    };
  });
}

export const DELIVERY_PRINCIPLES: readonly { title: string; body: string | null }[] = [
  { title: "只读", body: "不改任何配置。" },
  { title: "不调用模型", body: "结果可复现。" },
  { title: "数据留在本机", body: null },
];
