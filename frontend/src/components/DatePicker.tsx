import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import type { DayRow } from "../api/types";
import {
  type DayGridCell,
  buildCalendarIndex,
  buildDayGrid,
  canNavigateMonth,
  canNavigateYear,
  canNavigateYearPage,
  dayCellState,
  formatYm,
  initialFocusDate,
  isMonthEnabled,
  isYearEnabled,
  localTodayYmd,
  parseYm,
  parseYmd,
  resolveMonthAfterYearSelect,
  stepDay,
  stepMonth,
  weekdayShortZh,
  yearPageStart,
} from "../lib/calendar";

export interface DatePickerProps {
  mode: "day" | "month";
  value: string;
  onChange: (next: string) => void;
  days: DayRow[];
  latest?: string | null;
  loading?: boolean;
  today?: string;
  variant?: "desktop" | "mobile";
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  ariaLabel?: string;
}

type PickerView = "day" | "month" | "year";

const WEEKDAYS_MON_FIRST = ["一", "二", "三", "四", "五", "六", "日"];
const MONTHS_ZH = ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"];

function CalendarIcon() {
  return (
    <svg className="dp-ico" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
      <rect x="2" y="3" width="12" height="11" fill="none" stroke="currentColor" strokeWidth="1.3" />
      <line x1="2" y1="6.5" x2="14" y2="6.5" stroke="currentColor" strokeWidth="1.2" />
      <line x1="5.5" y1="1.5" x2="5.5" y2="4" stroke="currentColor" strokeWidth="1.3" />
      <line x1="10.5" y1="1.5" x2="10.5" y2="4" stroke="currentColor" strokeWidth="1.3" />
    </svg>
  );
}

export function DatePicker({
  mode,
  value,
  onChange,
  days,
  latest = null,
  loading = false,
  today,
  variant = "desktop",
  open: controlledOpen,
  onOpenChange,
  ariaLabel,
}: DatePickerProps) {
  const [uncontrolledOpen, setUncontrolledOpen] = useState(false);
  const isOpen = controlledOpen ?? uncontrolledOpen;

  const setOpen = useCallback(
    (next: boolean) => {
      if (controlledOpen === undefined) setUncontrolledOpen(next);
      onOpenChange?.(next);
    },
    [controlledOpen, onOpenChange],
  );

  const todayYmd = today ?? localTodayYmd();
  const todayParsed = useMemo(() => parseYmd(todayYmd) ?? { year: new Date().getFullYear(), month: new Date().getMonth() + 1, day: new Date().getDate() }, [todayYmd]);
  const index = useMemo(() => buildCalendarIndex(days), [days]);

  const parsedValue = useMemo(() => {
    if (mode === "day") return parseYmd(value);
    const ym = parseYm(value);
    return ym ? { year: ym.year, month: ym.month, day: 1 } : null;
  }, [mode, value]);

  const [view, setView] = useState<PickerView>(mode === "day" ? "day" : "month");
  const [viewYear, setViewYear] = useState(() => parsedValue?.year ?? todayParsed.year);
  const [viewMonth, setViewMonth] = useState(() => parsedValue?.month ?? todayParsed.month);
  const [focusedYmd, setFocusedYmd] = useState(() => value);
  const [focusedMonth, setFocusedMonth] = useState(() => parsedValue?.month ?? todayParsed.month);
  const [focusedYear, setFocusedYear] = useState(() => parsedValue?.year ?? todayParsed.year);
  const [pageStart, setPageStart] = useState(() => yearPageStart(parsedValue?.year ?? todayParsed.year));
  const [flipY, setFlipY] = useState(false);
  const [shiftX, setShiftX] = useState(0);

  const dialogId = useId();
  const gridTitleId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const popRef = useRef<HTMLDivElement>(null);
  const dayCellRefs = useRef<Map<string, HTMLButtonElement>>(new Map());
  const monthCellRefs = useRef<Map<number, HTMLButtonElement>>(new Map());
  const yearCellRefs = useRef<Map<number, HTMLButtonElement>>(new Map());
  // LAN-172: a state tick, not a ref flag. The open effect resets the view with
  // setState; a ref flag was consumed by the stale render (old month's cells) and
  // the re-render then had nothing to focus, so focus fell to <body>.
  const [focusTick, setFocusTick] = useState(0);
  const requestFocus = useCallback(() => setFocusTick((t) => t + 1), []);

  const closeAndRestoreFocus = useCallback(
    (restoreFocus: boolean) => {
      setOpen(false);
      if (restoreFocus) {
        window.requestAnimationFrame(() => triggerRef.current?.focus());
      }
    },
    [setOpen],
  );

  // Reset view and focus target each time the picker opens.
  const prevOpenRef = useRef(false);
  useEffect(() => {
    if (isOpen && !prevOpenRef.current) {
      const targetYear = parsedValue?.year ?? todayParsed.year;
      const targetMonth = parsedValue?.month ?? todayParsed.month;
      setView(mode === "day" ? "day" : "month");
      setViewYear(targetYear);
      setViewMonth(targetMonth);
      setFocusedMonth(targetMonth);
      setFocusedYear(targetYear);
      setPageStart(yearPageStart(targetYear));
      setFocusedYmd(initialFocusDate(targetYear, targetMonth, value, index));
      requestFocus();
    }
    prevOpenRef.current = isOpen;
  }, [isOpen, mode, parsedValue, todayParsed, value, index]);

  // Move focus into the active grid when opened or when switching grid views / keyboard stepping.
  useEffect(() => {
    if (!isOpen || focusTick === 0) return;
    const raf = window.requestAnimationFrame(() => {
      if (view === "day") {
        dayCellRefs.current.get(focusedYmd)?.focus();
      } else if (view === "month") {
        monthCellRefs.current.get(focusedMonth)?.focus();
      } else {
        yearCellRefs.current.get(focusedYear)?.focus();
      }
    });
    return () => window.cancelAnimationFrame(raf);
    // Only a focus request moves focus; reading the latest state from this render is intended.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusTick]);

  // Close on click outside (both desktop popover and mobile bottom-sheet backdrop).
  useEffect(() => {
    if (!isOpen) return;
    const onPointerDown = (e: PointerEvent) => {
      const target = e.target as Node | null;
      if (!target) return;
      if (popRef.current?.contains(target) || triggerRef.current?.contains(target)) return;
      setOpen(false);
    };
    // LAN-172: Esc must close a picker the Shell does not own (the 05 配置备份
    // month picker) even when focus is not inside the popover. Shell-owned
    // pickers are closed by Shell's capture handler, which stops propagation.
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || e.defaultPrevented) return;
      const target = e.target as Node | null;
      if (target && popRef.current?.contains(target)) return;
      setOpen(false);
    };
    window.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [isOpen, setOpen]);

  // Keep desktop popover inside viewport edges (critical at 901-1280px).
  const measurePosition = useCallback(() => {
    if (!isOpen || variant === "mobile" || window.innerWidth <= 900) {
      setFlipY(false);
      setShiftX(0);
      return;
    }
    const pop = popRef.current;
    const trigger = triggerRef.current;
    if (!pop || !trigger) return;

    const margin = 12;
    const triggerRect = trigger.getBoundingClientRect();
    const popRect = pop.getBoundingClientRect();

    // Base position has right: 0 relative to trigger, so unshifted right = triggerRect.right, left = triggerRect.right - popRect.width.
    const naturalLeft = triggerRect.right - popRect.width;
    const naturalRight = triggerRect.right;
    let nextShiftX = 0;
    if (naturalRight > window.innerWidth - margin) {
      nextShiftX = window.innerWidth - margin - naturalRight;
    }
    if (naturalLeft + nextShiftX < margin) {
      nextShiftX = margin - naturalLeft;
    }
    setShiftX(Math.round(nextShiftX));

    const spaceBelow = window.innerHeight - triggerRect.bottom - margin;
    const spaceAbove = triggerRect.top - margin;
    setFlipY(popRect.height > spaceBelow && spaceAbove > spaceBelow);
  }, [isOpen, variant]);

  useLayoutEffect(() => {
    measurePosition();
  }, [measurePosition, view, viewYear, viewMonth]);

  useEffect(() => {
    if (!isOpen) return;
    const onResize = () => measurePosition();
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, [isOpen, measurePosition]);

  const gridCells = useMemo(
    () => (mode === "day" ? buildDayGrid(viewYear, viewMonth, index, value, latest, todayYmd) : []),
    [mode, viewYear, viewMonth, index, value, latest, todayYmd],
  );

  const selectedState = mode === "day" ? dayCellState(value, index) : "has_report";
  const triggerText = useMemo(() => {
    if (mode === "month") return value || "—";
    const wk = weekdayShortZh(value);
    const suffix = !loading && selectedState === "no_data" ? " · 无数据" : "";
    return `${value}${wk ? ` ${wk}` : ""}${suffix}`;
  }, [mode, value, loading, selectedState]);

  const selectDay = useCallback(
    (ymd: string) => {
      onChange(ymd);
      closeAndRestoreFocus(true);
    },
    [onChange, closeAndRestoreFocus],
  );

  const selectMonth = useCallback(
    (ym: string) => {
      onChange(ym);
      closeAndRestoreFocus(true);
    },
    [onChange, closeAndRestoreFocus],
  );

  const handleDayActivate = (cell: DayGridCell) => {
    if (!cell.selectable) return;
    selectDay(cell.ymd);
  };

  const handleMonthActivate = (monthNum: number) => {
    if (!isMonthEnabled(viewYear, monthNum, index, todayYmd)) return;
    if (mode === "month") {
      selectMonth(formatYm(viewYear, monthNum));
      return;
    }
    setViewMonth(monthNum);
    setFocusedYmd(initialFocusDate(viewYear, monthNum, value, index));
    setView("day");
    requestFocus();
  };

  const handleYearActivate = (yearNum: number) => {
    if (!isYearEnabled(yearNum, index, todayYmd)) return;
    if (mode === "month") {
      setViewYear(yearNum);
      setFocusedMonth(viewMonth);
      setView("month");
      requestFocus();
      return;
    }
    const refDay = parseYmd(focusedYmd)?.day ?? parsedValue?.day ?? 1;
    const resolved = resolveMonthAfterYearSelect(yearNum, viewMonth, refDay, index, todayYmd);
    setViewYear(resolved.year);
    setViewMonth(resolved.month);
    setFocusedYmd(initialFocusDate(resolved.year, resolved.month, value, index));
    setView("day");
    requestFocus();
  };

  const navigateMonthBy = (delta: number) => {
    if (!canNavigateMonth(viewYear, viewMonth, delta, index, todayYmd)) return;
    const total = viewYear * 12 + (viewMonth - 1) + delta;
    const nextYear = Math.floor(total / 12);
    const nextMonth = (total % 12) + 1;
    setViewYear(nextYear);
    setViewMonth(nextMonth);
    setFocusedYmd(initialFocusDate(nextYear, nextMonth, value, index));
  };

  const navigateYearBy = (delta: number) => {
    if (!canNavigateYear(viewYear, delta, index, todayYmd)) return;
    setViewYear(viewYear + delta);
  };

  const navigateYearPageBy = (deltaPages: number) => {
    if (!canNavigateYearPage(pageStart, deltaPages, index, todayYmd)) return;
    const nextStart = pageStart + deltaPages * 12;
    setPageStart(nextStart);
    setFocusedYear((prev) => prev + deltaPages * 12);
  };

  const handleDialogKeyDown = (e: ReactKeyboardEvent<HTMLDivElement>) => {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      closeAndRestoreFocus(true);
      return;
    }

    const inGrid =
      e.target instanceof HTMLElement &&
      Boolean(e.target.closest(".dp-grid, .dp-subgrid"));

    if (e.key === "PageUp" || e.key === "PageDown") {
      e.preventDefault();
      const delta = e.key === "PageUp" ? -1 : 1;
      if (view === "day") {
        const nextYmd = stepMonth(focusedYmd, delta, index, todayYmd);
        const p = parseYmd(nextYmd);
        if (p) {
          setViewYear(p.year);
          setViewMonth(p.month);
          setFocusedYmd(nextYmd);
          if (inGrid) requestFocus();
        }
      } else if (view === "month") {
        if (canNavigateYear(viewYear, delta, index, todayYmd)) {
          setViewYear(viewYear + delta);
          if (inGrid) requestFocus();
        }
      } else {
        if (canNavigateYearPage(pageStart, delta, index, todayYmd)) {
          setPageStart(pageStart + delta * 12);
          setFocusedYear((prev) => prev + delta * 12);
          if (inGrid) requestFocus();
        }
      }
      return;
    }

    if (!inGrid) return;

    if (view === "day") {
      const deltaMap: Record<string, number> = {
        ArrowLeft: -1,
        ArrowRight: 1,
        ArrowUp: -7,
        ArrowDown: 7,
      };
      if (e.key in deltaMap) {
        e.preventDefault();
        const nextYmd = stepDay(focusedYmd, deltaMap[e.key], index, todayYmd);
        const p = parseYmd(nextYmd);
        if (p) {
          setViewYear(p.year);
          setViewMonth(p.month);
          setFocusedYmd(nextYmd);
          requestFocus();
        }
        return;
      }
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        if (dayCellState(focusedYmd, index) !== "no_data") {
          selectDay(focusedYmd);
        }
      }
      return;
    }

    if (view === "month") {
      const deltaMap: Record<string, number> = {
        ArrowLeft: -1,
        ArrowRight: 1,
        ArrowUp: -4,
        ArrowDown: 4,
      };
      if (e.key in deltaMap) {
        e.preventDefault();
        const next = Math.min(12, Math.max(1, focusedMonth + deltaMap[e.key]));
        setFocusedMonth(next);
        requestFocus();
        return;
      }
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        handleMonthActivate(focusedMonth);
      }
      return;
    }

    // year view
    const deltaMap: Record<string, number> = {
      ArrowLeft: -1,
      ArrowRight: 1,
      ArrowUp: -4,
      ArrowDown: 4,
    };
    if (e.key in deltaMap) {
      e.preventDefault();
      const candidate = focusedYear + deltaMap[e.key];
      if (candidate < pageStart) {
        if (canNavigateYearPage(pageStart, -1, index, todayYmd)) {
          setPageStart(pageStart - 12);
          setFocusedYear(candidate);
        }
      } else if (candidate > pageStart + 11) {
        if (canNavigateYearPage(pageStart, 1, index, todayYmd)) {
          setPageStart(pageStart + 12);
          setFocusedYear(candidate);
        }
      } else {
        setFocusedYear(candidate);
      }
      requestFocus();
      return;
    }
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      handleYearActivate(focusedYear);
    }
  };

  const latestYm = latest ? latest.slice(0, 7) : null;
  const isMobileVariant = variant === "mobile";
  const prevDisabled =
    view === "day"
      ? !canNavigateMonth(viewYear, viewMonth, -1, index, todayYmd)
      : view === "month"
        ? !canNavigateYear(viewYear, -1, index, todayYmd)
        : !canNavigateYearPage(pageStart, -1, index, todayYmd);
  const nextDisabled =
    view === "day"
      ? !canNavigateMonth(viewYear, viewMonth, 1, index, todayYmd)
      : view === "month"
        ? !canNavigateYear(viewYear, 1, index, todayYmd)
        : !canNavigateYearPage(pageStart, 1, index, todayYmd);

  return (
    <div ref={rootRef} className={isMobileVariant ? "dp-root dp-root-mobile" : "dp-root"}>
      <button
        ref={triggerRef}
        type="button"
        className={isMobileVariant ? "mdate-btn" : "datesel-btn"}
        aria-haspopup="dialog"
        aria-expanded={isOpen}
        aria-controls={dialogId}
        aria-label={ariaLabel ?? (mode === "day" ? `巡检日期 ${triggerText}` : `选择月份 ${triggerText}`)}
        onClick={() => setOpen(!isOpen)}
      >
        <span className="label">{mode === "day" ? "DATE" : "MONTH"}</span>
        <span className="dp-trigger-val num ellipsis">{triggerText}</span>
        <CalendarIcon />
      </button>

      {isOpen && (
        <>
          <div className="dp-backdrop" aria-hidden="true" />
          <div
            ref={popRef}
            id={dialogId}
            role="dialog"
            aria-modal="false"
            aria-label={mode === "day" ? "选择巡检日期" : "选择月份"}
            className="dp-pop"
            data-flip-y={flipY ? "1" : undefined}
            style={{ "--dp-shift-x": `${shiftX}px` } as Record<string, string>}
            onKeyDown={handleDialogKeyDown}
          >
            <div className="dp-panel">
              <div className="dp-hd">
                <button
                  type="button"
                  className="btn icon dp-nav"
                  aria-label={view === "day" ? "上一月" : view === "month" ? "上一年" : "上一组年份"}
                  disabled={prevDisabled}
                  onClick={() => {
                    if (view === "day") navigateMonthBy(-1);
                    else if (view === "month") navigateYearBy(-1);
                    else navigateYearPageBy(-1);
                  }}
                >
                  ‹
                </button>
                <div className="dp-title" id={gridTitleId}>
                  {view === "year" ? (
                    <span className="dp-title-range num">
                      {pageStart}–{pageStart + 11}
                    </span>
                  ) : (
                    <>
                      <button
                        type="button"
                        className="dp-title-btn"
                        aria-label={`切换年份视图，当前 ${viewYear} 年`}
                        onClick={() => {
                          setFocusedYear(viewYear);
                          setPageStart(yearPageStart(viewYear));
                          setView("year");
                          requestFocus();
                        }}
                      >
                        <span className="num">{viewYear}</span> 年
                      </button>
                      {view === "day" && (
                        <button
                          type="button"
                          className="dp-title-btn"
                          aria-label={`切换月份视图，当前 ${viewMonth} 月`}
                          onClick={() => {
                            setFocusedMonth(viewMonth);
                            setView("month");
                            requestFocus();
                          }}
                        >
                          <span className="num">{viewMonth}</span> 月
                        </button>
                      )}
                    </>
                  )}
                </div>
                <button
                  type="button"
                  className="btn icon dp-nav"
                  aria-label={view === "day" ? "下一月" : view === "month" ? "下一年" : "下一组年份"}
                  disabled={nextDisabled}
                  onClick={() => {
                    if (view === "day") navigateMonthBy(1);
                    else if (view === "month") navigateYearBy(1);
                    else navigateYearPageBy(1);
                  }}
                >
                  ›
                </button>
              </div>

              {view === "day" && (
                <div className="dp-grid" role="grid" aria-labelledby={gridTitleId}>
                  <div className="dp-dow-row" role="row">
                    {WEEKDAYS_MON_FIRST.map((w) => (
                      <div key={w} role="columnheader" className="dp-dow">
                        {w}
                      </div>
                    ))}
                  </div>
                  {[0, 1, 2, 3, 4, 5].map((rowIdx) => (
                    <div key={rowIdx} className="dp-week" role="row">
                      {gridCells.slice(rowIdx * 7, rowIdx * 7 + 7).map((cell, colIdx) => {
                        if (!cell.inMonth) {
                          return <div key={`empty-${rowIdx}-${colIdx}`} role="gridcell" className="dp-cell-empty" aria-hidden="true" />;
                        }
                        return (
                          <div key={cell.ymd} role="gridcell" className="dp-cell-wrap">
                            <button
                              ref={(el) => {
                                if (el) dayCellRefs.current.set(cell.ymd, el);
                                else dayCellRefs.current.delete(cell.ymd);
                              }}
                              type="button"
                              className="dp-cell"
                              tabIndex={focusedYmd === cell.ymd ? 0 : -1}
                              aria-label={cell.ariaLabel}
                              aria-disabled={!cell.selectable || undefined}
                              aria-selected={cell.isSelected || undefined}
                              aria-current={cell.isToday ? "date" : undefined}
                              title={cell.state === "no_report" ? "无拂晓简报" : undefined}
                              data-state={cell.state}
                              data-selected={cell.isSelected ? "1" : undefined}
                              data-latest={cell.isLatest ? "1" : undefined}
                              data-today={cell.isToday ? "1" : undefined}
                              onClick={() => handleDayActivate(cell)}
                              onFocus={() => setFocusedYmd(cell.ymd)}
                            >
                              <span className="dp-num num">{cell.day}</span>
                              <span className="dp-marks" aria-hidden="true">
                                {cell.isToday && <i className="dp-dot-today" />}
                                {cell.state === "no_report" && <i className="dp-mark-noreport" />}
                              </span>
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  ))}
                </div>
              )}

              {view === "month" && (
                <div className="dp-subgrid" role="grid" aria-labelledby={gridTitleId}>
                  {[0, 1, 2].map((rowIdx) => (
                    <div key={rowIdx} className="dp-subrow" role="row">
                      {[1, 2, 3, 4].map((offset) => {
                        const m = rowIdx * 4 + offset;
                        const enabled = isMonthEnabled(viewYear, m, index, todayYmd);
                        const ym = formatYm(viewYear, m);
                        const isSelected =
                          mode === "month"
                            ? value === ym
                            : parsedValue?.year === viewYear && parsedValue?.month === m;
                        return (
                          <div key={m} role="gridcell" className="dp-cell-wrap">
                            <button
                              ref={(el) => {
                                if (el) monthCellRefs.current.set(m, el);
                                else monthCellRefs.current.delete(m);
                              }}
                              type="button"
                              className="dp-subcell"
                              tabIndex={focusedMonth === m ? 0 : -1}
                              aria-label={`${viewYear}年${m}月${enabled ? "" : " 无数据"}`}
                              aria-disabled={!enabled || undefined}
                              aria-selected={isSelected || undefined}
                              data-selected={isSelected ? "1" : undefined}
                              onClick={() => handleMonthActivate(m)}
                              onFocus={() => setFocusedMonth(m)}
                            >
                              {MONTHS_ZH[m - 1]}
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  ))}
                </div>
              )}

              {view === "year" && (
                <div className="dp-subgrid" role="grid" aria-labelledby={gridTitleId}>
                  {[0, 1, 2].map((rowIdx) => (
                    <div key={rowIdx} className="dp-subrow" role="row">
                      {[0, 1, 2, 3].map((offset) => {
                        const y = pageStart + rowIdx * 4 + offset;
                        const enabled = isYearEnabled(y, index, todayYmd);
                        const isSelected = viewYear === y;
                        return (
                          <div key={y} role="gridcell" className="dp-cell-wrap">
                            <button
                              ref={(el) => {
                                if (el) yearCellRefs.current.set(y, el);
                                else yearCellRefs.current.delete(y);
                              }}
                              type="button"
                              className="dp-subcell num"
                              tabIndex={focusedYear === y ? 0 : -1}
                              aria-label={`${y}年${enabled ? "" : " 无数据"}`}
                              aria-disabled={!enabled || undefined}
                              aria-selected={isSelected || undefined}
                              data-selected={isSelected ? "1" : undefined}
                              onClick={() => handleYearActivate(y)}
                              onFocus={() => setFocusedYear(y)}
                            >
                              {y}
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  ))}
                </div>
              )}

              <div className="dp-ft">
                {mode === "day" ? (
                  <button
                    type="button"
                    className="dp-latest-btn"
                    disabled={!latest || value === latest}
                    onClick={() => latest && selectDay(latest)}
                  >
                    <span>最新巡检日</span>
                    <span className="num">{latest ?? "—"}</span>
                  </button>
                ) : (
                  <button
                    type="button"
                    className="dp-latest-btn"
                    disabled={!latestYm || value === latestYm}
                    onClick={() => latestYm && selectMonth(latestYm)}
                  >
                    <span>最新月份</span>
                    <span className="num">{latestYm ?? "—"}</span>
                  </button>
                )}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
