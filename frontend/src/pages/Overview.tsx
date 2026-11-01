import { useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, useResource } from "../api/client";
import type { FleetPayload, RiskRow, TimelinePayload } from "../api/types";
import { Columns, Gauge, HBars, LineChart, StackBar } from "../components/charts/Charts";
import { TileBoard } from "../components/Fleetviz";
import { Shell } from "../components/Shell";
import { Empty, ErrorNote, Kpi, Loader, PageHead, Panel, SecHead, Sev, StatusPill, loadTone } from "../components/ui";
import { OUTCOME_COLOR, SEV_COLOR, STATUS_COLOR, fleetTotals } from "../lib/fleet";
import { bytes, duration, num, pct, signed, timeOf, weekday } from "../lib/format";
import { DAY_RISK_LABEL, STATUS_LABEL, STATUS_ORDER, codeLabel, dayRiskTone } from "../lib/status";
import { useDeck } from "../state";

export default function Overview() {
  const { date, link, setDate } = useDeck();
  const fleet = useResource<FleetPayload>(api.fleet(date));
  const timeline = useResource<TimelinePayload>(api.timeline(date, 30));
  const navigate = useNavigate();

  return (
    <Shell crumbs={[{ label: "总览" }]}>
      {fleet.error ? (
        <ErrorNote error={fleet.error} />
      ) : !fleet.data ? (
        <Loader />
      ) : (
        <Body fleet={fleet.data} timeline={timeline.data} date={date} link={link} setDate={setDate} navigate={navigate} />
      )}
    </Shell>
  );
}

function Body({
  fleet,
  timeline,
  date,
  link,
  setDate,
  navigate,
}: {
  fleet: FleetPayload;
  timeline: TimelinePayload | null;
  date: string;
  link: (p: string, d?: string) => string;
  setDate: (d: string) => void;
  navigate: (to: string) => void;
}) {
  const a = fleet.analysis;
  const t = useMemo(() => fleetTotals(fleet), [fleet]);
  const series = timeline?.series ?? [];
  const dates = series.map((s) => s.date);
  const rate = a?.healthy_rate ?? null;
  const prevRate = [...series].reverse().find((s) => s.date < date && typeof s.healthy_rate === "number")?.healthy_rate ?? null;
  const healthDelta = rate !== null && prevRate !== null ? rate - prevRate : null;
  const inspectedN = a?.inspected_count ?? fleet.day.counts.inspected ?? null;
  const healthyN = a?.healthy_devices ?? null;
  const tone = dayRiskTone(a?.risk_level);
  const toneVar = { critical: "var(--st-critical)", high: "var(--st-warning)", medium: "var(--st-medium)", low: "var(--st-healthy)", none: "var(--ink)" }[tone] ?? "var(--ink)";
  const c = a?.counts ?? {};
  const noData = !fleet.day.data_present && !fleet.day.reports_present;

  if (noData) {
    return (
      <div className="page">
        <PageHead code={`00 / OVERVIEW · ${date}`} title="全网态势" sub="该日没有 data/ 或 reports/ 落盘数据" />
        <Empty title="NO DATA FOR THIS DAY" hint="用顶部日期选择器切换到有巡检数据的日期" />
      </div>
    );
  }

  return (
    <div className="page">
      <PageHead
        code={`00 / OVERVIEW · ${date} ${weekday(date)}`}
        title="全网态势"
        sub={
          a
            ? `日报生成于 ${a.generated_at ?? "—"} · 健康设备率与风险按 docs/reporting.md 规则计算，本页只读呈现`
            : "该日无 analysis.json：仅展示采集落盘数据，不计算风险"
        }
      >
        <StatusPill status={fleet.day.day_status} solid />
        {a?.risk_level && (
          <span className="pill solid" data-s={a.risk_level}>
            风险等级 {DAY_RISK_LABEL[a.risk_level] ?? a.risk_level}
          </span>
        )}
      </PageHead>

      <section className="brief" aria-label="今日结论">
        <div className="brief-copy">
          <div className="brief-kicker mono">
            <span className="brief-dot" aria-hidden />
            DAILY BRIEF · {date} {weekday(date)}
          </div>
          <Brief fleet={fleet} healthDelta={healthDelta} />
          <div className="brief-cta">
            <Link className="btn ink" to={link("/deck/risks")}>
              查看风险台账 →
            </Link>
            <a className="btn" href="#fleet-board">
              设备矩阵 ↓
            </a>
            <span className="brief-src mono">规则引擎 · 不调用模型 · 只读</span>
          </div>
        </div>
        <div className="brief-gauge">
          <Gauge
            value={rate}
            unit="%"
            label="HEALTHY DEVICES"
            tone={toneVar}
            sub={healthyN !== null && inspectedN ? `${healthyN}/${inspectedN} 台无 P0–P2 风险` : undefined}
          />
          <div className="gauge-foot">
            <div>
              <span className="label">较前日</span>
              <b className="num" style={{ color: healthDelta === null ? undefined : healthDelta < 0 ? "var(--st-critical)" : "var(--st-healthy)" }}>
                {healthDelta === null ? "—" : `${signed(healthDelta, 0)} pt`}
              </b>
            </div>
            <div>
              <span className="label">P0–P2 设备</span>
              <b className="num">{healthyN !== null && inspectedN !== null ? inspectedN - healthyN : "—"}</b>
            </div>
            <div>
              <span className="label">风险条目</span>
              <b className="num">{a?.risks?.length ?? "—"}</b>
            </div>
          </div>
        </div>
      </section>

      <div className="grid g-12">
        <div className="span-12 col" style={{ gap: 14 }}>
          <div className="kpis">
            <Kpi label="资产 INVENTORY" value={fleet.day.counts.inventory_total ?? "—"} sub={`${t.vendors.map(([v, n]) => `${v} ${n}`).join(" · ")}`} to={link("/deck/fleet")} />
            <Kpi label="已巡检 INSPECTED" value={fleet.day.counts.inspected ?? "—"} unit={`/${fleet.day.counts.inventory_total ?? "—"}`} sub={`尝试 ${fleet.day.counts.attempted ?? "—"} 台`} />
            <Kpi label="采集失败 FAILED" value={c.fail_devices ?? fleet.day.counts.failed ?? 0} status={(c.fail_devices ?? 0) > 0 ? "collect_failed" : undefined} sub={`未运行 ${fleet.day.counts.not_run ?? 0}`} to={link("/deck/ops")} />
            <Kpi label="风险设备 AT RISK" value={c.risk_devices ?? fleet.day.counts.risk_total ?? "—"} status={(c.risk_devices ?? 0) > 0 ? "warning" : undefined} sub={`P0–P2 ${fleet.day.counts.high_risk ?? "—"} · P3 ${fleet.day.counts.info ?? "—"}`} to={link("/deck/risks")} />
          </div>
          <div className="kpis">
            <Kpi
              label="告警设备"
              value={c.alarm_devices ?? t.alarmDevices}
              status={t.alarmUnevaluated > 0 && !(c.alarm_devices ?? t.alarmDevices) ? "parse_warning" : undefined}
              sub={`活跃告警 ${t.alarmsActive} 条${t.alarmUnevaluated ? ` · 未评估 ${t.alarmUnevaluated} 台` : ""}`}
            />
            <Kpi label="资源超阈" value={c.resource_high ?? 0} status={(c.resource_high ?? 0) > 0 ? "warning" : undefined} sub={`均值 CPU ${pct(t.avgCpu, 1)} · MEM ${pct(t.avgMem, 1)}`} />
            <Kpi label="NTP 未同步" value={c.ntp_unsync ?? t.ntpUnsync.length} status={(c.ntp_unsync ?? 0) > 0 ? "info" : undefined} sub="时钟可信度" />
            <Kpi label="配置变更" value={c.backup_changed ?? t.backupChanged.length} status={(c.backup_changed ?? 0) > 0 ? "warning" : undefined} sub={`缺失 ${c.backup_missing ?? 0} · ${bytes(t.backupBytes)}`} />
            <Kpi label="解析待确认" value={c.parse_warning_devices ?? 0} status={(c.parse_warning_devices ?? 0) > 0 ? "parse_warning" : undefined} sub={`${a?.parse_warnings?.length ?? 0} 条提示`} />
          </div>
          <div className="grid g-2">
            <Panel idx="A2" title="风险分级" meta={<span>SEVERITY</span>}>
              {a ? (
                <StackBar segments={(a.charts?.severity ?? []).map((s) => ({ key: s.key, label: s.label, value: s.value, color: SEV_COLOR[s.key] ?? "var(--ink-3)" }))} />
              ) : (
                <Empty title="NO ANALYSIS" hint="该日无日报" />
              )}
            </Panel>
            <Panel idx="A3" title="设备结论" meta={<span>OUTCOME</span>}>
              {a ? (
                <StackBar segments={(a.charts?.outcome ?? []).map((s) => ({ key: s.key, label: s.label, value: s.value, color: OUTCOME_COLOR[s.key] ?? "var(--ink-3)" }))} />
              ) : (
                <Empty title="NO ANALYSIS" hint="该日无日报" />
              )}
            </Panel>
          </div>
        </div>
      </div>

      <span id="fleet-board" className="anchor" aria-hidden />
      <SecHead idx="01" title="设备矩阵" en="FLEET BOARD">
        <div className="legend">
          {STATUS_ORDER.filter((s) => t.statusCounts[s]).map((s) => (
            <span key={s}>
              <i className="sq" style={{ background: STATUS_COLOR[s] }} />
              {STATUS_LABEL[s]} <b className="num">{t.statusCounts[s]}</b>
            </span>
          ))}
        </div>
      </SecHead>
      <TileBoard cards={fleet.devices} />

      <SecHead idx="02" title="趋势与变化" en="30-DAY TRAJECTORY" />
      <div className="grid g-12">
        <Panel idx="B1" title="健康设备率 · 30 日" meta={<span>无 P0–P2 设备占比 · 点击曲线切换日期</span>} className="span-8">
          {timeline ? (
            <div className="col" style={{ gap: 10 }}>
              <LineChart
                dates={dates}
                height={200}
                yMax={100}
                unit="%"
                marker={date}
                onPick={setDate}
                series={[{ key: "h", label: "健康设备率", color: "var(--ink)", values: series.map((s) => s.healthy_rate ?? null), area: true }]}
              />
              <Columns
                dates={dates}
                height={110}
                marker={date}
                onPick={setDate}
                stacks={["P0", "P1", "P2", "P3"].map((k) => ({ key: k, label: k, color: SEV_COLOR[k] }))}
                values={Object.fromEntries(["P0", "P1", "P2", "P3"].map((k) => [k, series.map((s) => (s.has_analysis ? s.severity?.[k] ?? 0 : null))]))}
              />
            </div>
          ) : (
            <div className="skeleton" style={{ height: 320 }} />
          )}
        </Panel>
        <Panel idx="B2" title="较前日变化" meta={<span>vs {a?.trend?.previous_date ?? "—"}</span>} className="span-4" flush>
          {a?.trend?.available ? (
            <div className="delta">
              <div className="delta-head">
                <DeltaCount label="新增" s="new" n={a.trend.counts?.new ?? 0} />
                <DeltaCount label="持续" s="continuing" n={a.trend.counts?.continuing ?? 0} />
                <DeltaCount label="消失" s="resolved" n={a.trend.counts?.resolved ?? 0} />
              </div>
              <DeltaList title="新增" rows={a.trend.new ?? []} s="new" link={link} />
              <DeltaList title="今日消失" rows={a.trend.resolved ?? []} s="resolved" link={link} />
            </div>
          ) : (
            <Empty title="NO BASELINE" hint="缺少前一日日报，无法对比" />
          )}
        </Panel>
      </div>

      <div className="grid g-12">
        <Panel idx="B3" title="CPU 占用 Top 10" meta={<span>阈值 80 / 90</span>} className="span-4">
          <HBars
            thresholds={[80, 90]}
            onPick={(id) => navigate(link(`/deck/device/${id}`))}
            rows={(a?.top_cpu ?? []).map((r) => ({ key: r.device_id, label: r.hostname ?? r.device_id, value: r.value ?? null, tone: loadTone(r.value) }))}
          />
        </Panel>
        <Panel idx="B4" title="内存占用 Top 10" meta={<span>阈值 80 / 90</span>} className="span-4">
          <HBars
            thresholds={[80, 90]}
            onPick={(id) => navigate(link(`/deck/device/${id}`))}
            rows={(a?.top_memory ?? []).map((r) => ({ key: r.device_id, label: r.hostname ?? r.device_id, value: r.value ?? null, tone: loadTone(r.value) }))}
          />
        </Panel>
        <Panel idx="B5" title="资源变化最大" meta={<span>CPU Δ vs 前日</span>} className="span-4">
          <HBars
            max={Math.max(10, ...(a?.trend?.resources ?? []).map((r) => Math.abs(r.cpu_delta ?? 0)))}
            unit=""
            onPick={(id) => navigate(link(`/deck/device/${id}`))}
            rows={[...(a?.trend?.resources ?? [])]
              .sort((x, y) => Math.abs(y.cpu_delta ?? 0) - Math.abs(x.cpu_delta ?? 0))
              .slice(0, 10)
              .map((r) => ({
                key: r.device_id,
                label: r.hostname ?? r.device_id,
                sub: `${num(r.cpu_previous)}→${num(r.cpu)}%`,
                value: Math.abs(r.cpu_delta ?? 0),
                tone: (r.cpu_delta ?? 0) > 0 ? "var(--signal)" : "var(--st-healthy)",
              }))}
          />
        </Panel>
      </div>

      <SecHead idx="03" title="物理层与采集面" en="PLANT & PIPELINE" />
      <div className="kpis">
        <Kpi label="接口 UP" value={num(t.ifUp)} unit={`/${num(t.ifTotal)}`} sub={`Down ${num(t.ifDown)} · Admin ${num(t.ifAdmin)}`} />
        <Kpi label="电源模块" value={t.psuPresent} unit={`/${t.psuCount}`} sub="在位 / 槽位" />
        <Kpi label="风扇" value={t.fanPresent} unit={`/${t.fanCount}`} sub="在位 / 槽位" />
        <Kpi label="温度传感器" value={t.sensors} sub={t.tempHot ? `最高 ${t.tempMax}°C · ${t.tempHot.device_id}` : "—"} />
        <Kpi label="日志 24h" value={num(t.logs24h)} sub={`Trap ${num(t.traps)}`} />
        <Kpi label="堆叠/集群" value={t.stacks} sub="多成员设备" />
        <Kpi label="命令成功" value={t.cmdOk} unit={`/${t.cmdTotal}`} sub={`原始输出 ${bytes(t.rawBytes)}`} to={link("/deck/ops")} />
      </div>

      <div className="grid g-12">
        <Panel idx="C1" title="处置建议" meta={<span>{a?.recommendations?.length ?? 0} 条 · 来自日报</span>} className="span-7" flush>
          {a?.recommendations?.length ? (
            <ol className="recs">
              {a.recommendations.map((r, i) => (
                <li key={i}>
                  <span className="mono">{String(i + 1).padStart(2, "0")}</span>
                  <span>{r}</span>
                </li>
              ))}
            </ol>
          ) : (
            <Empty title="NO ACTION" hint="今日无处置建议" />
          )}
        </Panel>
        <div className="span-5 col" style={{ gap: 14 }}>
          <Panel idx="C2" title="配置备份" meta={<span>BACKUP</span>}>
            <p style={{ fontSize: 12.5, lineHeight: 1.7 }}>{a?.backup_summary || "无日报备份摘要"}</p>
            {t.backupChanged.length > 0 && (
              <div className="col" style={{ marginTop: 10, gap: 6 }}>
                {t.backupChanged.map((d) => (
                  <Link key={d.device_id} to={link(`/deck/device/${d.device_id}`)} className="note" data-s="warning">
                    <b className="mono">{d.device_id}</b>
                    <span className="grow">{d.hostname}</span>
                    <span className="muted">{d.backup.change_summary || d.backup.label}</span>
                  </Link>
                ))}
              </div>
            )}
          </Panel>
          <Panel idx="C3" title="采集批次" meta={<Link to={link("/deck/ops")}>详情 →</Link>}>
            <div className="runs-mini">
              {(["basic", "standard"] as const).map((k) => {
                const r = fleet.runs[k];
                return (
                  <div key={k}>
                    <span className="label">{k.toUpperCase()}</span>
                    <b className="num">{r ? `${timeOf(r.started_at)} → ${timeOf(r.finished_at)}` : "未运行"}</b>
                    <span className="muted">
                      {r ? `${r.succeeded_count}/${r.eligible_count} 成功 · 失败 ${r.failed_count} · ${duration(r.duration_s)}` : "—"}
                    </span>
                  </div>
                );
              })}
            </div>
          </Panel>
          {a?.clock_unreliable_note && (
            <div className="note" data-s="info">
              <b>时钟</b>
              <span>{a.clock_unreliable_note}</span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

/**
 * Plain-language summary of the day, built only from fields already on the page:
 * collection counts, analysis risks by severity, the day-over-day trend and the
 * healthy-device rate. No inference beyond those numbers.
 */
function Brief({ fleet, healthDelta }: { fleet: FleetPayload; healthDelta: number | null }) {
  const a = fleet.analysis;
  const counts = fleet.day.counts;
  const total = counts.inventory_total ?? fleet.devices.length;
  const inspected = counts.inspected ?? 0;
  const failed = a?.counts?.fail_devices ?? counts.failed ?? 0;
  const notRun = counts.not_run ?? 0;
  const sev: Record<string, number> = {};
  (a?.charts?.severity ?? []).forEach((s) => (sev[s.key] = s.value ?? 0));
  const levels = (["P0", "P1", "P2", "P3"] as const).filter((k) => (sev[k] ?? 0) > 0);
  const levelName: Record<string, string> = { P0: "严重", P1: "高", P2: "中", P3: "提示" };
  const riskTotal = a?.risks?.length ?? 0;
  const riskDevices = a?.counts?.risk_devices ?? 0;
  const urgent = (sev.P0 ?? 0) + (sev.P1 ?? 0);
  const trend = a?.trend?.available ? a.trend.counts : undefined;

  return (
    <div className="brief-lede">
      <p>
        今日巡检 <em>{inspected}</em>
        <small>/{total}</small> 台设备
        {failed > 0 ? (
          <>
            ，<em className="bad">{failed}</em> 台采集失败
          </>
        ) : inspected >= total && total > 0 ? (
          "，全部完成采集"
        ) : null}
        {notRun > 0 && (
          <>
            ，<em>{notRun}</em> 台未运行
          </>
        )}
        。
      </p>
      {!a ? (
        <p className="muted">该日尚无日报，以下只展示采集落盘数据，不做风险研判。</p>
      ) : riskTotal === 0 ? (
        <p>规则研判未发现风险。</p>
      ) : (
        <p>
          规则研判发现 <em className={urgent ? "bad" : "warn"}>{riskTotal}</em> 条风险，涉及 <em>{riskDevices}</em> 台设备
          {urgent > 0 && (
            <>
              ，其中 <em className="bad">{urgent}</em> 条需优先处理
            </>
          )}
          。
          <span className="brief-levels">
            {levels.map((k) => (
              <span key={k} className="brief-level" data-s={k}>
                <i aria-hidden />
                {k} {levelName[k]} <b className="num">{sev[k]}</b>
              </span>
            ))}
          </span>
        </p>
      )}
      {a && (
        <p className="brief-tail">
          {trend ? (
            <>
              较前一日新增 <em>{trend.new ?? 0}</em> 条、消失 <em className="good">{trend.resolved ?? 0}</em> 条；
            </>
          ) : (
            "缺少前一日日报，无法对比；"
          )}
          健康设备率 <em>{a.healthy_rate === null || a.healthy_rate === undefined ? "—" : `${a.healthy_rate}%`}</em>
          {typeof a.healthy_devices === "number" && <small>（{a.healthy_devices}/{a.inspected_count ?? inspected} 台{healthDelta !== null ? `，较前日 ${signed(healthDelta, 0)} pt` : ""}）</small>}，风险等级
          {DAY_RISK_LABEL[a.risk_level ?? ""] ?? a.risk_level ?? "—"}。
        </p>
      )}
    </div>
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
      <div className="label" style={{ padding: "8px 14px 4px" }}>
        {title} · {rows.length}
      </div>
      {rows.slice(0, 8).map((r, i) => (
        <Link key={i} to={link(`/deck/device/${r.device_id}`)} className="delta-row" data-s={s}>
          <Sev level={r.severity} />
          <span className="ellipsis grow">
            <b>{codeLabel(r.code)}</b> <span className="muted">{r.port ?? ""}</span>
            <span className="sub ellipsis">{r.hostname}</span>
          </span>
        </Link>
      ))}
      {rows.length > 8 && <div className="label" style={{ padding: "6px 14px" }}>+{rows.length - 8} 条，见风险台账</div>}
    </div>
  );
}
