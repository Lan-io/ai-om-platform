import type { DayDevice, HistoryDevice, HistoryPayload, OverviewPayload } from "../api/types";
import { isMissingDay, NULL_COUNT_DISPLAY } from "./format";

/** Display-only. Matches settings.yaml defaults; does not change scoring. */
export const CPU_DISPLAY_THRESHOLD = 80;
export const MEMORY_DISPLAY_THRESHOLD = 90;

export function uniqueSorted(values: Array<string | null | undefined>): string[] {
  const found = new Set<string>();
  for (const value of values) {
    const text = (value ?? "").trim();
    if (text) {
      found.add(text);
    }
  }
  return [...found].sort();
}

export function filterHistoryDevices(
  devices: HistoryDevice[],
  sites: string[],
  roles: string[],
): HistoryDevice[] {
  return devices.filter((device) => {
    if (sites.length > 0 && !sites.includes((device.site ?? "").trim())) {
      return false;
    }
    if (roles.length > 0 && !roles.includes((device.role ?? "").trim())) {
      return false;
    }
    return true;
  });
}

function cellStatus(device: HistoryDevice, day: string): string {
  const cell = device.cells.find((item) => item.date === day);
  return cell?.status ?? "no_data";
}

/** A day counts when at least one cell is not `no_data`. */
export function dayHasAnyData(history: HistoryPayload, day: string): boolean {
  return history.devices.some((device) => cellStatus(device, day) !== "no_data");
}

export function collectCoverage(history: HistoryPayload): { have: number; total: number } {
  const total = history.days.length;
  let have = 0;
  for (const day of history.days) {
    if (dayHasAnyData(history, day)) {
      have += 1;
    }
  }
  return { have, total };
}

export function latestDataDate(history: HistoryPayload): string | null {
  for (let index = history.days.length - 1; index >= 0; index -= 1) {
    const day = history.days[index];
    if (day && dayHasAnyData(history, day)) {
      return day;
    }
  }
  return null;
}

export function countClockUnreliable(devices: DayDevice[]): number {
  const ids = new Set<string>();
  for (const device of devices) {
    if (device.clock_unreliable === true) {
      ids.add(device.device_id);
      continue;
    }
    if ((device.risks ?? []).some((event) => event.clock_unreliable === true)) {
      ids.add(device.device_id);
    }
  }
  return ids.size;
}

export function countParseWarning(devices: DayDevice[]): number {
  return devices.filter((device) => device.parse_warning === true).length;
}

export function countResourceOverThreshold(devices: DayDevice[]): number {
  return devices.filter((device) => {
    const cpu = device.cpu_percent;
    const mem = device.memory_percent;
    const cpuHit = typeof cpu === "number" && cpu >= CPU_DISPLAY_THRESHOLD;
    const memHit = typeof mem === "number" && mem >= MEMORY_DISPLAY_THRESHOLD;
    return cpuHit || memHit;
  }).length;
}

export function countBySite(
  devices: HistoryDevice[],
): Array<{ site: string; count: number }> {
  const map = new Map<string, number>();
  for (const device of devices) {
    const site = (device.site ?? "").trim();
    if (!site) {
      continue;
    }
    map.set(site, (map.get(site) ?? 0) + 1);
  }
  return [...map.entries()]
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([site, count]) => ({ site, count }));
}

export function sidebarDayLine(overview: OverviewPayload): string {
  const missing = isMissingDay(overview.day_status, overview.data_present);
  const presence = missing ? "无数据" : "有数据";
  const failed =
    overview.counts.failed === null || overview.counts.failed === undefined
      ? NULL_COUNT_DISPLAY
      : String(overview.counts.failed);
  return `${presence} · 失败 ${failed}`;
}
