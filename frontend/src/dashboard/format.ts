export const NULL_COUNT_DISPLAY = "—";
export const MISSING_DAY_COPY = "该日无巡检数据";

/** Null counts stay as em-dash. Never coerce missing to 0. */
export function formatNullableCount(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return NULL_COUNT_DISPLAY;
  }
  return String(value);
}

export function isMissingDay(dayStatus: string, dataPresent: boolean): boolean {
  return dayStatus === "no_data" || dataPresent === false;
}
