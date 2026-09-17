import { apiQuery } from "../api/client";
import { MISSING_DAY_COPY, NULL_COUNT_DISPLAY, isMissingDay } from "../dashboard/format";
import { formatNullablePercent } from "../device/format";
import type { DayDevice, DayPayload, OverviewPayload } from "../api/types";

export { MISSING_DAY_COPY, NULL_COUNT_DISPLAY, isMissingDay };

export function dashboardHref(date: string | null): string {
  return date ? `/${apiQuery(date)}` : "/";
}

export function deviceName(device: DayDevice): string {
  if (device.hostname) {
    return device.hostname;
  }
  return device.device_id;
}

export function dashIfMissing(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") {
    return NULL_COUNT_DISPLAY;
  }
  return value;
}

export function backupLabel(device: DayDevice): string {
  return dashIfMissing(device.backup_status_label || device.backup_status);
}

export function resourceLabel(device: DayDevice): string {
  return `${formatNullablePercent(device.cpu_percent)} / ${formatNullablePercent(device.memory_percent)}`;
}

export function dayIsMissing(
  day: DayPayload | null,
  overview: OverviewPayload | null,
): boolean {
  const dayStatus = overview?.day_status ?? day?.day_status ?? "";
  const dataPresent = overview?.data_present ?? day?.data_present ?? true;
  return isMissingDay(dayStatus, dataPresent);
}
