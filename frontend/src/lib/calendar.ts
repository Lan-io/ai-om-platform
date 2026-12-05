export interface CalendarDayInput {
  date: string;
  data_present?: boolean;
  has_analysis?: boolean;
}

export type DayCellState = "has_report" | "no_report" | "no_data";

export interface ParsedYmd {
  year: number;
  month: number;
  day: number;
}

export interface ParsedYm {
  year: number;
  month: number;
}

export interface CalendarIndex {
  dayStates: Map<string, DayCellState>;
  monthsWithData: Set<string>;
  yearsWithData: Set<number>;
  earliestDate: string | null;
  earliestYm: string | null;
  earliestYear: number | null;
  latestDataDate: string | null;
}

export interface DayGridCell {
  ymd: string;
  day: number;
  inMonth: boolean;
  state: DayCellState;
  selectable: boolean;
  isSelected: boolean;
  isLatest: boolean;
  isToday: boolean;
  ariaLabel: string;
}

const WEEK_FULL_ZH = ["日", "一", "二", "三", "四", "五", "六"];
const WEEK_SHORT_ZH = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];

export function pad2(n: number): string {
  return String(n).padStart(2, "0");
}

export function formatYmd(year: number, month: number, day: number): string {
  return `${year}-${pad2(month)}-${pad2(day)}`;
}

export function formatYm(year: number, month: number): string {
  return `${year}-${pad2(month)}`;
}

export function localTodayYmd(now: Date = new Date()): string {
  return formatYmd(now.getFullYear(), now.getMonth() + 1, now.getDate());
}

export function parseYmd(ymd: string): ParsedYmd | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(ymd);
  if (!m) return null;
  const year = Number(m[1]);
  const month = Number(m[2]);
  const day = Number(m[3]);
  if (month < 1 || month > 12 || day < 1 || day > 31) return null;
  const d = new Date(year, month - 1, day);
  if (d.getFullYear() !== year || d.getMonth() !== month - 1 || d.getDate() !== day) {
    return null;
  }
  return { year, month, day };
}

export function parseYm(ym: string): ParsedYm | null {
  const m = /^(\d{4})-(\d{2})$/.exec(ym);
  if (!m) return null;
  const year = Number(m[1]);
  const month = Number(m[2]);
  if (month < 1 || month > 12) return null;
  return { year, month };
}

export function daysInMonth(year: number, month: number): number {
  return new Date(year, month, 0).getDate();
}

/** Returns 0 for Monday through 6 for Sunday. */
export function weekdayMondayIndex(year: number, month: number, day: number): number {
  const jsDay = new Date(year, month - 1, day).getDay();
  return (jsDay + 6) % 7;
}

export function weekdayFullZh(year: number, month: number, day: number): string {
  const jsDay = new Date(year, month - 1, day).getDay();
  return `星期${WEEK_FULL_ZH[jsDay]}`;
}

export function weekdayShortZh(ymd: string): string {
  const p = parseYmd(ymd);
  if (!p) return "";
  const jsDay = new Date(p.year, p.month - 1, p.day).getDay();
  return WEEK_SHORT_ZH[jsDay];
}

export function buildCalendarIndex(days: readonly CalendarDayInput[]): CalendarIndex {
  const dayStates = new Map<string, DayCellState>();
  const monthsWithData = new Set<string>();
  const yearsWithData = new Set<number>();
  let earliestDate: string | null = null;
  let latestDataDate: string | null = null;

  for (const row of days) {
    if (!row.data_present && !row.has_analysis) continue;
    const p = parseYmd(row.date);
    if (!p) continue;
    const state: DayCellState = row.has_analysis ? "has_report" : "no_report";
    const prev = dayStates.get(row.date);
    if (prev !== "has_report") {
      dayStates.set(row.date, state);
    }
    monthsWithData.add(formatYm(p.year, p.month));
    yearsWithData.add(p.year);
    if (earliestDate === null || row.date < earliestDate) earliestDate = row.date;
    if (latestDataDate === null || row.date > latestDataDate) latestDataDate = row.date;
  }

  const earliestParsed = earliestDate ? parseYmd(earliestDate) : null;
  return {
    dayStates,
    monthsWithData,
    yearsWithData,
    earliestDate,
    earliestYm: earliestParsed ? formatYm(earliestParsed.year, earliestParsed.month) : null,
    earliestYear: earliestParsed ? earliestParsed.year : null,
    latestDataDate,
  };
}

export function dayCellState(ymd: string, index: CalendarIndex): DayCellState {
  return index.dayStates.get(ymd) ?? "no_data";
}

export function isYearEnabled(year: number, index: CalendarIndex, todayYmd: string): boolean {
  if (index.earliestYear === null) return false;
  const today = parseYmd(todayYmd);
  if (!today) return false;
  if (year < index.earliestYear || year > today.year) return false;
  return index.yearsWithData.has(year);
}

export function isMonthEnabled(
  year: number,
  month: number,
  index: CalendarIndex,
  todayYmd: string,
): boolean {
  if (index.earliestYm === null) return false;
  const today = parseYmd(todayYmd);
  if (!today || month < 1 || month > 12) return false;
  const ym = formatYm(year, month);
  const todayYm = formatYm(today.year, today.month);
  if (ym < index.earliestYm || ym > todayYm) return false;
  return index.monthsWithData.has(ym);
}

export function canNavigateMonth(
  year: number,
  month: number,
  deltaMonths: number,
  index: CalendarIndex,
  todayYmd: string,
): boolean {
  if (index.earliestYm === null) return false;
  const today = parseYmd(todayYmd);
  if (!today) return false;
  const total = year * 12 + (month - 1) + deltaMonths;
  const targetYear = Math.floor(total / 12);
  const targetMonth = (total % 12) + 1;
  const targetYm = formatYm(targetYear, targetMonth);
  const todayYm = formatYm(today.year, today.month);
  if (targetYm >= index.earliestYm && targetYm <= todayYm) return true;
  // LAN-172: a view outside the range (an old ?date= link) may always step back toward it.
  const currentYm = formatYm(year, month);
  if (currentYm < index.earliestYm) return deltaMonths > 0;
  if (currentYm > todayYm) return deltaMonths < 0;
  return false;
}

export function canNavigateYear(
  year: number,
  deltaYears: number,
  index: CalendarIndex,
  todayYmd: string,
): boolean {
  if (index.earliestYear === null) return false;
  const today = parseYmd(todayYmd);
  if (!today) return false;
  const targetYear = year + deltaYears;
  if (targetYear >= index.earliestYear && targetYear <= today.year) return true;
  if (year < index.earliestYear) return deltaYears > 0;
  if (year > today.year) return deltaYears < 0;
  return false;
}

export function yearPageStart(year: number): number {
  return Math.floor(year / 12) * 12;
}

export function canNavigateYearPage(
  pageStart: number,
  deltaPages: number,
  index: CalendarIndex,
  todayYmd: string,
): boolean {
  if (index.earliestYear === null) return false;
  const today = parseYmd(todayYmd);
  if (!today) return false;
  const nextStart = pageStart + deltaPages * 12;
  const nextEnd = nextStart + 11;
  return nextEnd >= index.earliestYear && nextStart <= today.year;
}

export function resolveMonthAfterYearSelect(
  targetYear: number,
  currentMonth: number,
  currentDay: number,
  index: CalendarIndex,
  todayYmd: string,
): { year: number; month: number; day: number } {
  let chosenMonth = currentMonth;
  if (!isMonthEnabled(targetYear, currentMonth, index, todayYmd)) {
    for (let m = 12; m >= 1; m--) {
      if (isMonthEnabled(targetYear, m, index, todayYmd)) {
        chosenMonth = m;
        break;
      }
    }
  }
  const maxDay = daysInMonth(targetYear, chosenMonth);
  return {
    year: targetYear,
    month: chosenMonth,
    day: Math.min(Math.max(1, currentDay), maxDay),
  };
}

export function buildDayGrid(
  year: number,
  month: number,
  index: CalendarIndex,
  selectedYmd: string,
  latestYmd: string | null,
  todayYmd: string,
): DayGridCell[] {
  const firstWeekday = weekdayMondayIndex(year, month, 1);
  const totalDays = daysInMonth(year, month);
  const cells: DayGridCell[] = [];

  for (let i = 0; i < 42; i++) {
    const dayNum = i - firstWeekday + 1;
    if (dayNum < 1 || dayNum > totalDays) {
      cells.push({
        ymd: "",
        day: 0,
        inMonth: false,
        state: "no_data",
        selectable: false,
        isSelected: false,
        isLatest: false,
        isToday: false,
        ariaLabel: "",
      });
      continue;
    }

    const ymd = formatYmd(year, month, dayNum);
    const state = dayCellState(ymd, index);
    const isSelected = ymd === selectedYmd;
    const isLatest = Boolean(latestYmd && ymd === latestYmd);
    const isToday = ymd === todayYmd;

    const parts = [`${year}年${month}月${dayNum}日`, weekdayFullZh(year, month, dayNum)];
    if (state === "no_report") parts.push("无拂晓简报");
    else if (state === "no_data") parts.push("无数据");
    if (isToday) parts.push("今天");
    if (isLatest) parts.push("最新巡检日");

    cells.push({
      ymd,
      day: dayNum,
      inMonth: true,
      state,
      selectable: state !== "no_data",
      isSelected,
      isLatest,
      isToday,
      ariaLabel: parts.join(" "),
    });
  }

  return cells;
}

export function stepDay(
  ymd: string,
  deltaDays: number,
  index: CalendarIndex,
  todayYmd: string,
): string {
  const p = parseYmd(ymd);
  const today = parseYmd(todayYmd);
  if (!p || !today) return ymd;

  const next = new Date(p.year, p.month - 1, p.day + deltaDays);
  let target = formatYmd(next.getFullYear(), next.getMonth() + 1, next.getDate());

  const maxYmd = formatYmd(today.year, today.month, daysInMonth(today.year, today.month));
  if (target > maxYmd) target = maxYmd;
  if (index.earliestYm) {
    const minYmd = `${index.earliestYm}-01`;
    if (target < minYmd) target = minYmd;
  }
  return target;
}

export function stepMonth(
  ymd: string,
  deltaMonths: number,
  index: CalendarIndex,
  todayYmd: string,
): string {
  const p = parseYmd(ymd);
  const today = parseYmd(todayYmd);
  if (!p || !today) return ymd;

  const total = p.year * 12 + (p.month - 1) + deltaMonths;
  let targetYear = Math.floor(total / 12);
  let targetMonth = (total % 12) + 1;
  let targetYm = formatYm(targetYear, targetMonth);

  const todayYm = formatYm(today.year, today.month);
  if (targetYm > todayYm) {
    targetYear = today.year;
    targetMonth = today.month;
    targetYm = todayYm;
  }
  if (index.earliestYm && targetYm < index.earliestYm) {
    const ep = parseYm(index.earliestYm);
    if (ep) {
      targetYear = ep.year;
      targetMonth = ep.month;
    }
  }

  const clampedDay = Math.min(p.day, daysInMonth(targetYear, targetMonth));
  return formatYmd(targetYear, targetMonth, clampedDay);
}

export function initialFocusDate(
  year: number,
  month: number,
  selectedYmd: string,
  index: CalendarIndex,
): string {
  const sel = parseYmd(selectedYmd);
  if (sel && sel.year === year && sel.month === month) {
    return selectedYmd;
  }
  const ymPrefix = `${formatYm(year, month)}-`;
  let best: string | null = null;
  for (const key of index.dayStates.keys()) {
    if (key.startsWith(ymPrefix) && (best === null || key > best)) {
      best = key;
    }
  }
  return best ?? formatYmd(year, month, 1);
}
