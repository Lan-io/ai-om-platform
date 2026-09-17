import { MISSING_DAY_COPY, NULL_COUNT_DISPLAY } from "../dashboard/format";
import type { DeviceDayPayload } from "../api/types";

export const UNKNOWN_DEVICE_COPY = "清单或索引中无此设备";
export const NO_DEVICE_ID_COPY = "从态势矩阵点入一台设备，或打开 /device/<id>。";
export const CLOCK_UNTRUSTED_COPY = "时钟不可信";
export const NTP_MISSING_COPY = NULL_COUNT_DISPLAY;

export { MISSING_DAY_COPY, NULL_COUNT_DISPLAY };

/** Null metrics stay as em-dash. Never coerce missing to 0. */
export function formatNullableCount(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return NULL_COUNT_DISPLAY;
  }
  return String(value);
}

export function formatNullablePercent(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return NULL_COUNT_DISPLAY;
  }
  return `${value}%`;
}

export function isMissingDeviceDay(status: string | null | undefined): boolean {
  return status === "no_data";
}

export function dashIfMissing(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") {
    return NULL_COUNT_DISPLAY;
  }
  return value;
}

export function collectStateLabel(device: DeviceDayPayload): string {
  if (device.status === "no_data") {
    return "缺日";
  }
  if (device.status === "collect_failed") {
    return "采集失败";
  }
  if (device.status === "not_run") {
    return "未跑";
  }
  if (device.basic_status === "ok" || device.standard_status === "ok") {
    return "采集成功";
  }
  if (device.basic_status === "fail" || device.standard_status === "fail") {
    return "采集失败";
  }
  return NULL_COUNT_DISPLAY;
}

export function riskEventCount(device: DeviceDayPayload): number | null {
  if (device.status === "no_data" || device.status === "not_run") {
    return null;
  }
  if (!device.risks) {
    return null;
  }
  return device.risks.length;
}

export function unresolvedDays(device: DeviceDayPayload): number | null {
  if (device.status === "no_data" || device.status === "not_run") {
    return null;
  }
  const values: number[] = [];
  for (const event of device.risks ?? []) {
    if (typeof event.consecutive_days === "number") {
      values.push(event.consecutive_days);
    }
  }
  if (values.length === 0) {
    return null;
  }
  return Math.max(...values);
}

export function unresolvedDaysLabel(device: DeviceDayPayload): string {
  const days = unresolvedDays(device);
  if (days === null) {
    return NULL_COUNT_DISPLAY;
  }
  return `${days} 天`;
}

export function ntpLabel(device: DeviceDayPayload): string {
  if (device.ntp_ok === true) {
    return "同步";
  }
  if (device.ntp_ok === false) {
    return "未同步";
  }
  return NTP_MISSING_COPY;
}

export function backupLabel(device: DeviceDayPayload): string {
  return dashIfMissing(device.backup_status_label || device.backup_status);
}
