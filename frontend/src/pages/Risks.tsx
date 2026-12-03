import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, useResource } from "../api/client";
import type { FleetPayload, ParseWarning, RiskRow } from "../api/types";
import { StackBar } from "../components/charts/Charts";
import { DeviceDrawer } from "../components/DeviceDrawer";
import { Shell } from "../components/Shell";
import { Empty, ErrorNote, Kpi, Loader, PageHead, Panel, Sev, Tabs } from "../components/ui";
import { SEV_COLOR } from "../lib/fleet";
import { devNo, timeOf } from "../lib/format";
import { SEVERITY_ORDER, TREND_LABEL, codeLabel, roleLabel, severityRank } from "../lib/status";
import { useDeck } from "../state";

type Tab = "risks" | "alarms" | "change" | "parse";
type KeyedRiskRow = RiskRow & { _key: string };

const VALID_TABS: readonly Tab[] = ["risks", "alarms", "change", "parse"];

function codeSegmentColor(code: string, worstSev: string): string {
  if (code === "collect_fail") return "var(--st-failed)";
  if (
    code.endsWith("_unparsed") ||
    code.startsWith("json_") ||
    code.startsWith("missing_") ||
    code.startsWith("command_") ||
    code.startsWith("capability_")
  ) {
    return "var(--st-parse)";
  }
  return SEV_COLOR[worstSev] ?? "var(--ink-3)";
}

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
  const [searchParams, setSearchParams] = useSearchParams();

  const rawTab = searchParams.get("tab") as Tab | null;
  const tab: Tab = rawTab && (VALID_TABS as readonly string[]).includes(rawTab) ? rawTab : "risks";
  const sev = searchParams.get("sev") ?? "all";
  const code = searchParams.get("code") ?? "all";
  const q = searchParams.get("q") ?? "";
  const inspectId = searchParams.get("inspect");

  const setParam = useCallback(
    (key: string, value: string, fallback = "") => {
      const next = new URLSearchParams(searchParams);
      if (!value || value === fallback) next.delete(key);
      else next.set(key, value);
      setSearchParams(next, { replace: true });
    },
    [searchParams, setSearchParams],
  );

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

  const risks = useMemo<KeyedRiskRow[]>(
    () =>
      [...(a?.risks ?? [])]
        .sort(
          (x, y) => severityRank(x.severity) - severityRank(y.severity) || (y.consecutive_days ?? 0) - (x.consecutive_days ?? 0),
        )
        .map((r, idx) => ({ ...r, _key: `${r.device_id}::${r.code ?? ""}::${idx}` })),
    [a],
  );

  const codes = useMemo(() => {
    const m = new Map<string, { count: number; worst: string }>();
    for (const r of risks) {
      const k = r.code ?? "—";
      const sevKey = (r.severity ?? "P3").toUpperCase();
      const cur = m.get(k);
      if (!cur) {
        m.set(k, { count: 1, worst: sevKey });
      } else {
        m.set(k, {
          count: cur.count + 1,
          worst: severityRank(sevKey) < severityRank(cur.worst) ? sevKey : cur.worst,
        });
      }
    }
    return [...m.entries()].sort(
      (x, y) =>
        severityRank(x[1].worst) - severityRank(y[1].worst) ||
        y[1].count - x[1].count ||
        x[0].localeCompare(y[0]),
    );
  }, [risks]);

  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return risks.filter((r) => {
      if (sev !== "all" && r.severity !== sev) return false;
      if (code !== "all" && r.code !== code) return false;
      if (!needle) return true;
      return [r.device_id, r.hostname, r.management_ip, r.code, codeLabel(r.code), r.problem, r.sample]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()
        .includes(needle);
    });
  }, [risks, sev, code, q]);

  const tr = a?.trend;

  const orderedIds = useMemo(() => {
    if (!a) return fleet.devices.map((d) => d.device_id);
    if (tab === "alarms") return [...new Set((a.alarm_lines ?? []).map((r) => r.device_id))];
    if (tab === "change") {
      const all = [...(tr?.new ?? []), ...(tr?.continuing ?? []), ...(tr?.resolved ?? [])];
      return [...new Set(all.map((r) => r.device_id))];
    }
    if (tab === "parse") return [...new Set((a.parse_warnings ?? []).map((w) => w.device_id))];
    return [...new Set(filtered.map((r) => r.device_id))];
  }, [a, tab, filtered, tr, fleet.devices]);

  const maxAge = Math.max(1, ...risks.map((r) => r.consecutive_days ?? 0));

  if (!a) {
    return (
      <div className="page">
        <PageHead code={`02 / RISK LEDGER · ${date}`} title="风险台账" sub="该日没有 analysis.json" />
        <Empty title="NO ANALYSIS" hint="风险由 04:00 拂晓简报生成；该日拂晓简报缺失，驾驶舱不自行推算风险" />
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

  return (
    <div className="page">
      <PageHead
        code={`02 / RISK LEDGER · ${date}`}
        title="风险台账"
        sub={<span className="mono">{`analysis.json · REPORT ${timeOf(a.generated_at)}`}</span>}
      />
      <div className="kpis">
        {SEVERITY_ORDER.map((s) => (
          <Kpi
            key={s}
            label={`${s} 条目`}
            value={risks.filter((r) => r.severity === s).length}
            status={risks.some((r) => r.severity === s) ? s : undefined}
            sub={`${new Set(risks.filter((r) => r.severity === s).map((r) => r.device_id)).size} 台设备`}
          />
        ))}
        <Kpi label="告警原文" value={a.alarm_lines?.length ?? 0} sub="alarm_lines" />
        <Kpi label="新增 / 消失" value={`${tr?.counts?.new ?? 0}/${tr?.counts?.resolved ?? 0}`} sub={`持续 ${tr?.counts?.continuing ?? 0}`} />
        <Kpi
          label="解析提示"
          value={a.parse_warnings?.length ?? 0}
          status={(a.parse_warnings?.length ?? 0) > 0 ? "parse_warning" : undefined}
          sub="不影响健康设备率"
        />
      </div>

      <Panel idx="R0" title="风险构成" meta={<span>BY CODE · 按最高级别着色</span>}>
        <StackBar
          segments={codes.map(([k, info]) => ({
            key: k,
            label: codeLabel(k),
            value: info.count,
            color: codeSegmentColor(k, info.worst),
          }))}
        />
      </Panel>

      <section className="panel">
        <Tabs<Tab>
          value={tab}
          onChange={(next) => setParam("tab", next, "risks")}
          tabs={[
            { key: "risks", label: "风险条目", count: risks.length },
            { key: "alarms", label: "告警原文", count: a.alarm_lines?.length ?? 0 },
            {
              key: "change",
              label: "较前日变化",
              count: (tr?.new?.length ?? 0) + (tr?.continuing?.length ?? 0) + (tr?.resolved?.length ?? 0),
            },
            { key: "parse", label: "解析提示", count: a.parse_warnings?.length ?? 0 },
          ]}
        />
        {tab === "risks" && (
          <>
            <div className="filters" style={{ padding: "10px 14px", borderBottom: "1px solid var(--line)" }}>
              <input
                className="field risks-search"
                placeholder="搜索主机名 / IP / 风险代码 / 问题描述"
                value={q}
                onChange={(e) => setParam("q", e.target.value)}
              />
              <div className="status-filter">
                <button type="button" className={sev === "all" ? "on" : ""} onClick={() => setParam("sev", "all", "all")}>
                  全部
                </button>
                {SEVERITY_ORDER.filter((s) => risks.some((r) => r.severity === s)).map((s) => (
                  <button
                    type="button"
                    key={s}
                    className={sev === s ? "on" : ""}
                    data-s={s}
                    onClick={() => setParam("sev", sev === s ? "all" : s, "all")}
                  >
                    <i className="sq" />
                    {s}
                  </button>
                ))}
              </div>
              <select className="field" value={code} onChange={(e) => setParam("code", e.target.value, "all")} aria-label="风险类型">
                <option value="all">全部类型</option>
                {codes.map(([k, info]) => (
                  <option key={k} value={k}>
                    {codeLabel(k)} ({info.count})
                  </option>
                ))}
              </select>
              <span className="label" style={{ marginLeft: "auto" }}>
                {filtered.length} / {risks.length}
              </span>
            </div>
            <RiskLedger
              rows={filtered}
              filterKey={`${sev}|${code}|${q}`}
              maxAge={maxAge}
              link={link}
              inspectId={inspectId}
              onInspect={openInspect}
            />
          </>
        )}
        {tab === "alarms" && <AlarmLines rows={a.alarm_lines ?? []} link={link} onInspect={openInspect} />}
        {tab === "change" && (
          <div className="grid g-3" style={{ padding: 14 }}>
            {(["new", "continuing", "resolved"] as const).map((k) => (
              <ChangeColumn key={k} k={k} rows={tr?.[k] ?? []} prev={tr?.previous_date} onInspect={openInspect} />
            ))}
          </div>
        )}
        {tab === "parse" && <ParseList rows={a.parse_warnings ?? []} onInspect={openInspect} />}
      </section>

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

function RiskLedger({
  rows,
  filterKey,
  maxAge,
  link,
  inspectId,
  onInspect,
}: {
  rows: KeyedRiskRow[];
  filterKey: string;
  maxAge: number;
  link: (p: string) => string;
  inspectId: string | null;
  onInspect: (id: string) => void;
}) {
  const [openKey, setOpenKey] = useState<string | null>(null);
  useEffect(() => {
    setOpenKey(null);
  }, [filterKey]);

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
            <th style={{ width: 34 }} />
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const isOpen = openKey === r._key;
            const detailId = `risk-detail-${r._key.replace(/[^a-zA-Z0-9_-]/g, "_")}`;
            return (
              <Fragment key={r._key}>
                <tr data-selected={r.device_id === inspectId || undefined}>
                  <td>
                    <Sev level={r.severity} />
                  </td>
                  <td>
                    <button
                      type="button"
                      className="risk-expand-btn"
                      aria-expanded={isOpen}
                      aria-controls={detailId}
                      onClick={() => setOpenKey(isOpen ? null : r._key)}
                    >
                      <b>{codeLabel(r.code)}</b>
                      <span className="sub">{r.problem}</span>
                    </button>
                  </td>
                  <td>
                    <div className="risk-dev-line">
                      <button
                        type="button"
                        className="risk-dev-btn rowhead ellipsis"
                        onClick={() => onInspect(r.device_id)}
                        title="在抽屉中检视设备"
                      >
                        {r.hostname ?? r.device_id}
                      </button>
                      <Link to={link(`/deck/device/${r.device_id}`)} className="fleet-dossier-link" title="打开完整设备档案">
                        档案
                      </Link>
                    </div>
                    <span className="sub mono">
                      {devNo(r.device_id)} · {r.management_ip} · {r.vendor} · {roleLabel(r.role)}
                    </span>
                  </td>
                  <td>
                    {r.trend ? (
                      <span className="pill" data-s={r.trend}>
                        {r.trend_label ?? TREND_LABEL[r.trend] ?? r.trend}
                      </span>
                    ) : (
                      <span className="muted">—</span>
                    )}
                  </td>
                  <td>
                    <span className="age">
                      <span className="meter" style={{ ["--c" as string]: (r.consecutive_days ?? 0) >= 7 ? "var(--st-warning)" : "var(--ink-3)" }}>
                        <i style={{ width: `${((r.consecutive_days ?? 0) / maxAge) * 100}%` }} />
                      </span>
                      <span className="num">{r.consecutive_days ?? "—"}d</span>
                    </span>
                  </td>
                  <td className="num">{r.deduction !== undefined ? `−${r.deduction}` : "—"}</td>
                  <td>
                    <button
                      type="button"
                      className="risk-toggle-btn mono muted"
                      aria-expanded={isOpen}
                      aria-controls={detailId}
                      aria-label={isOpen ? "收起详情" : "展开详情"}
                      onClick={() => setOpenKey(isOpen ? null : r._key)}
                    >
                      {isOpen ? "−" : "+"}
                    </button>
                  </td>
                </tr>
                {isOpen && (
                  <tr id={detailId} className="expand">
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
                            <dd className="mono">
                              {r.native_level}
                              {r.alarm_kind ? ` · ${r.alarm_kind}` : ""}
                            </dd>
                          </>
                        )}
                        {r.ports && r.ports.length > 0 && (
                          <>
                            <dt>端口</dt>
                            <dd className="row wrap" style={{ gap: 4 }}>
                              {r.ports.map((p) => (
                                <span key={p} className="chip">
                                  {p}
                                </span>
                              ))}
                            </dd>
                          </>
                        )}
                        {r.repeat_count !== undefined && (
                          <>
                            <dt>重复</dt>
                            <dd className="num">
                              {r.repeat_count} 次 · 样本 {r.sample_count ?? "—"}
                            </dd>
                          </>
                        )}
                        {r.device_recorded_time && (
                          <>
                            <dt>设备记录时间</dt>
                            <dd className="mono">
                              {r.device_recorded_time}
                              {r.clock_unreliable ? "（设备时钟不可信）" : ""}
                            </dd>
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
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function AlarmLines({
  rows,
  link,
  onInspect,
}: {
  rows: RiskRow[];
  link: (p: string) => string;
  onInspect: (id: string) => void;
}) {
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
                <div className="risk-dev-line">
                  <button
                    type="button"
                    className="risk-dev-btn rowhead ellipsis"
                    onClick={() => onInspect(r.device_id)}
                    title="在抽屉中检视设备"
                  >
                    {r.hostname ?? r.device_id}
                  </button>
                  <Link to={link(`/deck/device/${r.device_id}`)} className="fleet-dossier-link" title="打开完整设备档案">
                    档案
                  </Link>
                </div>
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

function ChangeColumn({
  k,
  rows,
  prev,
  onInspect,
}: {
  k: "new" | "continuing" | "resolved";
  rows: RiskRow[];
  prev?: string;
  onInspect: (id: string) => void;
}) {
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
        <button key={i} type="button" className="change-row" onClick={() => onInspect(r.device_id)}>
          <Sev level={r.severity} />
          <span className="grow ellipsis">
            <b>{codeLabel(r.code)}</b> <span className="muted">{r.port ?? ""}</span>
            <span className="sub ellipsis">{r.hostname ?? r.device_id}</span>
          </span>
          {r.consecutive_days !== undefined && <span className="num muted">{r.consecutive_days}d</span>}
        </button>
      ))}
    </div>
  );
}

function ParseList({ rows, onInspect }: { rows: ParseWarning[]; onInspect: (id: string) => void }) {
  if (!rows.length) return <Empty title="NO PARSE WARNING" />;
  return (
    <div className="col" style={{ padding: 14, gap: 8 }}>
      <div className="note" data-s="parse_warning">
        <b>说明</b>
        <span>解析提示表示某分区命令失败、未能解析，或该型号与软件版本已确认不支持此项查询，状态为“未评估”，不得当作正常；不参与 P0–P2 扣分，不影响健康设备率与设备分。</span>
      </div>
      {rows.map((w, i) => (
        <button key={i} type="button" className="note note-btn" data-s="parse_warning" onClick={() => onInspect(w.device_id)}>
          <span className="mono" style={{ minWidth: 120 }}>
            <span title={w.code}>{codeLabel(w.code)}</span>
            <span className="sub">{w.file}</span>
          </span>
          <span className="grow">
            <b>{w.hostname ?? w.device_id}</b> <span className="mono muted">{w.management_ip}</span>
            <span className="sub">{w.message}</span>
          </span>
        </button>
      ))}
    </div>
  );
}
