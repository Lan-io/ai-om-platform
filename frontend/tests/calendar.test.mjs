import assert from "node:assert/strict";
import test from "node:test";
import {
  buildCalendarIndex,
  buildDayGrid,
  canNavigateMonth,
  canNavigateYear,
  canNavigateYearPage,
  daysInMonth,
  initialFocusDate,
  isMonthEnabled,
  isYearEnabled,
  localTodayYmd,
  parseYm,
  parseYmd,
  resolveMonthAfterYearSelect,
  stepDay,
  stepMonth,
  weekdayMondayIndex,
  yearPageStart,
} from "../src/lib/calendar.ts";

const SAMPLE_DAYS = [
  { date: "2025-11-15", data_present: true, has_analysis: true },
  { date: "2025-12-20", data_present: true, has_analysis: true },
  { date: "2026-11-28", data_present: true, has_analysis: true },
  { date: "2026-12-01", data_present: true, has_analysis: true },
  { date: "2026-12-02", data_present: true, has_analysis: false },
  { date: "2026-12-03", data_present: false, has_analysis: false },
  { date: "2026-12-04", data_present: true, has_analysis: true },
];

test("localTodayYmd uses local calendar date even near midnight (00:30)", () => {
  const nearMidnight = new Date(2026, 11, 4, 0, 30, 0);
  assert.equal(localTodayYmd(nearMidnight), "2026-12-04");
  const lateNight = new Date(2026, 11, 4, 23, 59, 59);
  assert.equal(localTodayYmd(lateNight), "2026-12-04");
});

test("parseYmd and parseYm validate calendar boundaries including leap years", () => {
  assert.deepEqual(parseYmd("2024-02-29"), { year: 2024, month: 2, day: 29 });
  assert.equal(parseYmd("2026-02-29"), null);
  assert.equal(parseYmd("2026-04-31"), null);
  assert.equal(parseYmd("2026-13-01"), null);
  assert.deepEqual(parseYm("2026-12"), { year: 2026, month: 12 });
  assert.equal(parseYm("2026-00"), null);
  assert.equal(daysInMonth(2024, 2), 29);
  assert.equal(daysInMonth(2026, 2), 28);
});

test("buildDayGrid produces Monday-first 42-cell grid with three states and overlay markers", () => {
  const index = buildCalendarIndex(SAMPLE_DAYS);
  // 2026-12-01 is Tuesday -> Monday index = 1 (one leading blank cell)
  assert.equal(weekdayMondayIndex(2026, 12, 1), 1);
  // 2026-06-01 is Monday -> 0
  assert.equal(weekdayMondayIndex(2026, 6, 1), 0);
  // 2026-11-01 is Sunday -> 6
  assert.equal(weekdayMondayIndex(2026, 11, 1), 6);

  const grid = buildDayGrid(2026, 12, index, "2026-12-02", "2026-12-04", "2026-12-04");
  assert.equal(grid.length, 42);
  assert.equal(grid[0].inMonth, false);
  assert.equal(grid[1].ymd, "2026-12-01");
  assert.equal(grid[1].state, "has_report");
  assert.equal(grid[1].selectable, true);
  assert.equal(grid[1].ariaLabel, "2026年12月1日 星期二");

  const dec02 = grid.find((c) => c.ymd === "2026-12-02");
  assert.ok(dec02);
  assert.equal(dec02.state, "no_report");
  assert.equal(dec02.selectable, true);
  assert.equal(dec02.isSelected, true);
  assert.equal(dec02.ariaLabel, "2026年12月2日 星期三 无拂晓简报");

  const dec03 = grid.find((c) => c.ymd === "2026-12-03");
  assert.ok(dec03);
  assert.equal(dec03.state, "no_data");
  assert.equal(dec03.selectable, false);
  assert.equal(dec03.ariaLabel, "2026年12月3日 星期四 无数据");

  const dec04 = grid.find((c) => c.ymd === "2026-12-04");
  assert.ok(dec04);
  assert.equal(dec04.state, "has_report");
  assert.equal(dec04.isToday, true);
  assert.equal(dec04.isLatest, true);
  assert.equal(dec04.ariaLabel, "2026年12月4日 星期五 今天 最新巡检日");
});

test("year and month disabling respects data presence and [earliest, today] range", () => {
  const index = buildCalendarIndex(SAMPLE_DAYS);
  const today = "2026-12-04";

  assert.equal(isYearEnabled(2024, index, today), false);
  assert.equal(isYearEnabled(2025, index, today), true);
  assert.equal(isYearEnabled(2026, index, today), true);
  assert.equal(isYearEnabled(2027, index, today), false);

  assert.equal(isMonthEnabled(2025, 10, index, today), false);
  assert.equal(isMonthEnabled(2025, 11, index, today), true);
  assert.equal(isMonthEnabled(2026, 5, index, today), false);
  assert.equal(isMonthEnabled(2026, 12, index, today), true);
  assert.equal(isMonthEnabled(2027, 1, index, today), false);

  // mode="month" navigation bounds
  assert.equal(canNavigateYear(2025, -1, index, today), false);
  assert.equal(canNavigateYear(2025, 1, index, today), true);
  assert.equal(canNavigateYear(2026, 1, index, today), false);
  assert.equal(canNavigateMonth(2025, 11, -1, index, today), false);
  assert.equal(canNavigateMonth(2026, 12, 1, index, today), false);
  assert.equal(canNavigateMonth(2026, 12, -1, index, today), true);

  // LAN-172: a view two months or more before the data range can still walk toward it.
  const recent = buildCalendarIndex([{ date: "2026-11-04", data_present: true, has_analysis: true }]);
  assert.equal(canNavigateMonth(2026, 9, 1, recent, "2026-12-04"), true);
  assert.equal(canNavigateMonth(2026, 9, -1, recent, "2026-12-04"), false);
  assert.equal(canNavigateMonth(2027, 3, -1, recent, "2026-12-04"), true);
  assert.equal(canNavigateMonth(2027, 3, 1, recent, "2026-12-04"), false);
  assert.equal(canNavigateYear(2024, 1, recent, "2026-12-04"), true);
  assert.equal(canNavigateYear(2024, -1, recent, "2026-12-04"), false);

  const page = yearPageStart(2026);
  assert.equal(page, 2016);
  assert.equal(canNavigateYearPage(page, -1, index, today), false);
  assert.equal(canNavigateYearPage(page, 1, index, today), false);
});

test("resolveMonthAfterYearSelect keeps current month if enabled, else falls back to latest data month and clamps day", () => {
  const index = buildCalendarIndex([
    { date: "2024-02-29", data_present: true, has_analysis: true },
    { date: "2025-10-15", data_present: true, has_analysis: true },
    { date: "2026-03-31", data_present: true, has_analysis: true },
  ]);
  const today = "2026-12-04";

  // 2025 does not have month 3, so pick latest data month in 2025 (month 10), day 31 stays 31
  assert.deepEqual(resolveMonthAfterYearSelect(2025, 3, 31, index, today), {
    year: 2025,
    month: 10,
    day: 31,
  });

  // 2024 only has month 2 (leap year), day 31 clamps to 29
  assert.deepEqual(resolveMonthAfterYearSelect(2024, 3, 31, index, today), {
    year: 2024,
    month: 2,
    day: 29,
  });

  // 2026 has month 3 -> keeps month 3
  assert.deepEqual(resolveMonthAfterYearSelect(2026, 3, 15, index, today), {
    year: 2026,
    month: 3,
    day: 15,
  });
});

test("stepDay and stepMonth move locally and clamp within [earliestMonthStart, todayMonthEnd]", () => {
  const index = buildCalendarIndex(SAMPLE_DAYS);
  const today = "2026-12-04";

  assert.equal(stepDay("2026-12-01", -1, index, today), "2026-11-30");
  assert.equal(stepDay("2026-12-01", 7, index, today), "2026-12-08");
  assert.equal(stepDay("2025-11-02", -7, index, today), "2025-11-01");
  assert.equal(stepDay("2026-12-28", 7, index, today), "2026-12-31");

  assert.equal(stepMonth("2026-03-31", -1, index, today), "2026-02-28");
  assert.equal(stepMonth("2025-11-15", -1, index, today), "2025-11-15");
  assert.equal(stepMonth("2026-12-15", 1, index, today), "2026-12-15");

  assert.equal(initialFocusDate(2026, 12, "2026-12-02", index), "2026-12-02");
  assert.equal(initialFocusDate(2026, 12, "2026-11-28", index), "2026-12-04");
  assert.equal(initialFocusDate(2026, 5, "2026-12-04", index), "2026-05-01");
});
