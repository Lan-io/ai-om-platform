import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { apiQuery, getJson } from "../api/client";
import type { DayPayload } from "../api/types";
import { AttentionList } from "../components/AttentionList";
import { DensityStrip } from "../components/DensityStrip";
import { HealthDistribution } from "../components/HealthDistribution";
import { HistoryMatrix } from "../components/HistoryMatrix";
import { TodayOverview } from "../components/TodayOverview";
import { filterHistoryDevices } from "../dashboard/density";
import { isMissingDay } from "../dashboard/format";
import { useCockpit } from "../nav/cockpit";
import { dayHref } from "../nav/date";

type DayState =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "ok"; day: DayPayload | null };

export function DashboardPage() {
  const [params] = useSearchParams();
  const date = params.get("date");
  const { overview, history, loading, error, filters } = useCockpit();
  const [dayState, setDayState] = useState<DayState>({ kind: "idle" });

  const dayPath = useMemo(() => `/api/day${apiQuery(date)}`, [date]);

  useEffect(() => {
    let cancelled = false;
    setDayState({ kind: "loading" });

    async function load() {
      try {
        const day = await getJson<DayPayload>(dayPath);
        if (!cancelled) {
          setDayState({ kind: "ok", day });
        }
      } catch {
        if (!cancelled) {
          setDayState({ kind: "ok", day: null });
        }
      }
    }

    void load();
    return () => {
      cancelled = true;
    };
  }, [dayPath]);

  const matrixDevices =
    history === null
      ? []
      : filterHistoryDevices(history.devices, filters.sites, filters.roles);
  const day = dayState.kind === "ok" ? dayState.day : null;
  const pageLoading = loading || dayState.kind === "loading";

  return (
    <section className="page-dashboard">
      <header className="page-head">
        <h1 className="page-title">态势</h1>
        <Link to={dayHref(date)}>当日巡检</Link>
      </header>
      {pageLoading ? <p className="page-note">加载中…</p> : null}
      {error ? (
        <p className="page-note overview-missing">无法读取态势：{error}</p>
      ) : null}
      {!pageLoading && !error && overview && history ? (
        <>
          <div className="dashboard-top">
            <TodayOverview overview={overview} />
            <HealthDistribution statusCounts={overview.status_counts} />
            <AttentionList
              items={overview.attention}
              missingDay={isMissingDay(overview.day_status, overview.data_present)}
            />
          </div>
          <DensityStrip overview={overview} history={history} day={day} />
          <HistoryMatrix history={history} devices={matrixDevices} />
        </>
      ) : null}
    </section>
  );
}
