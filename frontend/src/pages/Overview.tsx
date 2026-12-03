import { useCallback, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, useResource } from "../api/client";
import type { DayRow, DeviceCard, FleetPayload, RiskRow, TimelinePayload } from "../api/types";
import { Columns, HBars, LineChart } from "../components/charts/Charts";
import { DeviceDrawer } from "../components/DeviceDrawer";
import { Shell } from "../components/Shell";
import { CellBar, Empty, ErrorNote, Kpi, Loader, MiniMeters, MiniStack, Panel, Seg, Sev, loadTone } from "../components/ui";
import { nightlyChain } from "../lib/chain";
import { SEV_COLOR, STATUS_COLOR, fleetTotals, interfaceErrorSum, riskDeviceCount, tempTone } from "../lib/fleet";
import { alarmText, bytes, devNo, duration, num, pct, signed, timeOf, weekday } from "../lib/format";
import { DAY_RISK_LABEL, STATUS_LABEL, STATUS_ORDER, asStatus, codeLabel, dayRiskTone, roleLabel, severityRank, statusRank } from "../lib/status";
import { useDeck } from "../state";

export default function Overview() {
  const { date, days, dayRow, link, setDate } = useDeck();
  const fleet = useResource<FleetPayload>(api.fleet(date));
  const timeline = useResource<TimelinePayload>(api.timeline(date, 30));
  const navigate = useNavigate();

  return (
    <Shell crumbs={[{ label: "总览" }]}>
      {fleet.error ? (
        <ErrorNote error={fleet.error} onRetry={fleet.retry} />
      ) : !fleet.data ? (
        <Loader />
      ) : (
        <Body
          fleet={fleet.data}
          timeline={timeline.data}
          date={date}
          days={days}
          dayRow={dayRow}
          link={link}
          setDate={setDate}
          navigate={navigate}
        />
      )}
    </Shell>
  );
}

function Body({
  fleet,
  timeline,
  date,
  days,
  dayRow,
  link,
  setDate,
  navigate,
}: {
  fleet: FleetPayload;
  timeline: TimelinePayload | null;
  date: string;
  days: DayRow[];
  dayRow: DayRow | undefined;
  link: (p: string, d?: string) => string;
  setDate: (d: string) => void;
  navigate: (to: string) => void;
}) {
  const [searchParams, setSearchParams] = useSearchParams();
  const [deltaMetric, setDeltaMetric] = useState<"cpu" | "mem">("cpu");
  const inspectId = searchParams.get("inspect");

  const openInspect = useCallback(
    (id: string) => {
      const next = new URLSearchParams(searchParams);
      next.set("inspect", id);
      setSearchParams(next, { replace: true });
    },
    [searchParams, setSearchParams],
  );

  const closeInspect = useCallback(() => {
    if (!searchParams.has("inspect")) return;
    const next = new URLSearchParams(searchParams);
    next.delete("inspect");
    setSearchParams(next, { replace: true });
  }, [searchParams, setSearchParams]);

  const a = fleet.analysis;
  const t = useMemo(() => fleetTotals(fleet), [fleet]);
  const riskDevCount = useMemo(() => riskDeviceCount(fleet), [fleet]);
  const riskRowCount = Array.isArray(a?.risks) ? a.risks.length : null;
  const deviceMap = useMemo(() => new Map(fleet.devices.map((d) => [d.device_id, d])), [fleet.devices]);

  const now = new Date();
  const todayIso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  const isToday = date === todayIso;
  const dayWord = isToday ? "今日" : "当日";
  const pastReportCutoff =
    date < todayIso || (isToday && (now.getHours() > 4 || (now.getHours() === 4 && now.getMinutes() >= 15)));

  const series = timeline?.series ?? [];
  const dates = series.map((s) => s.date);
  const rate = a?.healthy_rate ?? null;
  const prevRate = [...series].reverse().find((s) => s.date < date && typeof s.healthy_rate === "number")?.healthy_rate ?? null;
  const healthDelta = rate !== null && prevRate !== null ? rate - prevRate : null;
  const inspectedN = a?.inspected_count ?? fleet.day.counts.inspected ?? null;
  const healthyN = a?.healthy_devices ?? null;
  const rateTone =
    rate === null
      ? "var(--ink-3)"
      : rate >= 90
        ? "var(--st-healthy)"
        : rate >= 70
          ? "var(--st-medium)"
          : "var(--st-warning)";
  const dayTone = dayRiskTone(a?.risk_level);
  const ledeTone =
    dayTone === "critical" || dayTone === "high"
      ? "warn"
      : dayTone === "medium"
        ? "warn"
        : "";

  const c = a?.counts ?? {};
  const sev: Record<string, number> = {};
  (a?.charts?.severity ?? []).forEach((s) => (sev[s.key] = s.value ?? 0));
  const noData = !fleet.day.data_present && !fleet.day.reports_present;

  // Validate ?role= against actual roles present in this fleet.
  const rawRole = searchParams.get("role");
  const validRoleKeys = new Set(t.roleCounts.map(([r]) => r));
  const activeRole = rawRole && validRoleKeys.has(rawRole) ? rawRole : "all";
  const setRole = (next: string) => {
    const nextParams = new URLSearchParams(searchParams);
    if (next === "all") {
      nextParams.delete("role");
    } else {
      nextParams.set("role", next);
    }
    setSearchParams(nextParams, { replace: true });
  };

  const sortedAllCards = useMemo(
    () =>
      [...fleet.devices].sort(
        (x, y) => statusRank(x.status) - statusRank(y.status) || x.device_id.localeCompare(y.device_id),
      ),
    [fleet.devices],
  );
  const filteredCards = useMemo(
    () => (activeRole === "all" ? sortedAllCards : sortedAllCards.filter((d) => d.role === activeRole)),
    [sortedAllCards, activeRole],
  );
  const orderedIds = useMemo(() => {
    const filteredIds = filteredCards.map((d) => d.device_id);
    if (inspectId && !filteredIds.includes(inspectId)) {
      return sortedAllCards.map((d) => d.device_id);
    }
    return filteredIds;
  }, [filteredCards, sortedAllCards, inspectId]);

  if (noData) {
    return (
      <div className="page">
        <header className="ov-head">
          <div>
            <div className="ov-kicker mono">
              <b>00 / 总览</b> · {date} {weekday(date)} · 规则引擎 · 只读
            </div>
            <h1>全网态势</h1>
          </div>
        </header>
        <Empty title="NO DATA FOR THIS DAY" hint="用顶部日期选择器切换到有巡检数据的日期" />
        <DeviceDrawer
          deviceId={inspectId}
          orderedIds={orderedIds}
          cards={fleet.devices}
          onSelect={openInspect}
          onClose={closeInspect}
        />
      </div>
    );
  }

  const totalDevs = fleet.day.counts.inventory_total ?? fleet.devices.length;
  const inspectedCount = a ? (a.inspected_count ?? fleet.day.counts.inspected ?? 0) : (fleet.day.counts.inspected ?? fleet.day.counts.attempted ?? 0);
  const failedCount = a?.counts?.fail_devices ?? fleet.day.counts.failed ?? t.statusCounts.collect_failed ?? 0;
  const notRunCount = fleet.day.counts.not_run ?? t.statusCounts.not_run ?? 0;
  const collectedOk = fleet.devices.filter((d) => d.data_present && d.status !== "collect_failed").length;

  // Previous day for no-report shortcut CTA
  const prevAvailableDay = days.find((d) => d.date < date && (d.has_analysis || d.data_present))?.date ?? null;

  // 4-stop nightly patrol track
  const stages = nightlyChain(fleet, dayRow);
  const lastDone = stages.reduce((acc, s, i) => (s.done ? i : acc), -1);
  const hasCollectionData = Boolean(fleet.day.data_present || fleet.runs.basic || fleet.runs.standard);
  const reportMissed = hasCollectionData && a === null && pastReportCutoff;
  const trackLabel = (key: string, name: string) => (key === "registry" ? "登记表 · 索引" : name);
  const trackResult = (s: ReturnType<typeof nightlyChain>[number]) => {
    if (s.key === "basic" || s.key === "standard") {
      return s.done ? (s.ratio ?? s.actual ?? "完成") : "未运行";
    }
    if (s.key === "report") {
      if (s.done) return s.actual ? `${s.actual} 生成` : "已生成";
      if (!hasCollectionData) return "等待采集";
      return pastReportCutoff ? "未生成" : "等待生成";
    }
    return s.note ?? (s.done ? "OK" : a === null ? "等待简报" : "未生成");
  };

  // Enrich and sort risks for "今日需处理"
  const continuingDays = new Map<string, number>();
  for (const row of a?.trend?.continuing ?? []) {
    if (row.device_id && row.code && typeof row.consecutive_days === "number") {
      continuingDays.set(`${row.device_id}::${row.code}`, row.consecutive_days);
    }
  }
  const allRisks = [...(a?.risks ?? [])].sort((x, y) => {
    const sr = severityRank(x.severity) - severityRank(y.severity);
    if (sr !== 0) return sr;
    const xn = x.trend === "new" ? 0 : 1;
    const yn = y.trend === "new" ? 0 : 1;
    if (xn !== yn) return xn - yn;
    const xd = x.consecutive_days ?? continuingDays.get(`${x.device_id}::${x.code ?? ""}`) ?? 0;
    const yd = y.consecutive_days ?? continuingDays.get(`${y.device_id}::${y.code ?? ""}`) ?? 0;
    if (xd !== yd) return yd - xd;
    return x.device_id.localeCompare(y.device_id);
  });
  const p02Risks = allRisks.filter((r) => ["P0", "P1", "P2"].includes((r.severity ?? "").toUpperCase()));
  const p3Risks = allRisks.filter((r) => (r.severity ?? "").toUpperCase() === "P3");
  const primaryTodo = p02Risks.slice(0, 5);
  const fillerTodo = p02Risks.length > 0 ? p3Risks.slice(0, Math.max(0, 4 - primaryTodo.length)) : [];
  const calmP3 = p02Risks.length === 0 ? p3Risks.slice(0, 3) : [];
  const trendCounts = a?.trend?.available ? a.trend.counts : undefined;

  // 30-day sparkline points (strict null for missing-report days)
  const sparkPts = series.map((s) => (typeof s.healthy_rate === "number" ? s.healthy_rate : null));
  const sparkNums = sparkPts.filter((v): v is number => v !== null);
  const sparkLo = sparkNums.length ? Math.max(0, Math.min(70, Math.floor(Math.min(...sparkNums) / 10) * 10 - 10)) : 40;
  const sparkSy = (v: number) => 56 - ((v - sparkLo) / (100 - sparkLo || 1)) * 52 - 2;
  const sparkPath = buildSparkPath(sparkPts, 292, sparkSy, 4);
  const markerIdx = dates.indexOf(date);
  const dotIdx: number =
    markerIdx >= 0 && sparkPts[markerIdx] !== null
      ? markerIdx
      : sparkPts.reduce<number>((acc, v, i) => (v !== null ? i : acc), -1);

  // Fleet matrix status distribution (non-zero in STATUS_ORDER)
  const statusEntries = STATUS_ORDER.map((s) => [s, t.statusCounts[s] ?? 0] as const).filter(([, n]) => n > 0);
  const registrationWithheld = dayRow?.withheld_exports?.includes("registration.xlsx") ?? false;

  // Resource delta rows (CPU Δ or MEM Δ)
  const resourceRows = [...(a?.trend?.resources ?? [])]
    .filter((r) => (deltaMetric === "cpu" ? typeof r.cpu_delta === "number" : typeof r.memory_delta === "number"))
    .sort((x, y) => {
      const xd = Math.abs((deltaMetric === "cpu" ? x.cpu_delta : x.memory_delta) ?? 0);
      const yd = Math.abs((deltaMetric === "cpu" ? y.cpu_delta : y.memory_delta) ?? 0);
      return yd - xd;
    })
    .slice(0, 6);
  const maxResourceDelta = Math.max(
    10,
    ...resourceRows.map((r) => Math.abs((deltaMetric === "cpu" ? r.cpu_delta : r.memory_delta) ?? 0)),
  );

  const hottestCard = t.headroomHot ?? t.tempHot;
  const hottestHeadroom = hottestCard?.temperature?.headroom_ratio;
  const continuingRows = a?.trend?.continuing ?? [];

  return (
    <div className="page">
      {/* Page Head + 4-stop nightly track */}
      <header className="ov-head">
        <div>
          <div className="ov-kicker mono">
            <b>00 / 总览</b> · {date} {weekday(date)} · 规则引擎 · 只读
          </div>
          <h1>全网态势</h1>
        </div>
        <Link to={link("/deck/ops")} className="ov-track" aria-label="夜间流水线，查看采集作业">
          <span
            className="ov-done-line"
            style={{ width: lastDone > 0 ? `calc(${lastDone} * 25%)` : "0" }}
            aria-hidden="true"
          />
          {stages.map((s, i) => {
            const missed = s.key === "report" && reportMissed;
            const cls = missed ? "miss" : i === lastDone ? "light" : s.done ? "done" : "";
            return (
              <div key={s.key} className={`ov-stop ${cls}`}>
                <i aria-hidden="true" />
                <span className="t">{s.at}</span>
                <span className="n">{trackLabel(s.key, s.name)}</span>
                <span className="r">{trackResult(s)}</span>
              </div>
            );
          })}
        </Link>
      </header>

      {/* Brief Band: 3-col with analysis, 2-col without analysis */}
      {a ? (
        <section className="brief" aria-label={`拂晓简报与${dayWord}待办`}>
          <div className="ov-brief-col">
            <div className="ov-sect-hd">
              <span className="label">拂晓简报 · {timeOf(a.generated_at).slice(0, 5)}</span>
              {a.risk_level && (
                <div className="pills">
                  <span className="pill solid" data-s={a.risk_level}>
                    风险等级 {DAY_RISK_LABEL[a.risk_level] ?? a.risk_level}
                  </span>
                </div>
              )}
            </div>
            <p className="ov-lede">
              {dayWord}巡检 <span className="n">{inspectedCount}</span>/<span className="n">{totalDevs}</span> 台
              {failedCount > 0 ? (
                <>
                  ，<span className="n fail">{failedCount}</span> 台采集失败
                </>
              ) : inspectedCount >= totalDevs && totalDevs > 0 ? (
                "，全部完成采集"
              ) : null}
              {notRunCount > 0 && (
                <>
                  ，<span className="n">{notRunCount}</span> 台未运行
                </>
              )}
              。规则研判{" "}
              <span className={`n${ledeTone ? ` ${ledeTone}` : ""}`}>{riskRowCount ?? "—"}</span> 条风险，涉及{" "}
              <span className="n">{riskDevCount ?? "—"}</span> 台。
            </p>
            <p className="ov-tail">
              {trendCounts ? (
                <>
                  较前日新增 {trendCounts.new ?? 0} 条、消失 {trendCounts.resolved ?? 0} 条；
                </>
              ) : (
                "缺少前一日拂晓简报，无法对比；"
              )}
              健康设备率 {rate === null ? "—" : `${rate}%`}
              {healthyN !== null && inspectedN !== null ? `（${healthyN}/${inspectedN} 台无 P0–P2）` : ""}。
            </p>
            <div className="ov-cta">
              <Link className="btn ink" to={link("/deck/risks")}>
                查看风险台账 →
              </Link>
              <a className="btn" href="#fleet-board">
                设备矩阵 ↓
              </a>
              <span className="ov-src">规则引擎 · 不调用模型</span>
            </div>
          </div>

          <div className="ov-brief-col ov-todo-col">
            <div className="ov-sect-hd">
              <span className="label">{dayWord}需处理 · P0–P2</span>
              <span className="label">{riskRowCount !== null ? `${p02Risks.length} 条` : "—"}</span>
            </div>
            {p02Risks.length > 0 ? (
              <ol className="ov-todo">
                {primaryTodo.map((r, i) => (
                  <TodoRow
                    key={`${r.device_id}-${r.code ?? i}-${i}`}
                    row={r}
                    device={deviceMap.get(r.device_id)}
                    continuingDays={continuingDays}
                    dayWord={dayWord}
                    onInspect={openInspect}
                  />
                ))}
                {fillerTodo.map((r, i) => (
                  <TodoRow
                    key={`p3-${r.device_id}-${r.code ?? i}-${i}`}
                    row={r}
                    device={deviceMap.get(r.device_id)}
                    continuingDays={continuingDays}
                    dayWord={dayWord}
                    onInspect={openInspect}
                    dim
                  />
                ))}
              </ol>
            ) : (
              <>
                <div className="ov-calm">
                  <b>{dayWord}无 P0–P2 风险</b>
                  <p>
                    {p3Risks.length ? `另有 ${p3Risks.length} 条 P3 提示，不影响健康设备率。` : "也没有 P3 提示。"}
                    {trendCounts ? `较前日消失 ${trendCounts.resolved ?? 0} 条。` : ""}
                  </p>
                </div>
                {calmP3.length > 0 && (
                  <ol className="ov-todo">
                    {calmP3.map((r, i) => (
                      <TodoRow
                        key={`calm-${r.device_id}-${r.code ?? i}-${i}`}
                        row={r}
                        device={deviceMap.get(r.device_id)}
                        continuingDays={continuingDays}
                        dayWord={dayWord}
                        onInspect={openInspect}
                        dim
                      />
                    ))}
                  </ol>
                )}
              </>
            )}
            <div className="ov-more">
              <span>
                按严重度、再按新增排序
                {p02Risks.length > 0 && p02Risks.length < 4 && fillerTodo.length > 0 ? " · P3 仅补位显示" : ""}
              </span>
              <Link to={link("/deck/risks")}>全部 {riskRowCount ?? "—"} 条 → 风险台账</Link>
            </div>
          </div>

          <div className="ov-brief-col ov-health">
            <div className="ov-sect-hd">
              <span className="label">健康设备率 · 30 日</span>
            </div>
            <div className="ov-big" style={{ ["--tone" as string]: rateTone }}>
              <b>{rate ?? "—"}</b>
              {rate !== null && <span>%</span>}
            </div>
            <div className="ov-sub">
              {healthyN !== null && inspectedN !== null ? `${healthyN}/${inspectedN} 台无 P0–P2 风险` : "未巡检，不计算"}
            </div>
            <svg className="ov-spark" viewBox="0 0 300 56" preserveAspectRatio="none" aria-label="30 日健康设备率">
              <line x1="0" x2="300" y1={sparkSy(90)} y2={sparkSy(90)} stroke="var(--line-2)" strokeDasharray="3 3" />
              {sparkPath.segments.map((d, i) => (
                <path key={i} d={d} fill="none" stroke="var(--ink-2)" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
              ))}
              {sparkPath.isolated.map(([ix, iy], i) => (
                <circle key={i} cx={ix} cy={iy} r="2" fill="var(--ink-2)" />
              ))}
              {dotIdx >= 0 && sparkPts[dotIdx] !== null && (
                <circle
                  cx={sparkPts.length > 1 ? 4 + (dotIdx / (sparkPts.length - 1)) * 292 : 150}
                  cy={sparkSy(sparkPts[dotIdx] as number)}
                  r="3.5"
                  fill={rateTone}
                />
              )}
            </svg>
            <div className="ov-trio">
              <div>
                <span className="label">较前日</span>
                <b
                  className="num"
                  style={{
                    color:
                      healthDelta === null
                        ? "var(--ink-3)"
                        : healthDelta < 0
                          ? "var(--st-critical)"
                          : healthDelta > 0
                            ? "var(--st-healthy)"
                            : "var(--ink)",
                  }}
                >
                  {healthDelta === null ? "—" : `${signed(healthDelta, 0)} pt`}
                </b>
              </div>
              <div>
                <span className="label">已巡检中 P0–P2</span>
                <b className="num">{healthyN !== null && inspectedN !== null ? inspectedN - healthyN : "—"}</b>
              </div>
              <div>
                <span className="label">风险条目</span>
                <b className="num">{riskRowCount ?? "—"}</b>
              </div>
            </div>
          </div>
        </section>
      ) : (
        <section className="brief ov-brief-noreport" aria-label="采集状态与健康设备率">
          <div className="ov-brief-col">
            <div className="ov-sect-hd">
              <span className="label">{pastReportCutoff ? "拂晓简报 · 未生成" : "拂晓简报 · 等待生成"}</span>
              <span className="pill" data-s={pastReportCutoff ? "collect_failed" : "not_run"}>
                {pastReportCutoff ? "简报缺失" : "等待生成"}
              </span>
            </div>
            <p className="ov-lede">
              {dayWord}采集已落盘 <span className="n">{collectedOk}</span> 台，拂晓简报尚未生成。
            </p>
            <p className="ov-tail">
              风险只由 04:00 拂晓简报研判；简报缺失时驾驶舱不自行推算风险等级，下方仅展示采集落盘数据。
            </p>
            <div className="ov-cta">
              <Link className="btn ink" to={link("/deck/ops")}>
                查看采集作业 →
              </Link>
              {prevAvailableDay && (
                <button type="button" className="btn" onClick={() => setDate(prevAvailableDay)}>
                  切到前一日 ({prevAvailableDay})
                </button>
              )}
              <span className="ov-src">规则引擎 · 不调用模型</span>
            </div>
          </div>

          <div className="ov-brief-col ov-health">
            <div className="ov-sect-hd">
              <span className="label">健康设备率</span>
            </div>
            <div className="ov-big" style={{ ["--tone" as string]: "var(--ink-3)" }}>
              <b>—</b>
            </div>
            <div className="ov-sub">无简报，不计算</div>
            <div className="ov-trio">
              <div>
                <span className="label">采集成功</span>
                <b className="num">{collectedOk}</b>
              </div>
              <div>
                <span className="label">采集失败</span>
                <b className="num" style={{ color: failedCount > 0 ? "var(--st-failed)" : undefined }}>
                  {failedCount}
                </b>
              </div>
              <div>
                <span className="label">未运行</span>
                <b className="num">{notRunCount}</b>
              </div>
            </div>
          </div>
        </section>
      )}

      {/* 5-Cell KPI Strip */}
      <div className="kpis kpis-instr">
        <Kpi
          label="巡检覆盖 COVERAGE"
          value={a ? (a.inspected_count ?? fleet.day.counts.inspected ?? "—") : (fleet.day.counts.inspected ?? fleet.day.counts.attempted ?? collectedOk)}
          unit={`/${totalDevs} 台`}
          to={link("/deck/fleet")}
          viz={
            <CellBar
              title="每格一台设备，颜色为当日状态"
              cells={fleet.devices.map((d) => ({
                key: d.device_id,
                color: STATUS_COLOR[asStatus(d.status)],
                title: `${d.hostname ?? d.device_id} · ${STATUS_LABEL[asStatus(d.status)]}`,
              }))}
            />
          }
          sub={<span className="mono ellipsis">{t.vendors.map(([v, n]) => `${v} ${n}`).join(" · ")}</span>}
        />
        <Kpi
          label="风险设备 AT RISK"
          value={riskDevCount ?? "—"}
          unit={a ? " 台" : undefined}
          status={(riskDevCount ?? 0) > 0 ? "warning" : undefined}
          to={link("/deck/risks")}
          viz={
            a ? (
              <MiniStack segments={["P0", "P1", "P2", "P3"].map((k) => ({ key: k, label: k, value: sev[k] ?? 0, color: SEV_COLOR[k] }))} />
            ) : (
              <span className="ov-empty-bar" title="无简报，不研判风险" />
            )
          }
          sub={!a ? <span className="mono">无简报 · 不研判</span> : undefined}
        />
        <Kpi
          label="告警设备 ALARMS"
          value={a ? (c.alarm_devices ?? t.alarmDevices) : t.alarmDevices}
          unit=" 台"
          status={t.alarmUnevaluated > 0 && !(a ? (c.alarm_devices ?? t.alarmDevices) : t.alarmDevices) ? "parse_warning" : undefined}
          viz={
            <CellBar
              title="每格一台设备：橙 = 有活跃告警，紫 = 告警未评估"
              cells={fleet.devices.map((d) => ({
                key: d.device_id,
                color:
                  (d.alarms?.active_count ?? 0) > 0
                    ? "var(--st-warning)"
                    : d.alarms?.outcome === "unevaluated"
                      ? "var(--st-parse)"
                      : "var(--st-nodata)",
                title: `${d.hostname ?? d.device_id} · ${
                  d.alarms?.outcome === "unevaluated" ? "未评估" : `${d.alarms?.active_count ?? 0} 条`
                }`,
              }))}
            />
          }
          sub={
            <span className="mono ellipsis">
              ACTIVE {t.alarmsActive}
              {t.alarmUnevaluated ? ` · 未评估 ${t.alarmUnevaluated}` : ""}
            </span>
          }
        />
        <Kpi
          label="资源超阈 LOAD"
          value={a ? (c.resource_high ?? "—") : t.resourceHighMeasured}
          unit=" 台"
          status={a && (c.resource_high ?? 0) > 0 ? "warning" : undefined}
          viz={
            <MiniMeters
              rows={[
                { key: "cpu", label: "CPU", value: t.avgCpu, tone: loadTone(t.avgCpu), text: pct(t.avgCpu, 1) },
                { key: "mem", label: "MEM", value: t.avgMem, tone: loadTone(t.avgMem), text: pct(t.avgMem, 1) },
              ]}
            />
          }
          sub={!a ? <span className="mono">采集实测 · 不定级</span> : undefined}
        />
        <div className="kpi kpi-lamps">
          <span className="label">信号 SIGNALS</span>
          <Lamp label="采集失败" n={failedCount} s="collect_failed" to={link("/deck/ops")} />
          <Lamp label="NTP 未同步" n={a ? (c.ntp_unsync ?? t.ntpUnsync.length) : t.ntpUnsync.length} s="info" />
          <Lamp label="配置变更" n={a ? (c.backup_changed ?? t.backupChanged.length) : t.backupChanged.length} s="warning" />
          <Lamp
            label="解析待确认"
            n={a ? (c.parse_warning_devices ?? t.parseWarningDevices) : t.parseWarningDevices}
            s="parse_warning"
          />
        </div>
      </div>

      {/* 01 Fleet Board: continuous severity grid + role filter chips */}
      <span id="fleet-board" className="anchor" aria-hidden />
      <div className="ov-sec">
        <h2>
          <span className="idx">01</span>
          设备矩阵
          <span className="label">FLEET BOARD</span>
        </h2>
        <div className="ov-distro" aria-label="状态分布">
          {statusEntries.map(([s, n]) => (
            <i key={s} data-s={s} style={{ flex: n }} title={`${STATUS_LABEL[s]} ${n} 台`} />
          ))}
        </div>
        <div className="ov-legend">
          {statusEntries.map(([s, n]) => (
            <span key={s} data-s={s}>
              <i aria-hidden="true" />
              {STATUS_LABEL[s]} <b className="num">{n}</b>
            </span>
          ))}
          <span className="label">{fleet.devices.length} 台</span>
        </div>
      </div>

      <div className="ov-filters-wrap">
        <div className="ov-filters" role="group" aria-label="按角色筛选">
          <RoleChip
            label="全部"
            cards={fleet.devices}
            pressed={activeRole === "all"}
            onClick={() => setRole("all")}
          />
          {t.roleCounts.map(([role, count]) => (
            <RoleChip
              key={role}
              label={roleLabel(role)}
              count={count}
              cards={fleet.devices.filter((d) => d.role === role)}
              pressed={activeRole === role}
              onClick={() => setRole(role)}
            />
          ))}
          <span className="ov-hint">按严重度排序：P0 → 采集失败 → P1/P2 → 待确认 → P3 → 正常 → 未运行</span>
        </div>
      </div>

      <OverviewBoard
        cards={filteredCards}
        role={activeRole}
        hasAnalysis={a !== null}
        inspectId={inspectId}
        onInspect={openInspect}
        link={link}
      />

      {/* 02 Trend & Day-over-day Changes */}
      <div className="ov-sec">
        <h2>
          <span className="idx">02</span>
          趋势与变化
          <span className="label">30-DAY TRAJECTORY</span>
        </h2>
        <span />
        <span />
      </div>
      <div className="ov-row2">
        <Panel idx="B1" title="健康设备率 · 30 日" meta={<span>无 P0–P2 设备占比 · 点击曲线切换日期</span>}>
          {timeline ? (
            <div className="col" style={{ gap: 10 }}>
              <LineChart
                dates={dates}
                height={190}
                yMax={100}
                unit="%"
                thresholds={[{ value: 90, label: "90%", color: "var(--line-strong)" }]}
                marker={date}
                onPick={setDate}
                series={[
                  {
                    key: "h",
                    label: "健康设备率",
                    color: "var(--ink)",
                    values: series.map((s) => (typeof s.healthy_rate === "number" ? s.healthy_rate : null)),
                    area: true,
                  },
                ]}
              />
              <Columns
                dates={dates}
                height={104}
                marker={date}
                onPick={setDate}
                stacks={["P0", "P1", "P2", "P3"].map((k) => ({ key: k, label: k, color: SEV_COLOR[k] }))}
                values={Object.fromEntries(
                  ["P0", "P1", "P2", "P3"].map((k) => [
                    k,
                    series.map((s) => (s.has_analysis ? (s.severity?.[k] ?? 0) : null)),
                  ]),
                )}
              />
            </div>
          ) : (
            <div className="skeleton" style={{ height: 304 }} />
          )}
        </Panel>

        <div className="col" style={{ gap: 12, minWidth: 0 }}>
          <Panel idx="B2" title="较前日变化" meta={<span>vs {a?.trend?.previous_date ?? "—"}</span>} flush>
            {a?.trend?.available ? (
              <div className="delta" style={{ maxHeight: 220 }}>
                <div className="delta-head">
                  <DeltaCount label="新增" s="new" n={a.trend.counts?.new ?? 0} />
                  <DeltaCount label="持续" s="continuing" n={a.trend.counts?.continuing ?? continuingRows.length} />
                  <DeltaCount label="消失" s="resolved" n={a.trend.counts?.resolved ?? 0} />
                </div>
                <div className="delta-bar" aria-hidden>
                  {(["new", "continuing", "resolved"] as const).map((k) => (
                    <i key={k} data-s={k} style={{ flex: a.trend?.counts?.[k] ?? 0 }} />
                  ))}
                </div>
                <DeltaList title="新增" rows={a.trend.new ?? []} s="new" link={link} />
                <DeltaList title={`${dayWord}消失`} rows={a.trend.resolved ?? []} s="resolved" link={link} />
                {continuingRows.length > 0 && (
                  <DeltaList title="持续中" rows={continuingRows.slice(0, 4)} s="continuing" link={link} />
                )}
              </div>
            ) : (
              <div className="ov-empty-note">
                <b>无前日基线</b>
                <span>{a ? "缺少前一日拂晓简报，无法对比。" : "无拂晓简报，无法对比。"}</span>
              </div>
            )}
          </Panel>

          <Panel
            idx="B3"
            title="资源变化最大"
            meta={
              <Seg
                options={[
                  { key: "cpu", label: "CPU Δ" },
                  { key: "mem", label: "MEM Δ" },
                ]}
                value={deltaMetric}
                onChange={setDeltaMetric}
              />
            }
          >
            {a?.trend?.available && resourceRows.length > 0 ? (
              <HBars
                max={maxResourceDelta}
                unit="%"
                onPick={(id) => navigate(link(`/deck/device/${id}`))}
                rows={resourceRows.map((r) => {
                  const delta = deltaMetric === "cpu" ? r.cpu_delta : r.memory_delta;
                  const prev = deltaMetric === "cpu" ? r.cpu_previous : r.memory_previous;
                  const cur = deltaMetric === "cpu" ? r.cpu : r.memory;
                  return {
                    key: r.device_id,
                    label: r.hostname ?? r.device_id,
                    sub: `${num(prev)}→${num(cur)}%`,
                    value: delta !== null && delta !== undefined ? Math.round(Math.abs(delta) * 10) / 10 : null,
                    tone: (delta ?? 0) > 0 ? "var(--signal)" : "var(--st-healthy)",
                  };
                })}
              />
            ) : (
              <div className="ov-empty-note" style={{ padding: "10px 0" }}>
                <b>无前日基线</b>
                <span>{a ? "缺少前一日资源对比数据。" : "无拂晓简报，暂无资源环比。"}</span>
              </div>
            )}
          </Panel>
        </div>
      </div>

      {/* 03 Plant & Pipeline: 3-column summary */}
      <div className="ov-sec">
        <h2>
          <span className="idx">03</span>
          物理层与采集面
          <span className="label">PLANT &amp; PIPELINE</span>
        </h2>
        <span />
        <span />
      </div>
      <div className="ov-row3">
        <Panel idx="C1" title="电源与风扇" meta={<span>槽位在位 / 总数</span>}>
          <div className="ov-slots">
            <div className="ov-slot-ln">
              <span className="label">PSU</span>
              <CellBar
                title={`供电 ${t.psuSupplyingKnown > 0 ? t.psuSupplying : "—"}/${t.psuPresent} · 在位 ${t.psuPresent}/${t.psuCount}`}
                cells={Array.from({ length: Math.max(t.psuCount, 0) }, (_, i) => ({
                  key: `p${i}`,
                  color: i < t.psuPresent ? "var(--st-healthy)" : "var(--st-nodata)",
                }))}
              />
              <b className="num">
                供电 {t.psuSupplyingKnown > 0 ? t.psuSupplying : "—"}/{t.psuPresent || t.psuCount}
              </b>
            </div>
            <div className="ov-slot-ln">
              <span className="label">FAN</span>
              <CellBar
                title={`在位 ${t.fanPresent}/${t.fanCount}`}
                cells={Array.from({ length: Math.max(t.fanCount, 0) }, (_, i) => ({
                  key: `f${i}`,
                  color: i < t.fanPresent ? "var(--st-healthy)" : "var(--st-nodata)",
                }))}
              />
              <b className="num">
                {t.fanPresent}/{t.fanCount}
              </b>
            </div>
            <div className="ov-slot-ln">
              <span className="label">TEMP</span>
              <span className="note ellipsis" style={{ padding: 0, border: 0, background: "transparent", fontSize: 12 }}>
                {hottestCard
                  ? `最高 ${t.tempMax ?? "—"}° · ${hottestCard.hostname ?? hottestCard.device_id}${
                      typeof hottestHeadroom === "number" ? ` (${Math.round(hottestHeadroom * 100)}% 上限)` : ""
                    }`
                  : "无温度传感器数据"}
              </span>
              <b className="num">{t.tempMax !== null ? `${t.tempMax}°` : "—"}</b>
            </div>
            <div className="ov-slot-ln">
              <span className="label">ERR</span>
              <span className="note ellipsis" style={{ padding: 0, border: 0, background: "transparent", fontSize: 12 }}>
                {t.errReportedDevices === 0
                  ? "未上报端口误码字段"
                  : t.errAffectedDevices > 0
                    ? `${t.errAffectedDevices} 台有原始误码（不定级）`
                    : `${t.errReportedDevices} 台已上报 · 0 误码`}
              </span>
              <b
                className="num"
                style={{ color: t.errAffectedDevices > 0 ? "var(--st-medium)" : undefined }}
              >
                {t.errReportedDevices === 0 ? "—" : num((t.errInTotal ?? 0) + (t.errOutTotal ?? 0))}
              </b>
            </div>
          </div>
        </Panel>

        <Panel idx="C2" title="配置备份" meta={<span>BACKUP</span>}>
          <dl className="ov-kv">
            <dt>已备份</dt>
            <dd>
              {t.backupCollected}/{totalDevs} 台 · {bytes(t.backupBytes)}
            </dd>
            <dt>较前日变更</dt>
            <dd className={t.backupChanged.length > 0 ? "warn" : undefined}>
              {t.backupChanged.length === 0
                ? "0 台"
                : `${t.backupChanged.length} 台 · ${t.backupChanged.map((d) => d.hostname ?? d.device_id).join("、")}`}
            </dd>
            <dt>简报摘要</dt>
            <dd title={a?.backup_summary || undefined}>{a?.backup_summary || "无拂晓简报备份摘要"}</dd>
            {registrationWithheld && (
              <>
                <dt>登记表导出</dt>
                <dd>演示不发布</dd>
              </>
            )}
          </dl>
        </Panel>

        <Panel idx="C3" title="采集批次" meta={<Link to={link("/deck/ops")}>详情 →</Link>}>
          <dl className="ov-kv">
            <dt>02:30 基础巡检</dt>
            <dd>
              {fleet.runs.basic
                ? `${fleet.runs.basic.succeeded_count ?? 0}/${fleet.runs.basic.eligible_count ?? 0} · ${timeOf(fleet.runs.basic.started_at).slice(0, 5)}–${timeOf(fleet.runs.basic.finished_at).slice(0, 5)} (${duration(fleet.runs.basic.duration_s)})`
                : "未运行"}
            </dd>
            <dt>03:30 标准巡检</dt>
            <dd>
              {fleet.runs.standard
                ? `${fleet.runs.standard.succeeded_count ?? 0}/${fleet.runs.standard.eligible_count ?? 0} · ${timeOf(fleet.runs.standard.started_at).slice(0, 5)}–${timeOf(fleet.runs.standard.finished_at).slice(0, 5)} (${duration(fleet.runs.standard.duration_s)})`
                : "未运行"}
            </dd>
            <dt>命令成功</dt>
            <dd>
              {num(t.cmdOk)}/{num(t.cmdTotal)}
            </dd>
            <dt>原始输出</dt>
            <dd>{bytes(t.rawBytes)}</dd>
          </dl>
        </Panel>
      </div>

      {/* Recommendations: full-width 2-col panel */}
      <Panel
        idx="C4"
        title="处置建议"
        meta={<span>{a ? `${a.recommendations?.length ?? 0} 条 · 来自拂晓简报` : "无拂晓简报"}</span>}
        flush
      >
        {a?.recommendations?.length ? (
          <ol className="recs recs-2col">
            {a.recommendations.map((r, i) => (
              <li key={i}>
                <span className="mono">{String(i + 1).padStart(2, "0")}</span>
                <span>{r}</span>
              </li>
            ))}
          </ol>
        ) : (
          <div className="ov-empty-note">
            <b>{a ? `${dayWord}无处置建议` : "无拂晓简报，没有处置建议"}</b>
            <span>{a ? "规则引擎未生成需人工处置的建议。" : "仅 04:00 拂晓简报生成处置建议。"}</span>
          </div>
        )}
      </Panel>

      {a?.clock_unreliable_note && (
        <div className="note" data-s="info">
          <b>时钟</b>
          <span>{a.clock_unreliable_note}</span>
        </div>
      )}

      <DeviceDrawer
        deviceId={inspectId}
        orderedIds={orderedIds}
        cards={fleet.devices}
        onSelect={openInspect}
        onClose={closeInspect}
      />
    </div>
  );
}

function buildSparkPath(
  values: (number | null)[],
  width: number,
  sy: (v: number) => number,
  padX = 0,
): { segments: string[]; isolated: [number, number][] } {
  const segments: string[] = [];
  const isolated: [number, number][] = [];
  let cur = "";
  let runLen = 0;
  let lastPt: [number, number] | null = null;
  const n = values.length;
  values.forEach((v, i) => {
    if (v === null) {
      if (runLen === 1 && lastPt) isolated.push(lastPt);
      else if (cur) segments.push(cur);
      cur = "";
      runLen = 0;
      lastPt = null;
      return;
    }
    const px = n > 1 ? padX + (i / (n - 1)) * width : padX + width / 2;
    const py = sy(v);
    lastPt = [px, py];
    cur += `${cur ? "L" : "M"}${px.toFixed(1)} ${py.toFixed(1)}`;
    runLen += 1;
  });
  if (runLen === 1 && lastPt) isolated.push(lastPt);
  else if (cur) segments.push(cur);
  return { segments, isolated };
}

function TodoRow({
  row,
  device,
  continuingDays,
  dayWord,
  onInspect,
  dim,
}: {
  row: RiskRow;
  device: DeviceCard | undefined;
  continuingDays: Map<string, number>;
  dayWord: string;
  onInspect: (id: string) => void;
  dim?: boolean;
}) {
  const host = row.hostname ?? device?.hostname ?? row.device_id;
  const ip = row.management_ip ?? device?.management_ip ?? "";
  const days = row.consecutive_days ?? continuingDays.get(`${row.device_id}::${row.code ?? ""}`);
  const isNew = row.trend === "new";
  const ageText = isNew ? "新增" : typeof days === "number" && days > 0 ? `持续 ${days} 天` : row.trend_label ?? dayWord;
  const clockWarn = Boolean(row.clock_unreliable ?? device?.clock_unreliable);

  return (
    <li className={dim ? "dim" : undefined}>
      <Sev level={row.severity} />
      <button
        type="button"
        onClick={() => onInspect(row.device_id)}
        className="ov-todo-host ov-row-link ov-row-trigger"
        title={`${host}${ip ? ` (${ip})` : ""}`}
      >
        <b>{host}</b>
        <span>{ip || row.device_id}</span>
      </button>
      <span className="ov-todo-prob" title={`${codeLabel(row.code)} · ${row.problem ?? ""}`}>
        <em>{codeLabel(row.code)}</em>
        {row.problem ? ` · ${row.problem}` : ""}
      </span>
      <span className="ov-todo-end">
        {clockWarn && (
          <span
            tabIndex={0}
            role="note"
            className="ov-clk-tag"
            aria-label="时钟不可靠（NTP 未对齐，不采信设备时间）"
            title="时钟不可靠（NTP 未对齐，不采信设备时间）"
            data-tip="时钟不可靠（NTP 未对齐，不采信设备时间）"
          >
            时钟!
          </span>
        )}
        <span className={`ov-age${isNew ? " new" : ""}`}>{ageText}</span>
      </span>
    </li>
  );
}

const TEMP_TONE_VAR: Record<"critical" | "warning" | "medium", string> = {
  critical: "var(--st-critical)",
  warning: "var(--st-warning)",
  medium: "var(--st-medium)",
};

function OverviewBoard({
  cards,
  role,
  hasAnalysis,
  inspectId,
  onInspect,
  link,
}: {
  cards: DeviceCard[];
  role: string;
  hasAnalysis: boolean;
  inspectId: string | null;
  onInspect: (id: string) => void;
  link: (p: string, d?: string) => string;
}) {
  const useAutoFit = cards.length >= 4 && cards.length <= 6 && role === "all";
  return (
    <div className={useAutoFit ? "ov-board ov-board-fit" : "ov-board"}>
      {cards.map((c) => (
        <OverviewCard
          key={c.device_id}
          card={c}
          hasAnalysis={hasAnalysis}
          selected={c.device_id === inspectId}
          onInspect={onInspect}
          link={link}
        />
      ))}
    </div>
  );
}

function OverviewCard({
  card,
  hasAnalysis,
  selected,
  onInspect,
  link,
}: {
  card: DeviceCard;
  hasAnalysis: boolean;
  selected: boolean;
  onInspect: (id: string) => void;
  link: (p: string, d?: string) => string;
}) {
  const s = asStatus(card.status);
  const voided = !card.data_present || s === "collect_failed" || s === "not_run" || s === "no_data";
  const alert = hasAnalysis && Boolean(card.risk_level) && card.risk_level !== "P3";
  const t = card.temperature;
  const tTone = tempTone(t);
  const tColor = tTone ? TEMP_TONE_VAR[tTone] : undefined;
  const tTitle =
    typeof t?.headroom_ratio === "number"
      ? `热裕度 ${Math.round(t.headroom_ratio * 100)}%${t.hottest?.sensor ? ` · ${t.hottest.sensor} (${t.hottest.current_c ?? "—"}°/${t.hottest.upper_c ?? "—"}°)` : ""}`
      : typeof t?.max_c === "number"
        ? "温度上限未标"
        : undefined;

  const isUnevaluated = card.alarms?.outcome === "unevaluated";
  const isParseWarnNoAlarm = card.parse_warning && (card.alarms?.active_count === null || card.alarms?.active_count === undefined);
  const almVal = isUnevaluated ? "N/E" : isParseWarnNoAlarm ? "待核" : alarmText(card.alarms);
  const almColor =
    isUnevaluated || isParseWarnNoAlarm
      ? "var(--st-parse)"
      : (card.alarms?.active_count ?? 0) > 0
        ? "var(--st-warning)"
        : undefined;
  const almTitle = isUnevaluated
    ? "活跃告警未评估（原因见解析提示），不得当作正常"
    : isParseWarnNoAlarm
      ? "存在解析警告，告警状态待确认，不得当作正常"
      : undefined;

  const errSum = interfaceErrorSum(card.interfaces);
  const stackMembers = card.stack?.members ?? 0;
  const stackTag = stackMembers > 1 ? `${(card.stack?.type ?? "STK").toUpperCase()}×${stackMembers}` : null;
  const host = card.hostname ?? card.device_id;

  return (
    <article className={`ov-card${alert ? " alert" : ""}${voided ? " void" : ""}`} data-s={s} data-selected={selected || undefined}>
      <div className="ov-card-hd">
        <span className="ov-no">{devNo(card.device_id)}</span>
        <span className="ov-st ellipsis">{STATUS_LABEL[s]}</span>
        <span className="ov-hd-meta">
          <span className="ov-role">{roleLabel(card.role)}</span>
          {stackTag && (
            <span className="ov-stk" title={`堆叠成员 ${stackMembers}`}>
              {stackTag}
            </span>
          )}
          {hasAnalysis && card.risk_level && <Sev level={card.risk_level} />}
        </span>
      </div>
      <div className="ov-name">
        <div className="ov-name-row">
          <button
            type="button"
            className="ov-card-link ov-card-trigger ellipsis"
            onClick={() => onInspect(card.device_id)}
            title={host}
          >
            {host}
          </button>
          <Link to={link(`/deck/device/${card.device_id}`)} className="ov-dossier-link" title="打开完整设备档案">
            档案
          </Link>
        </div>
        <span className="ellipsis">
          {card.vendor ?? "—"} · {card.management_ip ?? "—"}
        </span>
      </div>
      <div className="ov-metrics">
        <div>
          <span className="label">CPU</span>
          <b className="num" style={{ color: typeof card.cpu === "number" && card.cpu >= 80 ? loadTone(card.cpu) : undefined }}>
            {pct(card.cpu)}
          </b>
        </div>
        <div>
          <span className="label">MEM</span>
          <b className="num" style={{ color: typeof card.memory === "number" && card.memory >= 80 ? loadTone(card.memory) : undefined }}>
            {pct(card.memory)}
          </b>
        </div>
        <div>
          <span className="label">TMP</span>
          <b className="num" style={{ color: tColor }} title={tTitle}>
            {t?.max_c === null || t?.max_c === undefined ? "—" : `${num(t.max_c)}°`}
          </b>
        </div>
        <div>
          <span className="label">ALM</span>
          <b className="num" style={{ color: almColor }} title={almTitle}>
            {almVal}
          </b>
        </div>
      </div>
      <div className="ov-ft">
        <span className="ov-ft-if">
          <span>IF {voided || !card.interfaces ? "—" : `${card.interfaces.up ?? "—"}/${card.interfaces.total ?? "—"}`}</span>
          {errSum !== null && errSum > 0 && (
            <span className="ov-err" title={`物理端口原始误码合计 ${num(errSum)}（仅作遥测提示，不定 P 级、不扣分）`}>
              ERR {num(errSum)}
            </span>
          )}
        </span>
        <span className={`ov-ft-ntp${card.ntp_synchronized === false ? " bad" : ""}`}>
          <span>
            {voided ? "NTP —" : card.ntp_synchronized === false ? "NTP 偏差" : card.ntp_synchronized ? "NTP OK" : "NTP —"}
          </span>
          {card.clock_unreliable === true && (
            <span
              tabIndex={0}
              role="note"
              className="ov-clk-tag"
              aria-label="时钟不可靠（NTP 未对齐，不采信设备时间）"
              title="时钟不可靠（NTP 未对齐，不采信设备时间）"
              data-tip="时钟不可靠（NTP 未对齐，不采信设备时间）"
            >
              时钟!
            </span>
          )}
        </span>
        <span className={card.backup.status === "changed" ? "chg" : undefined}>
          {voided ? "CFG —" : card.backup.status === "changed" ? "CFG 变更" : card.backup.collected ? "CFG 同" : "CFG —"}
        </span>
      </div>
    </article>
  );
}

function RoleChip({
  label,
  count,
  cards,
  pressed,
  onClick,
}: {
  label: string;
  count?: number;
  cards: DeviceCard[];
  pressed: boolean;
  onClick: () => void;
}) {
  const total = count ?? cards.length;
  const sorted = useMemo(
    () => [...cards].sort((a, b) => statusRank(a.status) - statusRank(b.status)),
    [cards],
  );
  return (
    <button type="button" className="ov-chip" aria-pressed={pressed} onClick={onClick}>
      <span>{label}</span>
      <b className="num">{total}</b>
      <span className="mix" aria-hidden="true">
        {sorted.map((d) => (
          <i key={d.device_id} data-s={asStatus(d.status)} />
        ))}
      </span>
    </button>
  );
}

function Lamp({ label, n, s, to }: { label: string; n: number; s: string; to?: string }) {
  const body = (
    <>
      <i className="lamp-led" aria-hidden />
      <span className="lamp-k">{label}</span>
      <b className="lamp-v">{n}</b>
    </>
  );
  return to ? (
    <Link to={to} className="lamp" data-s={s} data-on={n > 0 || undefined}>
      {body}
    </Link>
  ) : (
    <span className="lamp" data-s={s} data-on={n > 0 || undefined}>
      {body}
    </span>
  );
}

function DeltaCount({ label, n, s }: { label: string; n: number; s: string }) {
  return (
    <div data-s={s}>
      <span className="label">{label}</span>
      <b className="num" style={{ color: "var(--c)" }}>
        {n}
      </b>
    </div>
  );
}

function DeltaList({ title, rows, s, link }: { title: string; rows: RiskRow[]; s: string; link: (p: string) => string }) {
  if (!rows.length) return null;
  return (
    <div className="delta-list">
      <div className="label" style={{ padding: "6px 14px 3px" }}>
        {title} · {rows.length}
      </div>
      {rows.map((r, i) => (
        <Link key={i} to={link(`/deck/device/${r.device_id}`)} className="delta-row" data-s={s}>
          <Sev level={r.severity} />
          <span className="ellipsis grow">
            <b>{codeLabel(r.code)}</b> <span className="muted">{r.port ?? ""}</span>
            <span className="sub ellipsis">{r.hostname ?? r.device_id}</span>
          </span>
        </Link>
      ))}
    </div>
  );
}
