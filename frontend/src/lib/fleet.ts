import type { DeviceCard, FleetPayload } from "../api/types";
import { sum } from "./format";
import { STATUS_ORDER, asStatus } from "./status";

export interface FleetTotals {
  devices: number;
  ifTotal: number;
  ifUp: number;
  ifDown: number;
  ifAdmin: number;
  errIn: number;
  errOut: number;
  errInTotal: number | null;
  errOutTotal: number | null;
  errReportedDevices: number;
  errAffectedDevices: number;
  psuCount: number;
  psuPresent: number;
  psuSupplying: number;
  psuSupplyingKnown: number;
  fanCount: number;
  fanPresent: number;
  sensors: number;
  tempMax: number | null;
  tempHot: DeviceCard | null;
  headroomHot: DeviceCard | null;
  alarmsActive: number;
  alarmDevices: number;
  /** Devices whose alarm chain accepted no table: not zero alarms, not normal. */
  alarmUnevaluated: number;
  traps: number;
  logs24h: number;
  backupBytes: number;
  backupCollected: number;
  backupChanged: DeviceCard[];
  ntpUnsync: DeviceCard[];
  parseWarningDevices: number;
  resourceHighMeasured: number;
  cmdOk: number;
  cmdTotal: number;
  rawBytes: number;
  stacks: number;
  statusCounts: Record<string, number>;
  vendors: [string, number][];
  roles: [string, number][];
  roleCounts: [string, number][];
  avgCpu: number | null;
  avgMem: number | null;
}

const ROLE_CHIP_ORDER = ["core", "aggregation", "border", "access", "management"];

/**
 * Single source of truth for the count of devices at risk (P0–P3).
 *
 * - analysis === null -> null (display as "—", never 0)
 * - analysis.risks is an array -> unique device_id count (empty array -> 0)
 * - fallback to fleet.day.counts.risk_total (backend union of risk devices)
 * - never reads analysis.counts.risk_devices (omits collect_failed devices)
 */
export function riskDeviceCount(fleet: FleetPayload): number | null {
  const a = fleet.analysis;
  if (a === null) return null;
  if (Array.isArray(a.risks)) {
    const ids = new Set<string>();
    for (const row of a.risks) {
      const id = typeof row?.device_id === "string" ? row.device_id.trim() : "";
      if (id) ids.add(id);
    }
    return ids.size;
  }
  const fallback = fleet.day?.counts?.risk_total;
  if (typeof fallback === "number" && !Number.isNaN(fallback)) {
    return fallback;
  }
  return null;
}

/**
 * Sum of physical interface error counters, strictly distinguishing null from 0.
 * Returns null when neither error_in_sum nor error_out_sum is reported.
 */
export function interfaceErrorSum(iface: DeviceCard["interfaces"]): number | null {
  if (!iface) return null;
  const hasIn = typeof iface.error_in_sum === "number" && !Number.isNaN(iface.error_in_sum);
  const hasOut = typeof iface.error_out_sum === "number" && !Number.isNaN(iface.error_out_sum);
  if (!hasIn && !hasOut) return null;
  return (hasIn ? (iface.error_in_sum as number) : 0) + (hasOut ? (iface.error_out_sum as number) : 0);
}

/**
 * Temperature tone derived from abnormal sensor count and thermal headroom ratio.
 * Returns null when neither abnormal nor headroom thresholds are tripped.
 */
export function tempTone(temp: DeviceCard["temperature"]): "critical" | "warning" | "medium" | null {
  if (!temp) return null;
  if ((temp.abnormal ?? 0) > 0) return "critical";
  if (typeof temp.headroom_ratio === "number" && !Number.isNaN(temp.headroom_ratio)) {
    if (temp.headroom_ratio >= 0.85) return "warning";
    if (temp.headroom_ratio >= 0.75) return "medium";
  }
  return null;
}

export const TEMP_TONE_VAR: Record<"critical" | "warning" | "medium", string> = {
  critical: "var(--st-critical)",
  warning: "var(--st-warning)",
  medium: "var(--st-medium)",
};

function tally(values: (string | undefined | null)[]): [string, number][] {
  const m = new Map<string, number>();
  values.forEach((v) => m.set(v ?? "—", (m.get(v ?? "—") ?? 0) + 1));
  return [...m.entries()].sort((a, b) => b[1] - a[1]);
}

function tallyRoles(cards: DeviceCard[]): [string, number][] {
  const m = new Map<string, number>();
  for (const c of cards) {
    const r = typeof c.role === "string" ? c.role.trim() : "";
    if (!r) continue;
    m.set(r, (m.get(r) ?? 0) + 1);
  }
  return [...m.entries()].sort((a, b) => {
    const ia = ROLE_CHIP_ORDER.indexOf(a[0]);
    const ib = ROLE_CHIP_ORDER.indexOf(b[0]);
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a[0].localeCompare(b[0]);
  });
}

export function fleetTotals(fleet: FleetPayload): FleetTotals {
  const d = fleet.devices;
  let tempMax: number | null = null;
  let tempHot: DeviceCard | null = null;
  let bestHeadroom = -1;
  let headroomHot: DeviceCard | null = null;
  let errInAcc = 0;
  let errOutAcc = 0;
  let hasAnyErrIn = false;
  let hasAnyErrOut = false;
  let errReportedDevices = 0;
  let errAffectedDevices = 0;
  let psuSupplyingKnown = 0;

  for (const c of d) {
    const t = c.temperature?.max_c;
    if (typeof t === "number" && (tempMax === null || t > tempMax)) {
      tempMax = t;
      tempHot = c;
    }
    const hr = c.temperature?.headroom_ratio;
    if (typeof hr === "number" && !Number.isNaN(hr) && hr > bestHeadroom) {
      bestHeadroom = hr;
      headroomHot = c;
    }
    const eIn = c.interfaces?.error_in_sum;
    const eOut = c.interfaces?.error_out_sum;
    if (typeof eIn === "number" && !Number.isNaN(eIn)) {
      hasAnyErrIn = true;
      errInAcc += eIn;
    }
    if (typeof eOut === "number" && !Number.isNaN(eOut)) {
      hasAnyErrOut = true;
      errOutAcc += eOut;
    }
    const errSum = interfaceErrorSum(c.interfaces);
    if (errSum !== null) {
      errReportedDevices += 1;
      if (errSum > 0) errAffectedDevices += 1;
    }
    if (typeof c.power?.supplying === "number" && !Number.isNaN(c.power.supplying)) {
      psuSupplyingKnown += 1;
    }
  }
  const statusCounts: Record<string, number> = {};
  STATUS_ORDER.forEach((s) => (statusCounts[s] = 0));
  d.forEach((c) => (statusCounts[asStatus(c.status)] += 1));
  const cpus = d.map((c) => c.cpu).filter((v): v is number => typeof v === "number");
  const mems = d.map((c) => c.memory).filter((v): v is number => typeof v === "number");
  return {
    devices: d.length,
    ifTotal: sum(d.map((c) => c.interfaces?.total)),
    ifUp: sum(d.map((c) => c.interfaces?.up)),
    ifDown: sum(d.map((c) => c.interfaces?.down)),
    ifAdmin: sum(d.map((c) => c.interfaces?.admin_down)),
    errIn: sum(d.map((c) => c.interfaces?.error_in_sum)),
    errOut: sum(d.map((c) => c.interfaces?.error_out_sum)),
    errInTotal: hasAnyErrIn ? errInAcc : null,
    errOutTotal: hasAnyErrOut ? errOutAcc : null,
    errReportedDevices,
    errAffectedDevices,
    psuCount: sum(d.map((c) => c.power?.count)),
    psuPresent: sum(d.map((c) => c.power?.present)),
    psuSupplying: sum(d.map((c) => c.power?.supplying)),
    psuSupplyingKnown,
    fanCount: sum(d.map((c) => c.fans?.count)),
    fanPresent: sum(d.map((c) => c.fans?.present)),
    sensors: sum(d.map((c) => c.temperature?.count)),
    tempMax,
    tempHot,
    headroomHot: headroomHot ?? tempHot,
    alarmsActive: sum(d.map((c) => c.alarms?.active_count)),
    alarmDevices: d.filter((c) => (c.alarms?.active_count ?? 0) > 0).length,
    alarmUnevaluated: d.filter((c) => c.alarms?.outcome === "unevaluated").length,
    traps: sum(d.map((c) => c.alarms?.trap_count)),
    logs24h: sum(d.map((c) => c.alarms?.log_24h)),
    backupBytes: sum(d.map((c) => c.backup.bytes)),
    backupCollected: d.filter((c) => c.backup.collected === true).length,
    backupChanged: d.filter((c) => c.backup.status === "changed"),
    ntpUnsync: d.filter((c) => c.ntp_synchronized === false),
    parseWarningDevices: d.filter((c) => c.parse_warning).length,
    resourceHighMeasured: d.filter(
      (c) => (typeof c.cpu === "number" && c.cpu >= 80) || (typeof c.memory === "number" && c.memory >= 80),
    ).length,
    cmdOk: sum(d.flatMap((c) => [c.collect.basic?.commands_ok, c.collect.standard?.commands_ok])),
    cmdTotal: sum(d.flatMap((c) => [c.collect.basic?.commands_total, c.collect.standard?.commands_total])),
    rawBytes: sum(d.flatMap((c) => [c.collect.basic?.bytes, c.collect.standard?.bytes])),
    stacks: d.filter((c) => (c.stack?.members ?? 0) > 1).length,
    statusCounts,
    vendors: tally(d.map((c) => c.vendor)),
    roles: tally(d.map((c) => c.role)),
    roleCounts: tallyRoles(d),
    avgCpu: cpus.length ? Math.round((sum(cpus) / cpus.length) * 10) / 10 : null,
    avgMem: mems.length ? Math.round((sum(mems) / mems.length) * 10) / 10 : null,
  };
}

export const STATUS_COLOR: Record<string, string> = {
  critical: "var(--st-critical)",
  collect_failed: "var(--st-failed)",
  warning: "var(--st-warning)",
  parse_warning: "var(--st-parse)",
  info: "var(--st-info)",
  healthy: "var(--st-healthy)",
  not_run: "var(--st-notrun)",
  no_data: "var(--st-nodata)",
};

export const SEV_COLOR: Record<string, string> = {
  P0: "var(--st-critical)",
  P1: "var(--st-warning)",
  P2: "var(--st-medium)",
  P3: "var(--st-info)",
};

export const OUTCOME_COLOR: Record<string, string> = {
  ok: "var(--st-healthy)",
  fail: "var(--st-failed)",
  alarm: "var(--st-warning)",
  other: "var(--st-medium)",
  parse_warning: "var(--st-parse)",
};
