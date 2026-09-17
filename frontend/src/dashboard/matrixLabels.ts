/** Compact matrix headers: day-of-month, month only on the first column of a month. */

export function parseIsoDate(iso: string): { year: number; month: number; day: number } | null {
  const parts = iso.split("-");
  if (parts.length !== 3) {
    return null;
  }
  const year = Number(parts[0]);
  const month = Number(parts[1]);
  const day = Number(parts[2]);
  if (!year || !month || !day) {
    return null;
  }
  return { year, month, day };
}

/** Visible label: `4` or month-change `9/4`. No leading zeros. */
export function matrixDayLabel(days: string[], index: number): string {
  const iso = days[index];
  if (!iso) {
    return "";
  }
  const parsed = parseIsoDate(iso);
  if (!parsed) {
    return iso;
  }
  const dayText = String(parsed.day);
  if (index === 0) {
    return `${parsed.month}/${dayText}`;
  }
  const prev = parseIsoDate(days[index - 1] ?? "");
  if (!prev || prev.month !== parsed.month || prev.year !== parsed.year) {
    return `${parsed.month}/${dayText}`;
  }
  return dayText;
}

export function matrixHeaderTitle(iso: string): string {
  return iso;
}
