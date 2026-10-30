export const DASH = "—";

export function num(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return DASH;
  return value.toLocaleString("zh-CN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function pct(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined) return DASH;
  return `${num(value, digits)}%`;
}

export function signed(value: number | null | undefined, digits = 1, unit = ""): string {
  if (value === null || value === undefined) return DASH;
  if (value === 0) return `±0${unit}`;
  const text = num(Math.abs(value), digits);
  return `${value > 0 ? "+" : "−"}${text}${unit}`;
}

export function bytes(value: number | null | undefined): string {
  if (value === null || value === undefined) return DASH;
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / 1024 / 1024).toFixed(2)} MB`;
}

export function kb(value: number | null | undefined): string {
  if (value === null || value === undefined) return DASH;
  return bytes(value * 1024);
}

export function duration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return DASH;
  if (seconds < 60) return `${seconds}s`;
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return s ? `${m}m ${String(s).padStart(2, "0")}s` : `${m}m`;
}

export function uptimeShort(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return DASH;
  const days = Math.floor(minutes / 1440);
  if (days >= 365) return `${(days / 365).toFixed(1)} 年`;
  if (days >= 1) return `${days} 天`;
  return `${Math.floor(minutes / 60)} 小时`;
}

export function timeOf(stamp: string | null | undefined): string {
  if (!stamp) return DASH;
  const match = /(\d{2}:\d{2}(?::\d{2})?)/.exec(stamp);
  return match ? match[1] : stamp;
}

export function shortDate(iso: string): string {
  return iso.slice(5);
}

const WEEK = ["日", "一", "二", "三", "四", "五", "六"];

export function weekday(iso: string): string {
  const d = new Date(`${iso}T00:00:00`);
  return Number.isNaN(d.getTime()) ? "" : `周${WEEK[d.getDay()]}`;
}

export function pad(value: number, width = 2): string {
  return String(value).padStart(width, "0");
}

export function shiftDate(iso: string, delta: number): string {
  const d = new Date(`${iso}T00:00:00`);
  d.setDate(d.getDate() + delta);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function sum(values: (number | null | undefined)[]): number {
  return values.reduce<number>((acc, v) => acc + (typeof v === "number" ? v : 0), 0);
}

/** Active alarm count, or N/E when the model rejects the alarm command (unevaluated). */
export function alarmText(alarms: { active_count?: number | null; outcome?: string | null } | null | undefined): string {
  if (!alarms) return DASH;
  if (alarms.outcome === "unevaluated") return "N/E";
  return alarms.active_count === null || alarms.active_count === undefined ? DASH : String(alarms.active_count);
}

export function devNo(id: string): string {
  const m = /(\d+)$/.exec(id);
  return m ? pad(Number(m[1])) : id;
}
