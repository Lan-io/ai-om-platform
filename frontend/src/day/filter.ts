import type { DayDevice } from "../api/types";

/** Client-side filters over LAN-48 devices[]. No new API. */
export const DAY_FILTERS = [
  "all",
  "p0",
  "p1",
  "p2",
  "p3",
  "collect_failed",
] as const;

export type DayFilter = (typeof DAY_FILTERS)[number];

export const DAY_FILTER_LABELS: Record<DayFilter, string> = {
  all: "全部",
  p0: "P0",
  p1: "P1",
  p2: "P2",
  p3: "P3",
  collect_failed: "采集失败",
};

/**
 * Match one device against a filter.
 * collect_failed is its own bucket — never treat fail as P0.
 * not_run / no_data only match "all".
 */
export function matchesDayFilter(device: DayDevice, filter: DayFilter): boolean {
  if (filter === "all") {
    return true;
  }
  const status = device.status ?? "";
  const risk = device.risk_level ?? "";
  if (filter === "p0") {
    return risk === "P0" || status === "critical";
  }
  if (filter === "p1") {
    return risk === "P1";
  }
  if (filter === "p2") {
    return risk === "P2";
  }
  if (filter === "p3") {
    return risk === "P3" || status === "info";
  }
  if (filter === "collect_failed") {
    return status === "collect_failed";
  }
  return false;
}

export function filterDayDevices(
  devices: DayDevice[],
  filter: DayFilter,
): DayDevice[] {
  return devices.filter((device) => matchesDayFilter(device, filter));
}
