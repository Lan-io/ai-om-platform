import assert from "node:assert/strict";
import test from "node:test";
import {
  BACKUP_STATUS_LABEL,
  cellAriaLabel,
  computeRowModel,
  formatBytes,
  formatDelta,
  monthDayZh,
  moveFocus,
  parseMonthParam,
  rollbackDate,
  shortChangeDate,
} from "../src/lib/backups.ts";

const row = (statuses) => statuses.map((status) => ({ status }));

test("version bands alternate after each change and link only unchanged neighbours", () => {
  const m = computeRowModel(row(["first", "unchanged", "unchanged", "changed", "unchanged", "unchanged", "changed", "changed", "unchanged"]));
  assert.deepEqual(
    m.map((c) => c.band),
    [null, 0, 0, null, 1, 1, null, null, 1],
  );
  // band 0: days 1-2 linked; the change on day 3 breaks it.
  assert.equal(m[1].linkLeft, false);
  assert.equal(m[1].linkRight, true);
  assert.equal(m[2].linkLeft, true);
  assert.equal(m[2].linkRight, false);
  assert.equal(m[3].linkLeft || m[3].linkRight, false);
  // Two back-to-back changes flip twice, so the next band is parity 1 again.
  assert.equal(m[8].band, 1);
  assert.equal(m[8].linkLeft, false);
});

test("missing and none break a band without starting a new version", () => {
  const m = computeRowModel(row(["unchanged", "missing", "unchanged", "none", "unchanged", "unchanged"]));
  assert.deepEqual(m.map((c) => c.band), [0, null, 0, null, 0, 0]);
  assert.equal(m[0].linkRight, false);
  assert.equal(m[2].linkLeft, false);
  assert.equal(m[4].linkRight, true);
  assert.equal(m[5].linkLeft, true);
});

test("empty row", () => {
  assert.deepEqual(computeRowModel([]), []);
});

test("rollback candidate is the previous backup day of a change, even across months", () => {
  assert.equal(rollbackDate({ status: "changed", previous_date: "2026-11-30" }), "2026-11-30");
  assert.equal(rollbackDate({ status: "unchanged", previous_date: "2026-12-01" }), null);
  assert.equal(rollbackDate({ status: "changed", previous_date: null }), null);
});

test("labels match the daily report", () => {
  assert.equal(BACKUP_STATUS_LABEL.changed, "有变更");
  assert.equal(BACKUP_STATUS_LABEL.unchanged, "与上次相同");
  assert.equal(BACKUP_STATUS_LABEL.first, "有备份");
  assert.equal(BACKUP_STATUS_LABEL.missing, "缺当日");
});

test("aria labels", () => {
  assert.equal(monthDayZh("2026-12-03"), "12月3日");
  assert.equal(cellAriaLabel("dev-05", { date: "2026-12-03", status: "changed", downloadable: true }, false), "dev-05 12月3日 有变更 下载");
  assert.equal(
    cellAriaLabel("dev-05", { date: "2026-12-03", status: "unchanged", downloadable: false }, true),
    "dev-05 12月3日 与上次相同 演示环境不提供下载",
  );
  assert.equal(cellAriaLabel("dev-05", { date: "2026-12-04", status: "none", downloadable: false }, true), "dev-05 12月4日 未采集");
  assert.equal(
    cellAriaLabel("dev-05", { date: "2026-12-09", status: "none", downloadable: false }, false, "2026-12-04"),
    "dev-05 12月9日 未到日期",
  );
});

test("grid focus moves in two dimensions and clamps", () => {
  assert.deepEqual(moveFocus({ row: 0, col: 0 }, "ArrowLeft", 3, 31), { row: 0, col: 0 });
  assert.deepEqual(moveFocus({ row: 0, col: 0 }, "ArrowRight", 3, 31), { row: 0, col: 1 });
  assert.deepEqual(moveFocus({ row: 2, col: 5 }, "ArrowDown", 3, 31), { row: 2, col: 5 });
  assert.deepEqual(moveFocus({ row: 2, col: 5 }, "ArrowUp", 3, 31), { row: 1, col: 5 });
  assert.deepEqual(moveFocus({ row: 1, col: 5 }, "End", 3, 31), { row: 1, col: 30 });
  assert.deepEqual(moveFocus({ row: 1, col: 30 }, "Home", 3, 31), { row: 1, col: 0 });
  assert.deepEqual(moveFocus({ row: 1, col: 30 }, "ArrowRight", 3, 28), { row: 1, col: 27 });
  assert.deepEqual(moveFocus({ row: 4, col: 4 }, "ArrowUp", 0, 0), { row: 0, col: 0 });
});

test("formatting", () => {
  assert.equal(formatBytes(512), "512 B");
  assert.equal(formatBytes(40518), "39.6 KB");
  assert.equal(formatBytes(null), "—");
  assert.equal(formatDelta(128), "+128 B");
  assert.equal(formatDelta(-2048), "−2.0 KB");
  assert.equal(formatDelta(0), "±0 B");
  assert.equal(shortChangeDate("2026-12-03", "2026-12"), "12-03");
  assert.equal(shortChangeDate("2025-11-30", "2026-01"), "2025-11-30");
  assert.equal(shortChangeDate(null, "2026-12"), "—");
});

test("month param", () => {
  assert.equal(parseMonthParam("2026-12"), "2026-12");
  for (const bad of [null, "", "2026-13", "2026-1", "2026-12-01", "x"]) {
    assert.equal(parseMonthParam(bad), null);
  }
});
