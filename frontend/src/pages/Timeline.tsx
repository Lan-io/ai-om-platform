import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { api, useResource } from "../api/client";
import type { TimelinePayload } from "../api/types";
import { Columns, LineChart } from "../components/charts/Charts";
import { StatusMatrix } from "../components/Fleetviz";
import { Shell } from "../components/Shell";
import { ErrorNote, Kpi, Loader, PageHead, Panel, SecHead, Seg } from "../components/ui";
import { SEV_COLOR, STATUS_COLOR } from "../lib/fleet";
import { num } from "../lib/format";
import { STATUS_LABEL, STATUS_ORDER } from "../lib/status";
import { useDeck } from "../state";

const VALID_DAYS = [14, 30, 60, 90] as const;
const DEFAULT_DAYS = 30;

export default function Timeline() {
  const { date, setDate } = useDeck();
  const [searchParams, setSearchParams] = useSearchParams();
  const parsedDays = Number(searchParams.get("days"));
  const days = (VALID_DAYS as readonly number[]).includes(parsedDays) ? parsedDays : DEFAULT_DAYS;
  const setParam = useCallback(
    (key: string, value: string, fallback = "") => {
      const next = new URLSearchParams(searchParams);
      if (!value || value === fallback) next.delete(key);
      else next.set(key, value);
      setSearchParams(next, { replace: true });
    },
    [searchParams, setSearchParams],
  );
  const setDays = useCallback((n: number) => setParam("days", String(n), String(DEFAULT_DAYS)), [setParam]);
  const tl = useResource<TimelinePayload>(api.timeline(date, days));
  const data = tl.data;
  const s = data?.series ?? [];
  const dates = s.map((p) => p.date);
  const withA = s.filter((p) => p.has_analysis);
  const stats = useMemo(() => {
    const scores = withA.map((p) => p.healthy_rate).filter((v): v is number => typeof v === "number");
    return {
      coverage: withA.length,
      avg: scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : null,
      min: scores.length ? Math.min(...scores) : null,
      max: scores.length ? Math.max(...scores) : null,
      gaps: s.filter((p) => !p.data_present).length,
    };
  }, [s, withA]);

  return (
    <Shell crumbs={[{ label: "历史时间线" }]}>
      {tl.error ? (
        <ErrorNote error={tl.error} onRetry={tl.retry} />
      ) : !data ? (
        <Loader />
      ) : (
        <div className="page">
          <PageHead code={`03 / TIMELINE · ${dates[0]} → ${data.end}`} title="历史时间线" sub={<span className="mono">CLICK ANY POINT → THAT DAY</span>}>
            <Seg<number>
              options={VALID_DAYS.map((n) => ({ key: n, label: `${n} 天` }))}
              value={days}
              onChange={setDays}
            />
          </PageHead>
          <div className="kpis">
            <Kpi label="拂晓简报覆盖" value={stats.coverage} unit={`/${s.length} 天`} sub={`无采集数据 ${stats.gaps} 天`} />
            <Kpi label="平均健康设备率" value={stats.avg ?? "—"} unit={stats.avg === null ? undefined : "%"} sub={`区间 ${stats.min ?? "—"} – ${stats.max ?? "—"}%`} />
            <Kpi label="累计新增风险" value={num(withA.reduce((a, p) => a + (p.trend_counts?.new ?? 0), 0))} sub="逐日 new 求和" />
            <Kpi label="累计消失风险" value={num(withA.reduce((a, p) => a + (p.trend_counts?.resolved ?? 0), 0))} sub="逐日 resolved 求和" />
            <Kpi label="采集失败设备日" value={num(withA.reduce((a, p) => a + (p.counts?.fail_devices ?? 0), 0))} sub="fail_devices 求和" />
          </div>

          <SecHead idx="01" title="设备 × 日期 状态矩阵" en="STATUS MATRIX">
            <div className="legend">
              {STATUS_ORDER.map((st) => (
                <span key={st}>
                  <i className="sq" style={{ background: STATUS_COLOR[st] }} />
                  {STATUS_LABEL[st]}
                </span>
              ))}
            </div>
          </SecHead>
          <section className="panel">
            <div className="panel-bd">
              <StatusMatrix matrix={data.matrix} current={date} compact={days > 30} />
            </div>
          </section>

          <SecHead idx="02" title="历史趋势" en="METRICS" />
          <div className="grid g-12">
            <Panel idx="T1" title="健康设备率" meta={<span>无 P0–P2 设备占比</span>} className="span-6">
              <LineChart dates={dates} height={210} yMax={100} unit="%" marker={date} onPick={setDate} series={[{ key: "h", label: "健康设备率", color: "var(--ink)", values: s.map((p) => p.healthy_rate ?? null), area: true }]} />
            </Panel>
            <Panel idx="T2" title="风险设备与告警设备" meta={<span>DEVICES</span>} className="span-6">
              <LineChart
                dates={dates}
                height={210}
                marker={date}
                onPick={setDate}
                unit=" 台"
                series={[
                  { key: "risk", label: "已巡检风险设备", color: "var(--st-warning)", values: s.map((p) => (p.has_analysis ? p.counts?.risk_devices ?? 0 : null)) },
                  { key: "alarm", label: "告警设备", color: "var(--ink)", values: s.map((p) => (p.has_analysis ? p.counts?.alarm_devices ?? 0 : null)), dashed: true },
                  { key: "pw", label: "解析待确认", color: "var(--st-parse)", values: s.map((p) => (p.has_analysis ? p.counts?.parse_warning_devices ?? 0 : null)) },
                ]}
              />
            </Panel>
            <Panel idx="T3" title="风险条目分级" meta={<span>SEVERITY / DAY</span>} className="span-6">
              <Columns
                dates={dates}
                height={180}
                marker={date}
                onPick={setDate}
                stacks={["P0", "P1", "P2", "P3"].map((k) => ({ key: k, label: k, color: SEV_COLOR[k] }))}
                values={Object.fromEntries(["P0", "P1", "P2", "P3"].map((k) => [k, s.map((p) => (p.has_analysis ? p.severity?.[k] ?? 0 : null))]))}
              />
            </Panel>
            <Panel idx="T4" title="风险流转" meta={<span>NEW / RESOLVED</span>} className="span-6">
              <Columns
                dates={dates}
                height={180}
                marker={date}
                onPick={setDate}
                stacks={[
                  { key: "new", label: "新增", color: "var(--signal)" },
                  { key: "resolved", label: "消失", color: "var(--st-healthy)" },
                ]}
                values={{
                  new: s.map((p) => (p.has_analysis ? p.trend_counts?.new ?? 0 : null)),
                  resolved: s.map((p) => (p.has_analysis ? p.trend_counts?.resolved ?? 0 : null)),
                }}
              />
            </Panel>
            <Panel idx="T5" title="采集批次耗时" meta={<span>RUN DURATION · 秒</span>} className="span-6">
              <LineChart
                dates={dates}
                height={180}
                marker={date}
                onPick={setDate}
                unit="s"
                series={[
                  { key: "b", label: "basic", color: "var(--ink)", values: s.map((p) => p.runs?.basic?.duration_s ?? null) },
                  { key: "s", label: "standard", color: "var(--signal)", values: s.map((p) => p.runs?.standard?.duration_s ?? null) },
                ]}
              />
            </Panel>
            <Panel idx="T6" title="配置与时钟" meta={<span>BACKUP / NTP</span>} className="span-6">
              <Columns
                dates={dates}
                height={180}
                marker={date}
                onPick={setDate}
                stacks={[
                  { key: "chg", label: "配置变更", color: "var(--st-warning)" },
                  { key: "miss", label: "备份缺失", color: "var(--st-critical)" },
                  { key: "ntp", label: "NTP 未同步", color: "var(--st-info)" },
                ]}
                values={{
                  chg: s.map((p) => (p.has_analysis ? p.counts?.backup_changed ?? 0 : null)),
                  miss: s.map((p) => (p.has_analysis ? p.counts?.backup_missing ?? 0 : null)),
                  ntp: s.map((p) => (p.has_analysis ? p.counts?.ntp_unsync ?? 0 : null)),
                }}
              />
            </Panel>
          </div>
        </div>
      )}
    </Shell>
  );
}
