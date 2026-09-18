import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { apiQuery, getJson } from "../api/client";
import type { DayPayload, OverviewPayload } from "../api/types";
import { DayDeviceTable } from "../components/DayDeviceTable";
import { DayExportBar } from "../components/DayExportBar";
import { DayFilterBar } from "../components/DayFilterBar";
import { cellStatusClass, statusLabel } from "../dashboard/status";
import { filterDayDevices, type DayFilter } from "../day/filter";
import {
  MISSING_DAY_COPY,
  dashboardHref,
  dayIsMissing,
} from "../day/format";
import { formatNullableCount } from "../dashboard/format";

type LoadState =
  | { kind: "loading" }
  | { kind: "error"; detail: string }
  | { kind: "ok"; day: DayPayload; overview: OverviewPayload | null };

export function DayInspectionPage() {
  const [params] = useSearchParams();
  const date = params.get("date");
  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [filter, setFilter] = useState<DayFilter>("all");

  const dayPath = useMemo(() => `/api/day${apiQuery(date)}`, [date]);
  const overviewPath = useMemo(() => `/api/overview${apiQuery(date)}`, [date]);

  useEffect(() => {
    let cancelled = false;
    setState({ kind: "loading" });

    async function load() {
      try {
        const day = await getJson<DayPayload>(dayPath);
        let overview: OverviewPayload | null = null;
        try {
          overview = await getJson<OverviewPayload>(overviewPath);
        } catch {
          overview = null;
        }
        if (!cancelled) {
          setState({ kind: "ok", day, overview });
        }
      } catch (err) {
        const detail = err instanceof Error ? err.message : "load failed";
        if (!cancelled) {
          setState({ kind: "error", detail });
        }
      }
    }

    void load();
    return () => {
      cancelled = true;
    };
  }, [dayPath, overviewPath]);

  const shownDate = state.kind === "ok" ? state.day.date : date;
  const dayStatus =
    state.kind === "ok"
      ? state.overview?.day_status ?? state.day.day_status ?? "no_data"
      : "";
  const missing =
    state.kind === "ok" ? dayIsMissing(state.day, state.overview) : false;
  const rows =
    state.kind === "ok" ? filterDayDevices(state.day.devices, filter) : [];
  const total = state.kind === "ok" ? state.day.devices.length : 0;
  const emptyCopy = missing ? MISSING_DAY_COPY : "当前筛选无设备";
  const counts =
    state.kind === "ok"
      ? state.day.counts ?? state.overview?.counts
      : undefined;

  return (
    <section className="page-day">
      <header className="device-toolbar">
        <h1 className="page-title">当日巡检</h1>
        <p className="device-toolbar-meta">
          <span>{shownDate || "今天"}</span>
          {dayStatus ? (
            <>
              {" · "}
              <span
                className={`status-chip ${cellStatusClass(dayStatus)}`}
                title={dayStatus}
              >
                {statusLabel(dayStatus)}
              </span>
              {" "}
              <code className="status-code">{dayStatus}</code>
            </>
          ) : null}
          {" · "}
          <Link to={dashboardHref(date || shownDate)}>返回态势</Link>
        </p>
      </header>

      {state.kind === "loading" ? <p className="page-note">加载中…</p> : null}
      {state.kind === "error" ? (
        <p className="page-note overview-missing">无法读取当日巡检：{state.detail}</p>
      ) : null}

      {state.kind === "ok" ? (
        <>
          {missing ? <p className="overview-missing">{MISSING_DAY_COPY}</p> : null}
          {counts ? (
            <p className="overview-counts">
              已采 {formatNullableCount(counts.attempted)}
              {" / "}
              已巡检 {formatNullableCount(counts.inspected)}
              {" / "}
              失败 {formatNullableCount(counts.failed)}
              {" / "}
              未跑 {formatNullableCount(counts.not_run)}
            </p>
          ) : null}
          <div className="day-toolbar">
            <DayFilterBar
              filter={filter}
              count={rows.length}
              total={total}
              onChange={setFilter}
            />
            <DayExportBar date={date || shownDate} exports={state.day.exports} />
          </div>
          <section className="panel day-table-panel">
            <h2>设备列表</h2>
            <DayDeviceTable devices={rows} date={shownDate} emptyCopy={emptyCopy} />
          </section>
        </>
      ) : null}
    </section>
  );
}
