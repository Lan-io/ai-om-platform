export const DISPLAY_STATUSES = [
  "healthy",
  "info",
  "parse_warning",
  "warning",
  "critical",
  "collect_failed",
  "not_run",
  "no_data",
] as const;

export type DisplayStatus = (typeof DISPLAY_STATUSES)[number];

export const STATUS_LABELS: Record<DisplayStatus, string> = {
  healthy: "健康",
  info: "提示",
  parse_warning: "解析提示",
  warning: "中风险",
  critical: "高风险",
  collect_failed: "采集失败",
  not_run: "未跑",
  no_data: "无数据",
};

export function isDisplayStatus(value: string): value is DisplayStatus {
  return (DISPLAY_STATUSES as readonly string[]).includes(value);
}

/** Unknown status uses no_data — never healthy. */
export function cellStatusClass(status: string): string {
  const key = isDisplayStatus(status) ? status : "no_data";
  return `cell-status-${key}`;
}

export function statusLabel(status: string): string {
  if (isDisplayStatus(status)) {
    return STATUS_LABELS[status];
  }
  return status;
}

export function deviceHref(deviceId: string, date?: string): string {
  if (date) {
    return `/device/${encodeURIComponent(deviceId)}?date=${encodeURIComponent(date)}`;
  }
  return `/device/${encodeURIComponent(deviceId)}`;
}
