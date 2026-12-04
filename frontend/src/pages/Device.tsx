import { ReactNode, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ApiError, api, useResource } from "../api/client";
import type { DevicePayload, DeviceTrendPayload, FleetPayload, MetaDetail, RiskRow, TempItem } from "../api/types";
import { Gauge, LineChart, Ring } from "../components/charts/Charts";
import { useTip } from "../components/charts/hooks";
import { Shell } from "../components/Shell";
import { Empty, ErrorNote, Loader, Meter, Panel, Seg, Sev, StatusPill, loadTone } from "../components/ui";
import { SEV_COLOR, TEMP_TONE_VAR, tempTone } from "../lib/fleet";
import { bytes, devNo, kb, num, pct, shortDate, signed, uptimeShort, weekday } from "../lib/format";
import { STATUS_LABEL, TREND_LABEL, asStatus, codeLabel, roleLabel, severityRank, typeLabel } from "../lib/status";
import { useDeck } from "../state";

const SECTIONS = [
  ["risk", "01", "风险与建议"],
  ["env", "02", "环境 · 电源风扇温度"],
  ["res", "03", "计算资源"],
  ["if", "04", "接口"],
  ["log", "05", "告警与日志"],
  ["clock", "06", "时钟 · NTP"],
  ["stack", "07", "堆叠 / 高可用"],
  ["cfg", "08", "配置备份"],
  ["id", "09", "身份铭牌"],
  ["cmd", "10", "采集命令"],
] as const;

export default function Device() {
  const { id = "" } = useParams();
  const { date, link } = useDeck();
  const [days, setDays] = useState(30);
  const dossier = useResource<DevicePayload>(api.device(id, date));
  const trend = useResource<DeviceTrendPayload>(api.deviceTrend(id, date, days));
  const fleet = useResource<FleetPayload>(api.fleet(date));
  const ids = fleet.data?.devices.map((d) => d.device_id) ?? [];
  const pos = ids.indexOf(id);
  const navigate = useNavigate();
  const prevId = pos > 0 ? ids[pos - 1] : undefined;
  const nextId = pos >= 0 && pos < ids.length - 1 ? ids[pos + 1] : undefined;

  const err = dossier.error;
  return (
    <Shell crumbs={[{ label: "设备群", to: link("/deck/fleet") }, { label: dossier.data?.card.hostname ?? id }]}>
      {err ? (
        err instanceof ApiError && err.status === 404 ? (
          <div className="page">
            <Empty title="UNKNOWN DEVICE" hint={`${id} 不在设备清单，或 ${date} 无该设备记录`} />
          </div>
        ) : (
          <ErrorNote error={err} onRetry={dossier.retry} />
        )
      ) : !dossier.data ? (
        <Loader text={`读取 ${id} 档案`} />
      ) : (
        <Body
          d={dossier.data}
          trend={trend.data}
          days={days}
          setDays={setDays}
          nav={
            <div className="row">
              <button className="btn" disabled={!prevId} onClick={() => prevId && navigate(link(`/deck/device/${prevId}`))}>
                ‹ {prevId ?? ""}
              </button>
              <span className="mono muted" style={{ fontSize: 11 }}>
                {pos + 1}/{ids.length || "—"}
              </span>
              <button className="btn" disabled={!nextId} onClick={() => nextId && navigate(link(`/deck/device/${nextId}`))}>
                {nextId ?? ""} ›
              </button>
            </div>
          }
        />
      )}
    </Shell>
  );
}

function Body({ d, trend, days, setDays, nav }: { d: DevicePayload; trend: DeviceTrendPayload | null; days: number; setDays: (n: number) => void; nav: ReactNode }) {
  const { date, setDate } = useDeck();
  const c = d.card;
  const s = asStatus(c.status);
  const an = d.analysis;
  const pts = trend?.points ?? [];
  const dates = pts.map((p) => p.date);
  const identity = d.identity ?? {};
  const inv = d.inventory ?? {};

  return (
    <div className="page device" data-s={s}>
      <header className="dev-hd">
        <div className="dev-no">
          <span className="label">DEVICE</span>
          <span className="num">{devNo(c.device_id)}</span>
        </div>
        <div className="grow" style={{ minWidth: 0 }}>
          <div className="row wrap" style={{ gap: 8, marginBottom: 6 }}>
            <StatusPill status={c.status} solid />
            {c.risk_level && <Sev level={c.risk_level} />}
            {typeof c.device_score === "number" && (
              <span className="chip ink dev-score-chip" title="100 − 本机风险扣分，最低 0（docs/reporting.md「计分」）">
                <span>设备分</span>
                <b className="num">{c.device_score}</b>
              </span>
            )}
            <span className="chip">{c.vendor}</span>
            <span className="chip">{typeLabel(c.device_type)}</span>
            <span className="chip">{roleLabel(c.role)}</span>
            {c.tags.map((t) => (
              <span key={t} className={`chip ${t === "critical" ? "ink" : ""}`}>
                #{t}
              </span>
            ))}
          </div>
          <h1 className="dev-name">{c.hostname}</h1>
          <div className="dev-sub mono">
            {c.management_ip} · {c.model_full ?? c.model} · {c.software_version} · {c.site} · {c.device_id}
          </div>
        </div>
        <div className="col" style={{ alignItems: "flex-end", gap: 10 }}>
          {nav}
          <span className="label">
            {date} {weekday(date)} · 运行 {uptimeShort(c.uptime_minutes)}
          </span>
        </div>
      </header>

      <StatusStrip pts={pts} current={date} onPick={setDate} />

      <div className="dev-layout">
        <nav className="dev-toc">
          <span className="label">档案目录 INDEX</span>
          {SECTIONS.map(([key, idx, name]) => (
            <a key={key} href={`#sec-${key}`} onClick={(e) => { e.preventDefault(); document.getElementById(`sec-${key}`)?.scrollIntoView({ block: "start" }); }}>
              <span className="mono">{idx}</span>
              {name}
            </a>
          ))}
          <div className="dev-toc-foot">
            <span className="label">趋势窗口</span>
            <Seg<number> options={[14, 30, 60, 90].map((n) => ({ key: n, label: String(n) }))} value={days} onChange={setDays} />
          </div>
        </nav>

        <div className="dev-sections">
          {/* 01 risk */}
          <Section k="risk">
            <RiskBlock d={d} />
            <Panel idx="01.E" title={`${days} 日设备分`} meta={<span>100 − 本机扣分</span>} style={{ marginTop: 14 }}>
              <LineChart dates={dates} height={150} yMax={100} marker={date} onPick={setDate} series={[{ key: "ds", label: "设备分", color: "var(--ink)", values: pts.map((p) => p.device_score ?? null), area: true }]} />
            </Panel>
          </Section>

          {/* 02 environment */}
          <Section k="env">
            <EnvBlock d={d} />
            <Panel idx="02.D" title={`${days} 日最高温度`} meta={<span>°C</span>} style={{ marginTop: 14 }}>
              <LineChart dates={dates} height={170} marker={date} onPick={setDate} unit="°C" series={[{ key: "t", label: "最高温度", color: "var(--signal)", values: pts.map((p) => p.temp_max), area: true }]} />
            </Panel>
          </Section>

          {/* 03 resources */}
          <Section k="res">
            <div className="grid g-12">
              <Panel idx="03.A" title="CPU" meta={<span>{an.cpu_rank ? `全网第 ${an.cpu_rank}` : ""}</span>} className="span-3">
                <div className="col" style={{ alignItems: "center" }}>
                  <Gauge value={c.cpu} label="CPU %" tone={loadTone(c.cpu)} size={180} sub={`Δ ${signed(c.cpu_delta, 1)}`} />
                  <span className="mono muted" style={{ fontSize: 11 }}>{d.resources?.cpu?.raw_summary ?? ""}</span>
                </div>
              </Panel>
              <Panel idx="03.B" title="内存" meta={<span>{an.memory_rank ? `全网第 ${an.memory_rank}` : ""}</span>} className="span-3">
                <div className="col" style={{ alignItems: "center" }}>
                  <Gauge value={c.memory} label="MEMORY %" tone={loadTone(c.memory)} size={180} sub={`Δ ${signed(c.memory_delta, 1)}`} />
                  <span className="mono muted" style={{ fontSize: 11, textAlign: "center" }}>
                    {d.resources?.memory?.used ?? "—"} / {d.resources?.memory?.total ?? "—"}
                  </span>
                </div>
              </Panel>
              <Panel idx="03.C" title={`${days} 日 CPU / 内存`} meta={<span>阈值 80 / 90</span>} className="span-6">
                <LineChart
                  dates={dates}
                  height={200}
                  yMax={100}
                  marker={date}
                  onPick={setDate}
                  unit="%"
                  thresholds={[{ value: 80, label: "P3 80", color: "var(--st-medium)" }, { value: 90, label: "P2 90", color: "var(--st-critical)" }]}
                  series={[
                    { key: "cpu", label: "CPU", color: "var(--ink)", values: pts.map((p) => p.cpu) },
                    { key: "mem", label: "内存", color: "var(--signal)", values: pts.map((p) => p.memory) },
                  ]}
                />
              </Panel>
              {(d.resources?.memory?.slots?.length ?? 0) > 0 && (
                <Panel idx="03.D" title="分槽位内存" meta={<span>{d.resources?.memory?.raw_summary}</span>} className="span-12" flush>
                  <div className="tbl-wrap">
                    <table className="tbl compact">
                      <thead>
                        <tr>
                          <th>槽位</th>
                          <th style={{ width: "40%" }}>占用</th>
                          <th className="num">已用</th>
                          <th className="num">空闲</th>
                          <th className="num">总量</th>
                        </tr>
                      </thead>
                      <tbody>
                        {d.resources!.memory!.slots!.map((sl, i) => (
                          <tr key={i}>
                            <td className="mono">#{i}</td>
                            <td>
                              <span className="cellmeter wide">
                                <Meter value={sl.using_percent} tone={loadTone(sl.using_percent)} marks={[80, 90]} />
                                <span className="num">{pct(sl.using_percent, 1)}</span>
                              </span>
                            </td>
                            <td className="num">{kb(sl.used_kb)}</td>
                            <td className="num">{kb(sl.free_kb)}</td>
                            <td className="num">{kb(sl.total_kb)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Panel>
              )}
            </div>
          </Section>

          {/* 04 interfaces */}
          <Section k="if">
            <IfBlock d={d} />
            <Panel idx="04.C" title={`${days} 日接口 UP / DOWN`} meta={<span>COUNT</span>} style={{ marginTop: 14 }}>
              <LineChart
                dates={dates}
                height={170}
                marker={date}
                onPick={setDate}
                series={[
                  { key: "up", label: "UP", color: "var(--st-healthy)", values: pts.map((p) => p.if_up) },
                  { key: "down", label: "DOWN", color: "var(--ink-3)", values: pts.map((p) => p.if_down), dashed: true },
                ]}
              />
            </Panel>
          </Section>

          {/* 05 logs */}
          <Section k="log">
            <LogBlock d={d} />
            <Panel idx="05.D" title={`${days} 日告警 / 日志`} meta={<span>COUNT</span>} style={{ marginTop: 14 }}>
              <LineChart
                dates={dates}
                height={170}
                marker={date}
                onPick={setDate}
                series={[
                  { key: "a", label: "活跃告警", color: "var(--signal)", values: pts.map((p) => p.alarms_active) },
                  { key: "l", label: "24h 日志", color: "var(--ink)", values: pts.map((p) => p.logs_24h), dashed: true },
                ]}
              />
            </Panel>
          </Section>

          {/* 06 clock */}
          <Section k="clock">
            <Panel idx="06.A" title="设备时钟" meta={<span className="pill" data-s={d.clock?.ntp_synchronized === false ? "warning" : d.clock?.ntp_synchronized ? "healthy" : "no_data"}>{d.clock?.ntp_synchronized === false ? "NTP 未同步" : d.clock?.ntp_synchronized ? "NTP 已同步" : "NTP 未知"}</span>}>
              {d.clock ? (
                <div className="clockface">
                  <div>
                    <span className="label">DEVICE TIME</span>
                    <b className="num">{d.clock.device_time ?? "—"}</b>
                  </div>
                  <div>
                    <span className="label">TIMEZONE</span>
                    <b className="mono">{d.clock.timezone ?? "—"}</b>
                  </div>
                  <div className="grow">
                    <span className="label">NTP DETAIL</span>
                    <b className="mono" style={{ fontSize: 13 }}>{d.clock.ntp_detail ?? "—"}</b>
                  </div>
                  <div>
                    <span className="label">时钟可信</span>
                    <b>{c.clock_unreliable ? <ClockUnreliableTag /> : c.clock_unreliable === false ? "可信" : "—"}</b>
                  </div>
                  <Inputs inputs={d.clock.inputs} />
                </div>
              ) : (
                <Empty title="NO CLOCK DATA" />
              )}
            </Panel>
          </Section>

          {/* 07 stack */}
          <Section k="stack">
            <StackBlock d={d} />
          </Section>

          {/* 08 config */}
          <Section k="cfg">
            <div className="grid g-12">
              <Panel idx="08.A" title="当日备份" meta={<span>BACKUP</span>} className="span-5">
                <dl className="kv-list">
                  <dt>已采集</dt>
                  <dd>{d.config_backup?.collected ? "是" : "否"}</dd>
                  <dt>体积</dt>
                  <dd className="num">{bytes(d.config_backup?.bytes)}</dd>
                  <dt>对比</dt>
                  <dd>
                    <span className={c.backup.status === "changed" ? "signal" : ""}>{c.backup.label ?? "—"}</span>
                    {c.backup.previous_date && <span className="muted"> · 对比 {c.backup.previous_date}</span>}
                  </dd>
                  <dt>变更摘要</dt>
                  <dd>{c.backup.change_summary || "—"}</dd>
                </dl>
                <p className="muted" style={{ fontSize: 11.5, marginTop: 12 }}>
                  配置正文含敏感信息，驾驶舱不展示。按日查看变更与下载当日配置：
                  <Link to={`/deck/backups?date=${date}&month=${date.slice(0, 7)}`} className="signal">
                    05 配置备份 →
                  </Link>
                </p>
              </Panel>
              <Panel idx="08.B" title={`${days} 日配置体积`} meta={<span>BYTES · 跳变即变更</span>} className="span-7">
                <LineChart dates={dates} height={160} marker={date} onPick={setDate} unit=" B" series={[{ key: "b", label: "配置体积", color: "var(--ink)", values: pts.map((p) => p.backup_bytes) }]} />
              </Panel>
            </div>
          </Section>

          {/* 09 identity */}
          <Section k="id">
            <div className="grid g-12">
              <Panel idx="09.A" title="铭牌" meta={<span>IDENTITY PLATE</span>} className="span-7 plate">
                <dl className="kv-list">
                  <dt>主机名</dt>
                  <dd>{String(identity.hostname ?? c.hostname ?? "—")}</dd>
                  <dt>型号</dt>
                  <dd>{String(identity.model ?? "—")}</dd>
                  <dt>软件版本</dt>
                  <dd className="mono">{String(identity.software_version ?? "—")}</dd>
                  {["comware_version", "vrp_version", "conplat_version", "software_release"].map((k) =>
                    identity[k] ? (
                      <Frag key={k}>
                        <dt>{k.replace("_", " ")}</dt>
                        <dd className="mono">{String(identity[k])}</dd>
                      </Frag>
                    ) : null,
                  )}
                  <dt>运行时长</dt>
                  <dd>
                    {String(identity.uptime ?? "—")} <span className="muted">（{uptimeShort(c.uptime_minutes)}）</span>
                  </dd>
                  <dt>主序列号</dt>
                  <dd className="mono">{String(identity.serial_number ?? "—")}</dd>
                </dl>
              </Panel>
              <Panel idx="09.B" title="资产登记" meta={<span>INVENTORY</span>} className="span-5">
                <dl className="kv-list">
                  <dt>设备编号</dt>
                  <dd className="mono">{String(inv.id ?? c.device_id)}</dd>
                  <dt>管理地址</dt>
                  <dd className="mono">{String(inv.management_ip ?? "—")}</dd>
                  <dt>站点</dt>
                  <dd>{String(inv.site ?? "—")}</dd>
                  <dt>类型 / 角色</dt>
                  <dd>
                    {typeLabel(String(inv.device_type ?? ""))} / {roleLabel(String(inv.role ?? ""))}
                  </dd>
                  <dt>启用</dt>
                  <dd>{inv.enabled === false ? "否" : "是"}</dd>
                  <dt>最近核验</dt>
                  <dd className="mono">{String(inv.last_verified ?? "—")}</dd>
                  <dt>备注</dt>
                  <dd>{String(inv.notes || "—")}</dd>
                </dl>
              </Panel>
              <SerialPanel identity={identity} />
            </div>
          </Section>

          {/* 10 commands */}
          <Section k="cmd">
            <div className="grid g-2">
              <CommandTable name="BASIC" meta={d.commands.basic} />
              <CommandTable name="STANDARD" meta={d.commands.standard} />
            </div>
          </Section>
        </div>
      </div>
    </div>
  );
}

function Frag({ children }: { children: ReactNode }) {
  return <>{children}</>;
}

function Section({ k, children }: { k: (typeof SECTIONS)[number][0]; children: ReactNode }) {
  const meta = SECTIONS.find((s) => s[0] === k)!;
  return (
    <section id={`sec-${k}`} className="dev-sec">
      <div className="sec-hd">
        <span className="idx">[{meta[1]}]</span>
        <h2>{meta[2]}</h2>
        <span className="rule" />
      </div>
      {children}
    </section>
  );
}

function StatusStrip({ pts, current, onPick }: { pts: DeviceTrendPayload["points"]; current: string; onPick: (d: string) => void }) {
  const tip = useTip();
  if (!pts.length) return <div className="strip skeleton" style={{ height: 34 }} />;
  return (
    <div className="strip">
      <span className="label">状态带</span>
      <div className="strip-cells">
        {pts.map((p) => {
          const st = asStatus(p.status);
          return (
            <button
              key={p.date}
              data-s={st}
              className={p.date === current ? "cur" : ""}
              onClick={() => onPick(p.date)}
              onMouseMove={(e) =>
                tip.show(
                  e,
                  <div>
                    <div className="label">{p.date} {weekday(p.date)}</div>
                    <div className="row"><span>{STATUS_LABEL[st]}</span><b className="mono">{p.risk_level ?? ""}</b></div>
                    <div className="row"><span>CPU / MEM</span><b className="num">{pct(p.cpu)} / {pct(p.memory)}</b></div>
                    <div className="row"><span>告警</span><b className="num">{p.alarms_active ?? "—"}</b></div>
                  </div>,
                )
              }
              onMouseLeave={tip.hide}
            />
          );
        })}
      </div>
      <span className="mono muted" style={{ fontSize: 10.5 }}>
        {shortDate(pts[0].date)} → {shortDate(pts[pts.length - 1].date)}
      </span>
      {tip.node}
    </div>
  );
}

function ClockUnreliableTag() {
  return (
    <span
      tabIndex={0}
      role="note"
      className="ov-clk-tag"
      aria-label="时钟不可靠（NTP 未对齐，不采信设备本地时间）"
      title="时钟不可靠（NTP 未对齐，不采信设备本地时间）"
      data-tip="时钟不可靠（NTP 未对齐，不采信设备本地时间）"
    >
      时钟不可靠
    </span>
  );
}

function SerialPanel({ identity }: { identity: Record<string, unknown> }) {
  const serials = (identity.serial_numbers as string[] | undefined) ?? [];
  const esns = (identity.esns as string[] | undefined) ?? [];
  if (!serials.length && !esns.length) return null;
  return (
    <Panel idx="09.C" title="部件序列号" meta={<span>{serials.length + esns.length} 项</span>} className="span-12">
      <div className="serials">
        {serials.map((sn, i) => (
          <span key={`s${i}`} className="serial">
            <span className="label">SN {String(i + 1).padStart(2, "0")}</span>
            <span className="mono">{sn}</span>
          </span>
        ))}
        {esns.map((sn, i) => (
          <span key={`e${i}`} className="serial">
            <span className="label">ESN {String(i + 1).padStart(2, "0")}</span>
            <span className="mono">{sn}</span>
          </span>
        ))}
      </div>
    </Panel>
  );
}

function RiskBlock({ d }: { d: DevicePayload }) {
  const an = d.analysis;
  const { link } = useDeck();
  if (!an.present) return <Empty title="NO ANALYSIS" hint="该日无拂晓简报，驾驶舱不自行推算风险" />;
  const risks = an.risks ?? [];
  const tr = an.trend;
  return (
    <div className="grid g-12">
      <Panel idx="01.A" title="风险条目" meta={<span>{risks.length} 条 · 扣分 −{risks.reduce((a, r) => a + (r.deduction ?? 0), 0)}{typeof d.card.device_score === "number" ? ` · 设备分 ${d.card.device_score}` : ""}</span>} className="span-8" flush>
        {risks.length ? (
          <div className="riskcards">
            {risks.map((r, i) => (
              <RiskCard key={i} r={r} />
            ))}
          </div>
        ) : (
          <Empty title="NO RISK" hint="该设备当日无风险条目" />
        )}
      </Panel>
      <div className="span-4 col" style={{ gap: 14 }}>
        <Panel idx="01.B" title="处置建议" meta={<span>RECOMMEND</span>}>
          {an.recommendations?.length ? (
            <ol className="recs tight">
              {an.recommendations.map((r, i) => (
                <li key={i}>
                  <span className="mono">{String(i + 1).padStart(2, "0")}</span>
                  <span>{r.replace(/^[^：]+：/, "")}</span>
                </li>
              ))}
            </ol>
          ) : (
            <span className="muted">无</span>
          )}
        </Panel>
        <Panel idx="01.C" title="较前日" meta={<span>vs {tr?.previous_date ?? "—"}</span>}>
          {tr?.available ? (
            <div className="col" style={{ gap: 6 }}>
              {(["new", "continuing", "resolved"] as const).map((k) => (
                <div key={k} className="row" data-s={k}>
                  <i className="sq" />
                  <span style={{ width: 64 }}>{TREND_LABEL[k]}</span>
                  <b className="num">{tr[k].length}</b>
                  <span className="muted ellipsis grow" style={{ fontSize: 11.5 }}>
                    {tr[k].map((r) => `${codeLabel(r.code)}${r.port ? ` ${r.port}` : ""}`).join("、")}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <span className="muted">无前日基线</span>
          )}
        </Panel>
        {(an.parse_warnings?.length ?? 0) > 0 && (
          <Panel idx="01.D" title="解析提示" meta={<Link to={link("/deck/risks")}>台账 →</Link>}>
            <div className="col" style={{ gap: 6 }}>
              {an.parse_warnings!.map((w, i) => (
                <div key={i} className="note" data-s="parse_warning">
                  <span className="mono" style={{ fontSize: 11 }} title={w.code}>{codeLabel(w.code)}</span>
                  <span style={{ fontSize: 12 }}>{w.message}</span>
                </div>
              ))}
            </div>
          </Panel>
        )}
      </div>
    </div>
  );
}

function RiskCard({ r }: { r: RiskRow }) {
  return (
    <div className="riskcard" data-s={r.severity}>
      <div className="row" style={{ gap: 8 }}>
        <Sev level={r.severity} />
        <b>{codeLabel(r.code)}</b>
        {r.trend && <span className="pill" data-s={r.trend}>{r.trend_label ?? TREND_LABEL[r.trend]}</span>}
        {r.clock_unreliable && <ClockUnreliableTag />}
        <span className="grow" />
        {r.consecutive_days !== undefined && <span className="mono muted">{r.age_label ?? `${r.consecutive_days} 天`}</span>}
        {r.deduction !== undefined && <span className="mono">−{r.deduction}</span>}
      </div>
      <div className="riskcard-problem">{r.problem}</div>
      <dl className="kv-list">
        <dt>影响</dt>
        <dd>{r.impact ?? "—"}</dd>
        <dt>建议</dt>
        <dd>{r.recommendation ?? "—"}</dd>
      </dl>
      {(r.sample_full || r.sample) && <div className="term">{r.sample_full ?? r.sample}</div>}
    </div>
  );
}

function stateTone(state: string | null | undefined, online?: string | null): string {
  const s = String(state ?? "").toLowerCase();
  const o = String(online ?? "").toLowerCase();
  if (/fault|fail|abnormal|error/.test(s)) return "critical";
  if (o === "absent" || s === "absent" || s === "-" || s === "") return "no_data";
  if (/normal|supply|ok|good/.test(s) && !/not/.test(s)) return "healthy";
  return "not_run";
}

function EnvBlock({ d }: { d: DevicePayload }) {
  const env = d.environment;
  if (!env) return <Empty title="NO ENVIRONMENT DATA" />;
  const power = env.power?.items ?? [];
  const fans = env.fans?.items ?? [];
  const temps = env.temperature?.items ?? [];

  const powerFaultRisks = (d.analysis.risks ?? []).filter((r) => r.code === "env_power_fault");
  const powerFaultSev = [...powerFaultRisks].sort((x, y) => severityRank(x.severity) - severityRank(y.severity))[0]?.severity;
  const powerFaultColor = powerFaultSev ? SEV_COLOR[powerFaultSev.toUpperCase()] : undefined;

  const tempSummary = d.card.temperature;
  const tTone = tempTone(tempSummary);
  const tColor = tTone ? TEMP_TONE_VAR[tTone] : undefined;
  const headroomPct = typeof tempSummary?.headroom_ratio === "number" ? Math.round(tempSummary.headroom_ratio * 100) : null;
  const hasTemp = typeof tempSummary?.max_c === "number" || typeof env.temperature?.max_c === "number";
  const tempFallback = hasTemp ? "温度上限未标" : "—";
  const hottest = tempSummary?.hottest ?? null;

  return (
    <div className="col" style={{ gap: 14 }}>
      <div className="grid g-12">
        <Panel idx="02.A" title="电源模块" meta={<span>供电 {env.power?.supplying ?? d.card.power?.supplying ?? "—"} / 在位 {env.power?.present ?? d.card.power?.present ?? "—"} / 槽位 {env.power?.count ?? d.card.power?.count ?? "—"}</span>} className="span-6">
          {power.length ? (
            <div className="modules">
              {power.map((p, i) => {
                const isFaultRow = Boolean(powerFaultColor) && /fault|fail|abnormal/i.test(String(p.state ?? ""));
                return (
                  <div
                    key={i}
                    className="module module-neutral"
                    style={isFaultRow ? { borderTopColor: powerFaultColor } : undefined}
                  >
                    <span className="label">{p.chassis !== null && p.chassis !== undefined ? `CH${p.chassis} · ` : ""}{p.id}</span>
                    <b>{p.state ?? "—"}</b>
                    <span className="mono muted">
                      {p.online ?? ""} {p.mode && p.mode !== "-" ? `· ${p.mode}` : ""} {p.role ? `· ${p.role}` : ""}
                    </span>
                  </div>
                );
              })}
            </div>
          ) : (
            <Empty title="NO PSU ROWS" />
          )}
          <Inputs inputs={env.inputs ? { power: env.inputs.power ?? [] } : undefined} />
        </Panel>
        <Panel idx="02.B" title="风扇" meta={<span>在位 {env.fans?.present ?? "—"} · 槽位 {env.fans?.count ?? "—"}</span>} className="span-6">
          {fans.length ? (
            <div className="modules">
              {fans.map((f, i) => (
                <div key={i} className="module" data-s={stateTone(f.state, f.online)}>
                  <span className="label">{f.chassis !== null && f.chassis !== undefined ? `CH${f.chassis} · ` : ""}{f.id}</span>
                  <b>{f.state ?? "—"}</b>
                  <span className="mono muted">
                    {f.online ?? ""} {f.speed ? `· ${f.speed}` : ""} {f.mode ? `· ${f.mode}` : ""}
                  </span>
                  <span className={`fan ${stateTone(f.state, f.online) === "healthy" ? "spin" : ""}`} aria-hidden />
                </div>
              ))}
            </div>
          ) : (
            <Empty title="NO FAN ROWS" />
          )}
          <Inputs inputs={env.inputs ? { fans: env.inputs.fans ?? [] } : undefined} />
        </Panel>
      </div>
      <Panel
        idx="02.C"
        title="温度传感器"
        meta={
          <span>
            {env.temperature?.count ?? temps.length} 个 · 最高 {num(env.temperature?.max_c)}°C · 异常 {env.temperature?.abnormal ?? 0} ·{" "}
            {headroomPct !== null ? `热裕度 ${headroomPct}%` : tempFallback}
          </span>
        }
      >
        <div className="dev-temp-summary mono">
          <span>
            <span className="label">热裕度</span>{" "}
            {headroomPct !== null ? (
              <b style={tColor ? { color: tColor } : undefined}>{headroomPct}%</b>
            ) : hasTemp ? (
              <b>温度上限未标</b>
            ) : (
              <span className="muted">—</span>
            )}
          </span>
          <span>
            <span className="label">最热点</span>{" "}
            {hottest ? (
              <span>
                {hottest.chassis !== null && hottest.chassis !== undefined ? `CH${hottest.chassis} ` : ""}
                {hottest.slot !== null && hottest.slot !== undefined ? `槽 ${hottest.slot} · ` : ""}
                {hottest.sensor ?? "传感器"} · {num(hottest.current_c)}°C /{" "}
                {typeof hottest.upper_c === "number" ? `${num(hottest.upper_c)}°C` : "温度上限未标"}
              </span>
            ) : (
              <span className="muted">{tempFallback}</span>
            )}
          </span>
        </div>
        {temps.length ? <Thermals items={temps} /> : <Empty title="NO SENSOR ROWS" />}
        <Inputs inputs={env.inputs ? { temperature: env.inputs.temperature ?? [] } : undefined} />
      </Panel>
    </div>
  );
}

function Thermals({ items }: { items: TempItem[] }) {
  const tip = useTip();
  const max = Math.max(100, ...items.map((t) => t.upper_c ?? 0));
  return (
    <div className="thermals">
      {items.map((t, i) => {
        const cur = t.current_c ?? null;
        const ratio = cur !== null && t.upper_c ? cur / t.upper_c : 0;
        const tone = String(t.status ?? "").toLowerCase().match(/normal|ok/) || !t.status ? (ratio >= 0.85 ? "var(--st-warning)" : ratio >= 0.7 ? "var(--st-medium)" : "var(--ink)") : "var(--st-critical)";
        return (
          <div
            key={i}
            className="thermo"
            onMouseMove={(e) =>
              tip.show(
                e,
                <div>
                  <div className="label">
                    {t.chassis !== null && t.chassis !== undefined ? `CH${t.chassis} ` : ""}SLOT {String(t.slot ?? "—")}
                  </div>
                  <div>{t.sensor}</div>
                  <div className="row"><span>当前</span><b className="num">{num(cur)}°C</b></div>
                  <div className="row">
                    <span>下限 / 上限</span>
                    <b className="num">
                      {num(t.lower_c)} / {t.upper_c !== null && t.upper_c !== undefined ? `${num(t.upper_c)}°C` : "温度上限未标"}
                    </b>
                  </div>
                  <div className="row"><span>状态</span><b>{t.status ?? "—"}</b></div>
                </div>,
              )
            }
            onMouseLeave={tip.hide}
          >
            <div className="thermo-tube">
              {t.upper_c !== null && t.upper_c !== undefined && <span className="thermo-limit" style={{ bottom: `${(t.upper_c / max) * 100}%` }} />}
              <i style={{ height: `${((cur ?? 0) / max) * 100}%`, background: tone }} />
            </div>
            <span className="num thermo-v">{num(cur)}°</span>
            <span className="mono thermo-l ellipsis" title={t.sensor}>
              {String(t.slot ?? "")}
              {t.sensor ? `·${t.sensor}` : ""}
            </span>
          </div>
        );
      })}
      {tip.node}
    </div>
  );
}

function ifRest(name: string | undefined, line: string | undefined): string {
  // Show the collected brief line verbatim (vendors differ), minus the leading name.
  const text = (line ?? "").trim();
  return name && text.startsWith(name) ? text.slice(name.length).trim() : text;
}

function renderErrVal(v: number | null | undefined) {
  if (v === null || v === undefined) return <span className="muted">—（未上报）</span>;
  if (v === 0) return <span className="num">0</span>;
  return (
    <span className="ov-err" title="物理端口原始误码计数，仅作遥测提示，不定 P 级、不扣分">
      {num(v)}
    </span>
  );
}

function IfBlock({ d }: { d: DevicePayload }) {
  const [filter, setFilter] = useState("all");
  const t = d.interfaces?.totals;
  if (!d.interfaces || !t) return <Empty title="NO INTERFACE DATA" />;
  const sample = d.interfaces.sample.filter((r) => filter === "all" || r.state === filter);
  return (
    <div className="grid g-12">
      <Panel idx="04.A" title="接口概况" meta={<span>TOTAL {t.total}</span>} className="span-4">
        <div className="row" style={{ gap: 18, alignItems: "center" }}>
          <Ring
            size={130}
            segments={[
              { key: "up", label: "UP", value: t.up ?? 0, color: "var(--st-healthy)" },
              { key: "down", label: "DOWN", value: t.down ?? 0, color: "var(--ink-3)" },
              { key: "adm", label: "ADMIN DOWN", value: t.admin_down ?? 0, color: "var(--ink-4)" },
              { key: "oth", label: "OTHER", value: t.other ?? 0, color: "var(--st-parse)" },
            ]}
            center={
              <div>
                <b className="num" style={{ fontSize: 22 }}>{t.up}</b>
                <div className="label">UP / {t.total}</div>
              </div>
            }
          />
          <dl className="kv-list" style={{ gridTemplateColumns: "max-content 1fr" }}>
            <dt>UP</dt>
            <dd className="num">{t.up}</dd>
            <dt>DOWN</dt>
            <dd className="num">{t.down}</dd>
            <dt>ADMIN</dt>
            <dd className="num">{t.admin_down}</dd>
            <dt>OTHER</dt>
            <dd className="num">{t.other}</dd>
            <dt>IN ERR</dt>
            <dd>{renderErrVal(t.error_in_sum)}</dd>
            <dt>OUT ERR</dt>
            <dd>{renderErrVal(t.error_out_sum)}</dd>
          </dl>
        </div>
        <div className="dev-if-note muted">
          端口误码为原始物理计数，仅作遥测提示，不定 P 级、不扣分
        </div>
      </Panel>
      <Panel
        idx="04.B"
        title="接口样本"
        meta={
          <Seg<string>
            options={[
              { key: "all", label: `全部 ${d.interfaces.sample.length}` },
              { key: "up", label: "UP" },
              { key: "down", label: "DOWN" },
              { key: "admin_down", label: "ADM" },
            ]}
            value={filter}
            onChange={setFilter}
          />
        }
        className="span-8"
        flush
      >
        <div className="tbl-wrap" style={{ maxHeight: 340 }}>
          <table className="tbl compact">
            <thead>
              <tr>
                <th>接口</th>
                <th>状态</th>
                <th>采集行（状态 / 地址 / 描述，原样）</th>
              </tr>
            </thead>
            <tbody>
              {sample.map((r, i) => (
                <tr key={i}>
                  <td className="mono">{r.name}</td>
                  <td>
                    <span className="pill" data-s={r.state === "up" ? "healthy" : r.state === "down" ? "not_run" : "no_data"}>
                      {String(r.state ?? "—").toUpperCase()}
                    </span>
                  </td>
                  <td className="mono muted" style={{ fontSize: 11 }}>
                    {ifRest(r.name, r.line)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="label" style={{ padding: "6px 14px", borderTop: "1px solid var(--line)" }}>
          采集端每台最多保留 50 行样本；总数以左侧统计为准
        </div>
      </Panel>
    </div>
  );
}

const LOG_SEV = /\/(\d)\//;

function LogBlock({ d }: { d: DevicePayload }) {
  const al = d.alarms;
  const [q, setQ] = useState("");
  if (!al) return <Empty title="NO ALARM DATA" />;
  const events = al.events.filter((e) => !q || e.toLowerCase().includes(q.toLowerCase()));
  const lines = d.analysis.alarm_lines ?? [];
  const hasParseWarn = Boolean(d.card.parse_warning || (d.analysis.parse_warnings?.length ?? 0) > 0);
  const alarmUnconfirmed =
    al.outcome === "unevaluated" ||
    (hasParseWarn && (al.active_count === null || al.active_count === undefined));
  const countText = al.active_count === null || al.active_count === undefined ? "未评估" : `${al.active_count} 条`;

  return (
    <div className="grid g-12">
      <Panel
        idx="05.A"
        title="活跃告警"
        meta={
          <span className="row" style={{ gap: 6 }}>
            {alarmUnconfirmed && <span className="pill" data-s="parse_warning">未评估 / 待核</span>}
            <span>
              {countText} · 最高 {al.max_severity ?? "—"}
              {al.outcome ? ` · ${al.outcome}` : ""}
            </span>
          </span>
        }
        className="span-6"
        flush
      >
        {alarmUnconfirmed && (
          <div className="note" data-s="parse_warning" style={{ margin: 12 }}>
            <b>未评估 / 待核</b>
            <span>告警命令未取得有效告警表或存在解析异常导致活跃告警数缺失（原因见解析提示），活跃告警状态未评估，不得当作正常。</span>
          </div>
        )}
        {al.active_sample.length ? (
          <div className="term" style={{ maxHeight: 260 }}>
            {al.active_sample.map((l, i) => (
              <div key={i}>{l}</div>
            ))}
          </div>
        ) : alarmUnconfirmed ? (
          <Empty title="未评估 / 待核" hint="活跃告警状态未确认，不得视为正常" />
        ) : (
          <Empty title="NO ACTIVE ALARM" />
        )}
        <div className="alarm-stats">
          <span>TRAP <b className="num">{al.trap_count ?? "—"}</b></span>
          <span>LOG <b className="num">{al.log_count ?? "—"}</b></span>
          <span>RECENT <b className="num">{al.recent_log_count ?? "—"}</b></span>
          <span>24H <b className="num">{al.recent_log_last_24h_count ?? "—"}</b></span>
          <span>FILTER <b className="mono">{al.time_filter ?? "—"}</b></span>
        </div>
      </Panel>
      <Panel idx="05.B" title="拂晓简报告警判读" meta={<span>{lines.length} 条 alarm_lines</span>} className="span-6" flush>
        {lines.length ? (
          <div className="col" style={{ gap: 0, maxHeight: 340, overflow: "auto" }}>
            {lines.map((r, i) => (
              <div key={i} className="alarm-line">
                <Sev level={r.severity} />
                <div className="grow" style={{ minWidth: 0 }}>
                  <b>{codeLabel(r.code)}</b> <span className="mono muted">{r.native_level}</span>
                  <div className="mono" style={{ fontSize: 11, wordBreak: "break-all", color: "var(--ink-2)" }}>{r.sample_full ?? r.sample}</div>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <Empty title="NONE" hint="拂晓简报未从该设备判读出告警行" />
        )}
      </Panel>
      <Panel
        idx="05.C"
        title="近期日志"
        meta={
          <span className="row" style={{ gap: 8 }}>
            {d.card.clock_unreliable && <ClockUnreliableTag />}
            <input className="field" style={{ height: 24, width: 200 }} placeholder="过滤日志…" value={q} onChange={(e) => setQ(e.target.value)} />
          </span>
        }
        className="span-12"
        flush
      >
        {events.length ? (
          <div style={{ maxHeight: 380, overflow: "auto" }}>
            {events.map((e, i) => {
              const sev = LOG_SEV.exec(e)?.[1];
              return (
                <div key={i} className="logline" data-lv={sev}>
                  <span className="t">{String(i + 1).padStart(2, "0")}</span>
                  {sev && <span className={`lv lv-${sev}`}>L{sev}</span>}
                  {e}
                </div>
              );
            })}
          </div>
        ) : (
          <Empty title="NO LOG EVENTS" />
        )}
        <div className="label" style={{ padding: "6px 14px", borderTop: "1px solid var(--line)" }}>
          显示 {events.length} / {al.events.length} 条 · 采集账号自身的登录与命令记录也会出现在日志中
        </div>
      </Panel>
    </div>
  );
}

function StackBlock({ d }: { d: DevicePayload }) {
  const st = d.stack;
  const members = st?.members ?? [];
  if (!st || (!st.stack_type && !members.length)) {
    return (
      <Panel idx="07.A" title="堆叠 / 高可用" meta={<span>STANDALONE</span>}>
        <Empty title="单机" hint="未发现堆叠、CSS、IRF 或 HA 成员" />
      </Panel>
    );
  }
  const keys = [...new Set(members.flatMap((m) => Object.keys(m)))];
  return (
    <Panel idx="07.A" title={`${String(st.stack_type ?? "").toUpperCase()} 成员`} meta={<span>来源 {st.raw_source ?? "—"} · {members.length} 成员</span>}>
      <div className="members">
        {members.map((m, i) => (
          <div key={i} className="member" data-role={String(m.role ?? "").toLowerCase()}>
            <span className="label">MEMBER {String(i + 1).padStart(2, "0")}</span>
            <b>{String(m.role ?? "—")}</b>
            <dl className="kv-list">
              {keys
                .filter((k) => k !== "role")
                .map((k) => (
                  <Frag key={k}>
                    <dt>{k}</dt>
                    <dd className="mono">{m[k] === null || m[k] === undefined ? "—" : String(m[k])}</dd>
                  </Frag>
                ))}
            </dl>
          </div>
        ))}
      </div>
    </Panel>
  );
}

function CommandTable({ name, meta }: { name: string; meta: MetaDetail | null }) {
  if (!meta) {
    return (
      <Panel idx={name} title={`${name} 命令`} meta={<span>无 meta</span>}>
        <Empty title="NOT COLLECTED" />
      </Panel>
    );
  }
  const ok = meta.commands.filter((c) => c.ok).length;
  return (
    <Panel
      idx={name}
      title={`${name} 命令表`}
      meta={
        <span>
          {meta.started_at?.slice(11)} → {meta.finished_at?.slice(11)} · {ok}/{meta.commands.length} OK
        </span>
      }
      flush
    >
      <div className="tbl-wrap">
        <table className="tbl compact">
          <thead>
            <tr>
              <th>分区</th>
              <th>命令</th>
              <th>结果</th>
              <th className="num">字节</th>
            </tr>
          </thead>
          <tbody>
            {meta.commands.map((c, i) => (
              <tr key={i}>
                <td className="mono">{c.name}{c.required ? <b className="signal"> *</b> : null}</td>
                <td>
                  <span className="mono" style={{ fontSize: 11.5 }}>{c.command}</span>
                  {c.error && <span className="sub mono" style={{ color: "var(--st-medium)" }}>{c.error}</span>}
                </td>
                <td>
                  <span className="pill" data-s={c.ok ? "ok" : "parse_warning"}>{c.ok ? "OK" : "FAIL"}</span>
                </td>
                <td className="num">{bytes(c.bytes)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {meta.error && <div className="note" data-s="critical" style={{ margin: 10 }}>{meta.error}</div>}
    </Panel>
  );
}

function Inputs({ inputs }: { inputs?: Record<string, string[]> }) {
  if (!inputs) return null;
  const entries = Object.entries(inputs).filter(([, v]) => v && v.length);
  if (!entries.length) return null;
  return (
    <div className="inputs">
      <span className="label">数据来源</span>
      {entries.map(([k, v]) => (
        <span key={k} className="chip">
          {k} ← {v.join(" + ")}
        </span>
      ))}
    </div>
  );
}
