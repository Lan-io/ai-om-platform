import type { DeviceDayPayload } from "../api/types";
import { isClockUntrusted } from "./clock";

export type TrendPoint = {
  date: string;
  status: string;
  cpu: number | null;
  mem: number | null;
  clockUntrusted: boolean;
};

/** Keep 0 as 0. Only null/undefined become gaps. */
export function numericOrNull(value: number | null | undefined): number | null {
  if (value === null || value === undefined) {
    return null;
  }
  return value;
}

/**
 * Align LAN-48 `history[]` onto `days[]` (collection dates).
 * Missing days and missing cpu/mem stay null so the chart can disconnect.
 * Never use a device-reported clock as the trend axis.
 */
export function alignHistoryPoints(
  days: string[],
  history: DeviceDayPayload[],
): TrendPoint[] {
  const byDate = new Map<string, DeviceDayPayload>();
  for (const item of history) {
    byDate.set(item.date, item);
  }
  return days.map((date) => {
    const item = byDate.get(date);
    return {
      date,
      status: item?.status ?? "no_data",
      cpu: numericOrNull(item?.cpu_percent),
      mem: numericOrNull(item?.memory_percent),
      clockUntrusted: isClockUntrusted(item),
    };
  });
}

export function anyClockUntrusted(points: TrendPoint[]): boolean {
  return points.some((point) => point.clockUntrusted);
}
