import { Fragment, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, useResource } from "../api/client";
import type { FleetPayload, ParseWarning, RiskRow } from "../api/types";
import { StackBar } from "../components/charts/Charts";
import { Shell } from "../components/Shell";
import { Empty, ErrorNote, Kpi, Loader, PageHead, Panel, Sev, Tabs } from "../components/ui";
import { devNo, timeOf } from "../lib/format";
import { SEVERITY_ORDER, TREND_LABEL, codeLabel, roleLabel, severityRank } from "../lib/status";
import { useDeck } from "../state";

type Tab = "risks" | "alarms" | "change" | "parse";

export default function Risks() {
  const { date } = useDeck();
  const fleet = useResource<FleetPayload>(api.fleet(date));
  return (
    <Shell crumbs={[{ label: "风险台账" }]}>
      {fleet.error ? <ErrorNote error={fleet.error} onRetry={fleet.retry} /> : !fleet.data ? <Loader /> : <Body fleet={fleet.data} />}
    </Shell>
  );
}

function Body({ fleet }: { fleet: FleetPayload }) {
  const { date, link } = useDeck();
  const a = fleet.analysis;
  const [tab, setTab] = useState<Tab>("risks");
  const [sev, setSev] = useState<string>("all");
  const [code, setCode] = useState<string>("all");
  const risks = useMemo(
    () => [...(a?.risks ?? [])].sort((x, y) => severityRank(x.severity) - severityRank(y.severity) || (y.consecutive_days ?? 0) - (x.consecutive_days ?? 0)),
    [a],
  );
  const codes = useMemo(() => {
    const m = new Map<string, number>();
    risks.forEach((r) => m.set(r.code ?? "—", (m.get(r.code ?? "—") ?? 0) + 1));
    return [...m.entries()].sort((x, y) => y[1] - x[1]);
  }, [risks]);
  const filtered = risks.filter((r) => (sev === "all" || r.severity === sev) && (code === "all" || r.code === code));
  const maxAge = Math.max(1, ...risks.map((r) => r.consecutive_days ?? 0));
  const tr = a?.trend;

  if (!a) {
    return (
      <div className="page">
        <PageHead code={`02 / RISK LEDGER · ${date}`} title="风险台账" sub="该日没有 analysis.json" />
        <Empty title="NO ANALYSIS" hint="风险由 04:00 拂晓简报生成；该日拂晓简报缺失，驾驶舱不自行推算风险" />
      </div>
    );
  }

  return (
    <div className="page">
      <PageHead code={`02 / RISK LEDGER · ${date}`} title="风险台账" sub={<span className="mono">{`analysis.json · REPORT ${timeOf(a.generated_at)}`}</span>} />
      <div className="kpis">
        {SEVERITY_ORDER.map((s) => (
          <Kpi key={s} label={`${s} 条目`} value={risks.filter((r) => r.severity === s).length} status={risks.some((r) => r.severity === s) ? s : undefined} sub={`${new Set(risks.filter((r) => r.severity === s).map((r) => r.device_id)).size} 台设备`} />
        ))}
        <Kpi label="告警原文" value={a.alarm_lines?.length ?? 0} sub="alarm_lines" />
        <Kpi label="新增 / 消失" value={`${tr?.counts?.new ?? 0}/${tr?.counts?.resolved ?? 0}`} sub={`持续 ${tr?.counts?.continuing ?? 0}`} />
        <Kpi label="解析提示" value={a.parse_warnings?.length ?? 0} status={(a.parse_warnings?.length ?? 0) > 0 ? "parse_warning" : undefined} sub="不影响健康设备率" />
      </div>

      <Panel idx="R0" title="风险构成" meta={<span>BY CODE</span>}>
        <StackBar
          segments={codes.map(([k, n], i) => ({
            key: k,
            label: codeLabel(k),
            value: n,
            color: `color-mix(in srgb, var(--ink) ${88 - i * 12}%, var(--bg))`,
          }))}
        />
      </Panel>

      <section className="panel">
        <Tabs<Tab>
          value={tab}
          onChange={setTab}
          tabs={[
            { key: "risks", label: "风险条目", count: risks.length },
            { key: "alarms", label: "告警原文", count: a.alarm_lines?.length ?? 0 },
            { key: "change", label: "较前日变化", count: (tr?.new?.length ?? 0) + (tr?.continuing?.length ?? 0) + (tr?.resolved?.length ?? 0) },
            { key: "parse", label: "解析提示", count: a.parse_warnings?.length ?? 0 },
          ]}
        />
        {tab === "risks" && (
          <>
            <div className="filters" style={{ padding: "10px 14px", borderBottom: "1px solid var(--line)" }}>
              <div className="status-filter">
                <button className={sev === "all" ? "on" : ""} onClick={() => setSev("all")}>
                  全部
                </button>
                {SEVERITY_ORDER.filter((s) => risks.some((r) => r.severity === s)).map((s) => (
                  <button key={s} className={sev === s ? "on" : ""} data-s={s} onClick={() => setSev(sev === s ? "all" : s)}>
                    <i className="sq" />
                    {s}
                  </button>
                ))}
              </div>
              <select className="field" value={code} onChange={(e) => setCode(e.target.value)} aria-label="风险类型">
                <option value="all">全部类型</option>
                {codes.map(([k, n]) => (
                  <option key={k} value={k}>
                    {codeLabel(k)} ({n})
                  </option>
                ))}
              </select>
              <span className="label" style={{ marginLeft: "auto" }}>
                {filtered.length} / {risks.length}
              </span>
            </div>
            <RiskLedger rows={filtered} maxAge={maxAge} link={link} />
          </>
        )}
        {tab === "alarms" && <AlarmLines rows={a.alarm_lines ?? []} link={link} />}
        {tab === "change" && (
          <div className="grid g-3" style={{ padding: 14 }}>
            {(["new", "continuing", "resolved"] as const).map((k) => (
              <ChangeColumn key={k} k={k} rows={tr?.[k] ?? []} link={link} prev={tr?.previous_date} />
            ))}
          </div>
        )}
        {tab === "parse" && <ParseList rows={a.parse_warnings ?? []} link={link} />}
      </section>
    </div>
  );
}

function RiskLedger({ rows, maxAge, link }: { rows: RiskRow[]; maxAge: number; link: (p: string) => string }) {
  const [open, setOpen] = useState<number | null>(null);
  if (!rows.length) return <Empty title="NO RISK" hint="当前筛选无风险条目" />;
  return (
    <div className="tbl-wrap">
      <table className="tbl wraptext ledger">
        <thead>
          <tr>
            <th style={{ width: 54 }}>级别</th>
            <th>问题</th>
            <th>设备</th>
            <th>趋势</th>
            <th style={{ width: 170 }}>持续</th>
            <th className="num">扣分</th>
            <th style={{ width: 28 }} />
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <Fragment key={i}>
              <tr className="click" onClick={() => setOpen(open === i ? null : i)}>
                <td>
                  <Sev level={r.severity} />
                </td>
                <td>
                  <b>{codeLabel(r.code)}</b>
                  <span className="sub">{r.problem}</span>
                </td>
                <td>
                  <Link to={link(`/deck/device/${r.device_id}`)} onClick={(e) => e.stopPropagation()} className="rowhead">
                    {r.hostname}
                  </Link>
                  <span className="sub mono">
                    {devNo(r.device_id)} · {r.management_ip} · {r.vendor} · {roleLabel(r.role)}
                  </span>
                </td>
                <td>{r.trend ? <span className="pill" data-s={r.trend}>{r.trend_label ?? TREND_LABEL[r.trend] ?? r.trend}</span> : <span className="muted">—</span>}</td>
                <td>
                  <span className="age">
                    <span className="meter" style={{ ["--c" as string]: (r.consecutive_days ?? 0) >= 7 ? "var(--st-warning)" : "var(--ink-3)" }}>
                      <i style={{ width: `${((r.consecutive_days ?? 0) / maxAge) * 100}%` }} />
                    </span>
                    <span className="num">{r.consecutive_days ?? "—"}d</span>
                  </span>
                </td>
                <td className="num">{r.deduction !== undefined ? `−${r.deduction}` : "—"}</td>
                <td className="mono muted">{open === i ? "−" : "+"}</td>
              </tr>
              {open === i && (
                <tr className="expand">
                  <td />
                  <td colSpan={6}>
                    <dl className="kv-list">
                      <dt>影响</dt>
                      <dd>{r.impact ?? "—"}</dd>
                      <dt>建议</dt>
                      <dd>{r.recommendation ?? "—"}</dd>
                      {r.native_level && (
                        <>
                          <dt>原生级别</dt>
                          <dd className="mono">{r.native_level}{r.alarm_kind ? ` · ${r.alarm_kind}` : ""}</dd>
                        </>
                      )}
                      {r.ports && r.ports.length > 0 && (
                        <>
                          <dt>端口</dt>
                          <dd className="row wrap" style={{ gap: 4 }}>
                            {r.ports.map((p) => <span key={p} className="chip">{p}</span>)}
                          </dd>
                        </>
                      )}
                      {r.repeat_count !== undefined && (
                        <>
                          <dt>重复</dt>
                          <dd className="num">{r.repeat_count} 次 · 样本 {r.sample_count ?? "—"}</dd>
                        </>
                      )}
                      {r.device_recorded_time && (
                        <>
                          <dt>设备记录时间</dt>
                          <dd className="mono">{r.device_recorded_time}{r.clock_unreliable ? "（设备时钟不可信）" : ""}</dd>
                        </>
                      )}
                      {(r.sample_full || r.sample) && (
                        <>
                          <dt>原文</dt>
                          <dd>
                            <div className="term">{r.sample_full ?? r.sample}</div>
                          </dd>
                        </>
                      )}
                    </dl>
                  </td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function AlarmLines({ rows, link }: { rows: RiskRow[]; link: (p: string) => string }) {
  if (!rows.length) return <Empty title="NO ALARM LINES" />;
  return (
    <div className="tbl-wrap">
      <table className="tbl wraptext">
        <thead>
          <tr>
            <th>级别</th>
            <th>类型</th>
            <th>设备</th>
            <th>原文</th>
            <th className="num">重复</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <td>
                <Sev level={r.severity} />
                <span className="sub mono">{r.native_level}</span>
              </td>
              <td>
                <b>{codeLabel(r.code)}</b>
                <span className="sub">{r.problem}</span>
              </td>
              <td>
                <Link to={link(`/deck/device/${r.device_id}`)} className="rowhead">
                  {r.hostname}
                </Link>
                <span className="sub mono">{r.management_ip}</span>
              </td>
              <td style={{ maxWidth: 520 }}>
                <span className="mono" style={{ fontSize: 11, wordBreak: "break-all" }}>
                  {r.sample_full ?? r.sample}
                </span>
                {r.device_recorded_time && <span className="sub mono">设备时间 {r.device_recorded_time}</span>}
              </td>
              <td className="num">{r.repeat_count ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ChangeColumn({ k, rows, link, prev }: { k: "new" | "continuing" | "resolved"; rows: RiskRow[]; link: (p: string) => string; prev?: string }) {
  return (
    <div className="change-col" data-s={k}>
      <div className="change-hd">
        <span className="sq" />
        <b>{TREND_LABEL[k]}</b>
        <span className="num">{rows.length}</span>
        <span className="label" style={{ marginLeft: "auto" }}>
          vs {prev ?? "—"}
        </span>
      </div>
      {rows.length === 0 && <Empty title="NONE" />}
      {rows.map((r, i) => (
        <Link key={i} to={link(`/deck/device/${r.device_id}`)} className="change-row">
          <Sev level={r.severity} />
          <span className="grow ellipsis">
            <b>{codeLabel(r.code)}</b> <span className="mono muted">{r.port ?? ""}</span>
            <span className="sub ellipsis">{r.hostname}</span>
          </span>
          {r.consecutive_days !== undefined && <span className="num muted">{r.consecutive_days}d</span>}
        </Link>
      ))}
    </div>
  );
}

function ParseList({ rows, link }: { rows: ParseWarning[]; link: (p: string) => string }) {
  if (!rows.length) return <Empty title="NO PARSE WARNING" />;
  return (
    <div className="col" style={{ padding: 14, gap: 8 }}>
      <div className="note" data-s="parse_warning">
        <b>说明</b>
        <span>解析提示表示某分区命令失败、未能解析，或该型号与软件版本已确认不支持此项查询，状态为“未评估”，不得当作正常；不参与 P0–P2 扣分，不影响健康设备率与设备分。</span>
      </div>
      {rows.map((w, i) => (
        <Link key={i} to={link(`/deck/device/${w.device_id}`)} className="note" data-s="parse_warning">
          <span className="mono" style={{ minWidth: 120 }}>
            <span title={w.code}>{codeLabel(w.code)}</span>
            <span className="sub">{w.file}</span>
          </span>
          <span className="grow">
            <b>{w.hostname}</b> <span className="mono muted">{w.management_ip}</span>
            <span className="sub">{w.message}</span>
          </span>
        </Link>
      ))}
    </div>
  );
}
