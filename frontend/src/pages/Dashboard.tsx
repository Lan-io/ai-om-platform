import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { apiQuery, getJson } from "../api/client";
import type { DayPayload, HistoryPayload, OverviewPayload } from "../api/types";
import { AttentionList } from "../components/AttentionList";
import { BackupSummary } from "../components/BackupSummary";
import { HealthDistribution } from "../components/HealthDistribution";
import { HistoryMatrix } from "../components/HistoryMatrix";
import { TodayOverview } from "../components/TodayOverview";
import { isMissingDay } from "../dashboard/format";
import { dayHref } from "../nav/date";

const HISTORY_DAYS = "14";

type LoadState =
  | { kind: "loading" }
  | { kind: "error"; detail: string }
  | {
      kind: "ok";
      overview: OverviewPayload;
      history: HistoryPayload;
      day: DayPayload | null;
    };

export function DashboardPage() {
  const [params] = useSearchParams();
  const date = params.get("date");
  const [state, setState] = useState<LoadState>({ kind: "loading" });

  const overviewPath = useMemo(
    () => `/api/overview${apiQuery(date)}`,
    [date],
  );
  const historyPath = useMemo(
    () => `/api/history${apiQuery(date, { days: HISTORY_DAYS })}`,
    [date],
  );
  const dayPath = useMemo(() => `/api/day${apiQuery(date)}`, [date]);

  useEffect(() => {
    let cancelled = false;
    setState({ kind: "loading" });

    async function load() {
      try {
        const [overview, history] = await Promise.all([
          getJson<OverviewPayload>(overviewPath),
          getJson<HistoryPayload>(historyPath),
        ]);
        let day: DayPayload | null = null;
        try {
          day = await getJson<DayPayload>(dayPath);
        } catch {
          day = null;
        }
        if (!cancelled) {
          setState({ kind: "ok", overview, history, day });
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
  }, [overviewPath, historyPath, dayPath]);

  return (
    <section className="page-dashboard">
      <header className="page-head">
        <h1 className="page-title">态势</h1>
        <Link to={dayHref(date)}>当日巡检</Link>
      </header>
      {state.kind === "loading" ? <p className="page-note">加载中…</p> : null}
      {state.kind === "error" ? (
        <p className="page-note overview-missing">无法读取态势：{state.detail}</p>
      ) : null}
      {state.kind === "ok" ? (
        <>
          <div className="dashboard-top">
            <TodayOverview overview={state.overview} />
            <HealthDistribution statusCounts={state.overview.status_counts} />
            <AttentionList
              items={state.overview.attention}
              missingDay={isMissingDay(
                state.overview.day_status,
                state.overview.data_present,
              )}
            />
          </div>
          <BackupSummary day={state.day} />
          <HistoryMatrix history={state.history} />
        </>
      ) : null}
    </section>
  );
}
