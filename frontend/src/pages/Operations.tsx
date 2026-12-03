import { useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, useResource } from "../api/client";
import type { DeviceCard, FleetPayload, RunSummary } from "../api/types";
import { useTip } from "../components/charts/hooks";
import { Shell } from "../components/Shell";
import { Column, DataTable, ErrorNote, Kpi, Loader, PageHead, Panel, SecHead } from "../components/ui";
import { bytes, devNo, duration, num, timeOf, weekday } from "../lib/format";
import { useDeck } from "../state";

function toSec(stamp?: string): number | null {
  const m = /(\d{2}):(\d{2}):(\d{2})/.exec(stamp ?? "");
  return m ? Number(m[1]) * 3600 + Number(m[2]) * 60 + Number(m[3]) : null;
}

export default function Operations() {
  const { date } = useDeck();
  const fleet = useResource<FleetPayload>(api.fleet(date));
  return (
    <Shell crumbs={[{ label: "采集作业" }]}>
      {fleet.error ? <ErrorNote error={fleet.error} onRetry={fleet.retry} /> : !fleet.data ? <Loader /> : <Body fleet={fleet.data} />}
    </Shell>
  );
}

function Body({ fleet }: { fleet: FleetPayload }) {
  const { date, link, days, setDate } = useDeck();
  const navigate = useNavigate();
  const runs = fleet.runs;
  const messages = useMemo(() => {
    const m = new Map<string, { basic?: string; standard?: string }>();
    (["basic", "standard"] as const).forEach((k) =>
      runs[k]?.devices.forEach((d) => m.set(d.device_id, { ...m.get(d.device_id), [k]: `${d.status ?? ""} ${d.message ?? ""}`.trim() })),
    );
    return m;
  }, [runs]);

  const columns: Column<DeviceCard>[] = [
    { key: "no", label: "#", render: (d) => <span className="mono muted">{devNo(d.device_id)}</span>, sort: (d) => d.device_id, width: 40 },
    {
      key: "host",
      label: "设备",
      render: (d) => (
        <span className="rowhead">
          {d.hostname}
          <span className="sub mono">
            {d.management_ip} · {d.vendor}
          </span>
        </span>
      ),
      sort: (d) => d.hostname,
    },
    ...(["basic", "standard"] as const).flatMap<Column<DeviceCard>>((k) => [
      {
        key: `${k}-st`,
        label: `${k} 结果`,
        render: (d) => {
          const c = d.collect[k];
          const st = (k === "basic" ? d.basic_status : d.standard_status) ?? null;
          return (
            <span>
              <span className="pill" data-s={st === "ok" ? "ok" : st === "fail" ? "fail" : "none"}>
                {st ?? "未运行"}
              </span>
              <span className="sub">{messages.get(d.device_id)?.[k] ?? (c?.error || "")}</span>
            </span>
          );
        },
        sort: (d) => (k === "basic" ? d.basic_status : d.standard_status) ?? "",
      },
      {
        key: `${k}-cmd`,
        label: "命令",
        num: true,
        render: (d) => {
          const c = d.collect[k];
          if (!c) return <span className="muted">—</span>;
          return (
            <span className="num" style={{ color: c.commands_ok < c.commands_total ? "var(--st-medium)" : undefined }}>
              {c.commands_ok}/{c.commands_total}
            </span>
          );
        },
        sort: (d) => (d.collect[k] ? d.collect[k]!.commands_ok / Math.max(1, d.collect[k]!.commands_total) : null),
      },
      {
        key: `${k}-t`,
        label: "耗时 · 输出",
        num: true,
        render: (d) => {
          const c = d.collect[k];
          if (!c) return <span className="muted">—</span>;
          return (
            <span className="num">
              {duration(c.duration_s)}
              <span className="sub">{bytes(c.bytes)}</span>
            </span>
          );
        },
        sort: (d) => d.collect[k]?.duration_s,
      },
    ]),
  ];

  const totalCmd = fleet.devices.reduce((a, d) => a + (d.collect.basic?.commands_total ?? 0) + (d.collect.standard?.commands_total ?? 0), 0);
  const okCmd = fleet.devices.reduce((a, d) => a + (d.collect.basic?.commands_ok ?? 0) + (d.collect.standard?.commands_ok ?? 0), 0);
  const archive = days.slice(0, 21);

  return (
    <div className="page">
      <PageHead code={`04 / OPERATIONS · ${date}`} title="采集作业" sub={<span className="mono">02:30 BASIC → 03:30 STANDARD → 04:00 REPORT → 04:15 REGISTRY · READ-ONLY</span>} />
      <div className="grid g-2">
        <RunCard name="BASIC" title="基础巡检" run={runs.basic} />
        <RunCard name="STANDARD" title="标准巡检" run={runs.standard} />
      </div>
      <div className="kpis kpis-5">
        <Kpi label="命令执行" value={okCmd} unit={`/${totalCmd}`} sub="成功 / 计划（两批合计）" />
        <Kpi label="命令失败" value={totalCmd - okCmd} status={totalCmd - okCmd > 0 ? "parse_warning" : undefined} sub="多为机型不支持的候选命令" />
        <Kpi label="原始输出" value={bytes(fleet.devices.reduce((a, d) => a + (d.collect.basic?.bytes ?? 0) + (d.collect.standard?.bytes ?? 0), 0))} sub="raw/ 落盘体积" />
        <Kpi label="配置备份" value={bytes(fleet.devices.reduce((a, d) => a + (d.backup.bytes ?? 0), 0))} sub={`${fleet.devices.filter((d) => d.backup.collected).length} 台已备份`} />
        <Kpi label="拂晓简报产物" value={[fleet.day.has_analysis, fleet.day.exports.daily_inspection_html, fleet.day.exports.registration_xlsx].filter(Boolean).length} unit="/3" sub="analysis · html · xlsx" />
      </div>

      <div className="ops-split">
        <div className="ops-col">
          <SecHead idx="01" title="采集时序" en="COLLECTION GANTT" />
          <Panel idx="G1" title="每台设备的会话窗口" meta={<span>悬停查看 · 点击进入档案</span>}>
            <Gantt devices={fleet.devices} runs={runs} onPick={(id) => navigate(link(`/deck/device/${id}`))} />
          </Panel>
        </div>

        <div className="ops-col">
          <SecHead idx="02" title="落盘存档" en="ARCHIVE" />
          <section className="panel">
            <div className="tbl-wrap">
              <table className="tbl compact ops-archive-tbl">
                <thead>
                  <tr>
                    <th>日期</th>
                    <th className="num">设备目录</th>
                    <th>data/</th>
                    <th>analysis.json</th>
                    <th>拂晓简报 HTML</th>
                    <th>登记表 XLSX</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {archive.map((d) => {
                    const htmlWithheld = d.withheld_exports?.includes("daily_inspection.html") ?? false;
                    const xlsxWithheld = d.withheld_exports?.includes("registration.xlsx") ?? false;
                    return (
                      <tr key={d.date} className="click" onClick={() => setDate(d.date)} style={d.date === date ? { background: "var(--signal-soft)" } : undefined}>
                        <td className="mono">
                          {d.date} <span className="muted">{weekday(d.date)}</span>
                        </td>
                        <td className="num">{d.device_count}</td>
                        <td>{flag(d.data_present)}</td>
                        <td>{flag(d.has_analysis)}</td>
                        <td>
                          {d.has_daily_inspection_html ? (
                            <a className="mono" href={api.export("daily_inspection.html", d.date)} onClick={(e) => e.stopPropagation()}>
                              下载 ↓
                            </a>
                          ) : htmlWithheld ? (
                            <span className="mono muted">演示不发布</span>
                          ) : (
                            flag(false)
                          )}
                        </td>
                        <td>
                          {d.has_registration_xlsx ? (
                            <a className="mono" href={api.export("registration.xlsx", d.date)} onClick={(e) => e.stopPropagation()}>
                              下载 ↓
                            </a>
                          ) : xlsxWithheld ? (
                            <span className="mono muted">演示不发布</span>
                          ) : (
                            flag(false)
                          )}
                        </td>
                        <td className="mono muted">{d.date === date ? "● 当前" : "切换 →"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div className="label" style={{ padding: "8px 14px", borderTop: "1px solid var(--line)" }}>
              显示最近 {archive.length} / {days.length} 个存档日 · 历史日只从已落盘数据重建，不重新采集
            </div>
          </section>
        </div>
      </div>

      <SecHead idx="03" title="逐台执行明细" en="PER-DEVICE" />
      <section className="panel">
        <DataTable rows={fleet.devices} columns={columns} rowKey={(d) => d.device_id} onRow={(d) => navigate(link(`/deck/device/${d.device_id}`))} />
      </section>
      <div className="note" data-s="info">
        <b>只读</b>
        <span>
          驾驶舱不登录设备、不下发命令、不调用模型。补采与恢复规则见 PROGRESS.md §3；需要设备详情请进入
          <Link to={link("/deck/fleet")} className="signal"> 设备群 </Link>。
        </span>
      </div>
    </div>
  );
}

function flag(on: boolean) {
  return <span className={`mono ${on ? "" : "muted"}`}>{on ? "■ 有" : "□ 无"}</span>;
}

function RunCard({ name, title, run }: { name: string; title: string; run: RunSummary | null }) {
  if (!run) {
    return (
      <Panel idx={name} title={title} meta={<span>NOT RUN</span>}>
        <div className="empty">
          <span className="label">该日无 summary_{name.toLowerCase()}.json</span>
        </div>
      </Panel>
    );
  }
  const okRatio = run.eligible_count ? (run.succeeded_count ?? 0) / run.eligible_count : 0;
  return (
    <Panel idx={name} title={title} meta={<span className="pill" data-s={run.success ? "ok" : "fail"}>{run.success ? "SUCCESS" : "FAILED"}</span>} className="signal-edge">
      <div className="run">
        <div className="run-window">
          <div>
            <span className="label">START</span>
            <b className="num">{timeOf(run.started_at)}</b>
          </div>
          <div className="run-line">
            <span className="mono muted">{duration(run.duration_s)}</span>
          </div>
          <div>
            <span className="label">FINISH</span>
            <b className="num">{timeOf(run.finished_at)}</b>
          </div>
        </div>
        <div className="run-bar">
          <i style={{ width: `${okRatio * 100}%` }} />
        </div>
        <dl className="run-stats">
          {(
            [
              ["应采", run.eligible_count],
              ["尝试", run.attempted_count],
              ["成功", run.succeeded_count],
              ["失败", run.failed_count],
              ["跳过", run.skipped_count],
              ["未尝试", run.not_attempted_count],
            ] as [string, number | undefined][]
          ).map(([k, v]) => (
            <div key={k}>
              <dt className="label">{k}</dt>
              <dd className="num" style={{ color: k === "失败" && (v ?? 0) > 0 ? "var(--st-critical)" : undefined }}>
                {num(v)}
              </dd>
            </div>
          ))}
        </dl>
        <div className="mono muted" style={{ fontSize: 10.5 }}>
          mode={run.mode} · order={run.order} · fail_fast={String(run.fail_fast)}
        </div>
      </div>
    </Panel>
  );
}

function Gantt({ devices, runs, onPick }: { devices: DeviceCard[]; runs: FleetPayload["runs"]; onPick: (id: string) => void }) {
  const tip = useTip();
  const lanes = (["basic", "standard"] as const).filter((k) => runs[k]);
  if (!lanes.length) return <div className="empty"><span className="label">无批次数据</span></div>;
  return (
    <div className="gantt">
      {lanes.map((k) => {
        const run = runs[k]!;
        const t0 = toSec(run.started_at) ?? 0;
        const t1 = Math.max(toSec(run.finished_at) ?? t0 + 60, t0 + 1);
        const span = t1 - t0;
        const ticks = Array.from({ length: 5 }, (_, i) => t0 + (span * i) / 4);
        return (
          <div key={k} className="gantt-lane">
            <div className="gantt-hd">
              <span className="label">{k.toUpperCase()}</span>
              <div className="gantt-axis">
                {ticks.map((t, i) => (
                  <span key={i} style={{ left: `${(i / 4) * 100}%` }} className="mono">
                    {new Date(t * 1000).toISOString().slice(11, 19)}
                  </span>
                ))}
              </div>
            </div>
            {devices.map((d) => {
              const c = d.collect[k];
              const a = toSec(c?.started_at);
              const b = toSec(c?.finished_at);
              const ok = c?.success !== false;
              return (
                <div key={d.device_id} className="gantt-row" onClick={() => onPick(d.device_id)}>
                  <span className="gantt-name ellipsis">
                    <span className="mono muted">{devNo(d.device_id)}</span> {d.hostname}
                  </span>
                  <span className="gantt-track">
                    {a !== null && b !== null && (
                      <i
                        className={ok ? "" : "bad"}
                        style={{ left: `${((a - t0) / span) * 100}%`, width: `${Math.max(0.6, ((b - a) / span) * 100)}%` }}
                        onMouseMove={(e) =>
                          tip.show(
                            e,
                            <div>
                              <div className="label">
                                {k} · {d.device_id}
                              </div>
                              <div>{d.hostname}</div>
                              <div className="row">
                                <span>窗口</span>
                                <b className="num">
                                  {timeOf(c?.started_at)} → {timeOf(c?.finished_at)}
                                </b>
                              </div>
                              <div className="row">
                                <span>命令</span>
                                <b className="num">
                                  {c?.commands_ok}/{c?.commands_total}
                                </b>
                              </div>
                              <div className="row">
                                <span>输出</span>
                                <b className="num">{bytes(c?.bytes)}</b>
                              </div>
                            </div>,
                          )
                        }
                        onMouseLeave={tip.hide}
                      />
                    )}
                  </span>
                  <span className="num muted gantt-dur">{duration(c?.duration_s)}</span>
                </div>
              );
            })}
          </div>
        );
      })}
      {tip.node}
    </div>
  );
}
