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
  psuCount: number;
  psuPresent: number;
  fanCount: number;
  fanPresent: number;
  sensors: number;
  tempMax: number | null;
  tempHot: DeviceCard | null;
  alarmsActive: number;
  alarmDevices: number;
  /** Devices whose alarm chain accepted no table: not zero alarms, not normal. */
  alarmUnevaluated: number;
  traps: number;
  logs24h: number;
  backupBytes: number;
  backupChanged: DeviceCard[];
  ntpUnsync: DeviceCard[];
  cmdOk: number;
  cmdTotal: number;
  rawBytes: number;
  stacks: number;
  statusCounts: Record<string, number>;
  vendors: [string, number][];
  roles: [string, number][];
  avgCpu: number | null;
  avgMem: number | null;
}

function tally(values: (string | undefined | null)[]): [string, number][] {
  const m = new Map<string, number>();
  values.forEach((v) => m.set(v ?? "—", (m.get(v ?? "—") ?? 0) + 1));
  return [...m.entries()].sort((a, b) => b[1] - a[1]);
}

export function fleetTotals(fleet: FleetPayload): FleetTotals {
  const d = fleet.devices;
  let tempMax: number | null = null;
  let tempHot: DeviceCard | null = null;
  for (const c of d) {
    const t = c.temperature?.max_c;
    if (typeof t === "number" && (tempMax === null || t > tempMax)) {
      tempMax = t;
      tempHot = c;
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
    psuCount: sum(d.map((c) => c.power?.count)),
    psuPresent: sum(d.map((c) => c.power?.present)),
    fanCount: sum(d.map((c) => c.fans?.count)),
    fanPresent: sum(d.map((c) => c.fans?.present)),
    sensors: sum(d.map((c) => c.temperature?.count)),
    tempMax,
    tempHot,
    alarmsActive: sum(d.map((c) => c.alarms?.active_count)),
    alarmDevices: d.filter((c) => (c.alarms?.active_count ?? 0) > 0).length,
    alarmUnevaluated: d.filter((c) => c.alarms?.outcome === "unevaluated").length,
    traps: sum(d.map((c) => c.alarms?.trap_count)),
    logs24h: sum(d.map((c) => c.alarms?.log_24h)),
    backupBytes: sum(d.map((c) => c.backup.bytes)),
    backupChanged: d.filter((c) => c.backup.status === "changed"),
    ntpUnsync: d.filter((c) => c.ntp_synchronized === false),
    cmdOk: sum(d.flatMap((c) => [c.collect.basic?.commands_ok, c.collect.standard?.commands_ok])),
    cmdTotal: sum(d.flatMap((c) => [c.collect.basic?.commands_total, c.collect.standard?.commands_total])),
    rawBytes: sum(d.flatMap((c) => [c.collect.basic?.bytes, c.collect.standard?.bytes])),
    stacks: d.filter((c) => (c.stack?.members ?? 0) > 1).length,
    statusCounts,
    vendors: tally(d.map((c) => c.vendor)),
    roles: tally(d.map((c) => c.role)),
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
