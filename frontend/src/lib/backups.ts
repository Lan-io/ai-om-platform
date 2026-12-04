// Config-backup calendar model (LAN-170). Pure functions, no DOM: unit-tested with node --test.
import type { BackupCell, BackupStatus } from "../api/types";

/** Status names follow the daily report (docs/reporting.md). */
export const BACKUP_STATUS_LABEL: Record<BackupStatus, string> = {
  changed: "有变更",
  unchanged: "与上次相同",
  first: "有备份",
  missing: "缺当日",
  none: "未采集",
};

export interface CellModel {
  /** Version band parity for `unchanged` cells (alternates after each change); null otherwise. */
  band: 0 | 1 | null;
  /** Draw the 2px band link to the neighbouring cell (both cells unchanged). */
  linkLeft: boolean;
  linkRight: boolean;
}

/**
 * Version bands: consecutive `unchanged` days are one version. Every `changed` cell starts a
 * new version, so the parity flips and the band breaks; any other status also breaks the link.
 */
export function computeRowModel(cells: readonly Pick<BackupCell, "status">[]): CellModel[] {
  let changes = 0;
  const out: CellModel[] = cells.map((cell) => {
    if (cell.status === "changed") changes += 1;
    return {
      band: cell.status === "unchanged" ? ((changes % 2) as 0 | 1) : null,
      linkLeft: false,
      linkRight: false,
    };
  });
  for (let i = 1; i < cells.length; i++) {
    if (cells[i].status === "unchanged" && cells[i - 1].status === "unchanged") {
      out[i].linkLeft = true;
      out[i - 1].linkRight = true;
    }
  }
  return out;
}

/** The day to roll back to from a change: the last day of the previous version. */
export function rollbackDate(cell: Pick<BackupCell, "status" | "previous_date">): string | null {
  return cell.status === "changed" ? cell.previous_date : null;
}

/** "12月3日" */
export function monthDayZh(iso: string): string {
  const m = /^\d{4}-(\d{2})-(\d{2})$/.exec(iso);
  return m ? `${Number(m[1])}月${Number(m[2])}日` : iso;
}

/** "MM-DD" inside the shown year, full date otherwise; "—" when absent. */
export function shortChangeDate(iso: string | null, month: string): string {
  if (!iso) return "—";
  return iso.slice(0, 4) === month.slice(0, 4) ? iso.slice(5) : iso;
}

export function formatBytes(n: number | null | undefined): string {
  if (typeof n !== "number" || !Number.isFinite(n)) return "—";
  if (Math.abs(n) < 1024) return `${n} B`;
  if (Math.abs(n) < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(2)} MB`;
}

export function formatDelta(n: number | null | undefined): string {
  if (typeof n !== "number" || !Number.isFinite(n)) return "—";
  if (n === 0) return "±0 B";
  return `${n > 0 ? "+" : "−"}${formatBytes(Math.abs(n))}`;
}

/** Status name; a `none` day after today reads 「未到日期」 rather than 「未采集」. */
export function statusText(cell: Pick<BackupCell, "date" | "status">, today?: string): string {
  if (cell.status === "none" && today && cell.date > today) return "未到日期";
  return BACKUP_STATUS_LABEL[cell.status];
}

export function basisLabel(cell: Pick<BackupCell, "basis">): string {
  if (cell.basis === "analysis") return "当日分析判定";
  if (cell.basis === "bytes") return "无当日分析，按字节判断";
  return "—";
}

export function cellAriaLabel(
  deviceId: string,
  cell: Pick<BackupCell, "date" | "status" | "downloadable">,
  demo: boolean,
  today?: string,
): string {
  const parts = [deviceId, monthDayZh(cell.date), statusText(cell, today)];
  if (cell.downloadable) parts.push("下载");
  else if (demo && cell.status !== "none" && cell.status !== "missing") parts.push("演示环境不提供下载");
  return parts.join(" ");
}

export type GridKey = "ArrowLeft" | "ArrowRight" | "ArrowUp" | "ArrowDown" | "Home" | "End";

/** Roving focus inside the rows × cols grid; clamps at the edges. */
export function moveFocus(
  pos: { row: number; col: number },
  key: GridKey,
  rows: number,
  cols: number,
): { row: number; col: number } {
  if (rows <= 0 || cols <= 0) return { row: 0, col: 0 };
  let { row, col } = pos;
  if (key === "ArrowLeft") col -= 1;
  else if (key === "ArrowRight") col += 1;
  else if (key === "ArrowUp") row -= 1;
  else if (key === "ArrowDown") row += 1;
  else if (key === "Home") col = 0;
  else if (key === "End") col = cols - 1;
  return {
    row: Math.min(rows - 1, Math.max(0, row)),
    col: Math.min(cols - 1, Math.max(0, col)),
  };
}

/** Valid `?month=` value or null. */
export function parseMonthParam(raw: string | null): string | null {
  if (!raw) return null;
  return /^\d{4}-(0[1-9]|1[0-2])$/.test(raw) ? raw : null;
}
