import { useEffect, useMemo, useRef, useState } from "react";
import { api, useResource } from "../api/client";
import type { FleetPayload } from "../api/types";
import { YexunMark } from "../components/YexunMark";
import { MODULES, Shell } from "../components/Shell";
import { PageHead } from "../components/ui";
import {
  BAND_Y,
  COLS,
  COLUMN_HEADS,
  EDGES,
  NODES,
  NODE_H,
  NODE_W,
  PHASES,
  VIEW_H,
  VIEW_W,
  type ArchEdge,
  type ArchNode,
  pathD,
  pointAt,
  segLengths,
} from "../lib/archmap";
import { nightlyChain } from "../lib/chain";
import { type FleetTotals, fleetTotals, riskDeviceCount } from "../lib/fleet";
import { bytes, duration, num, timeOf } from "../lib/format";
import { DAY_RISK_LABEL } from "../lib/status";
import { useDeck } from "../state";

const STEP_MS = 2800;

function reducedMotion(): boolean {
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

export default function Architecture() {
  const deck = useDeck();
  const fleet = useResource<FleetPayload>(api.fleet(deck.date));
  const [phase, setPhase] = useState(0);
  const [playing, setPlaying] = useState(() => !reducedMotion());
  const [hover, setHover] = useState<string | null>(null);
  const [picked, setPicked] = useState<string>("collect");

  useEffect(() => {
    if (!playing) return;
    const t = window.setInterval(() => setPhase((p) => (p + 1) % PHASES.length), STEP_MS);
    return () => window.clearInterval(t);
  }, [playing]);

  const totals = useMemo(() => (fleet.data ? fleetTotals(fleet.data) : null), [fleet.data]);
  const current = PHASES[phase];
  const focus = hover ?? picked;
  const node = NODES.find((n) => n.id === focus) ?? NODES[0];

  return (
    <Shell crumbs={[{ label: "系统架构" }]}>
      <div className="page arch-page">
        <PageHead code={`06 / ARCHITECTURE · ${NODES.length} COMPONENTS · ${EDGES.length} PATHS`} title="系统架构">
          <span className="arch-principle">READ-ONLY</span>
          <span className="arch-principle">OFFLINE</span>
          <span className="arch-principle">NO MODEL AT RUNTIME</span>
        </PageHead>

        <section className="arch-deck">
          <div className="arch-phasebar">
            <div className="arch-clock">
              <span className="label">PIPELINE CLOCK</span>
              <b key={phase} className="arch-clock-v">{current.at}</b>
              <span className="arch-clock-n">
                <i className="mono">{current.en}</i> {current.name}
              </span>
            </div>
            <ol className="arch-phases">
              {PHASES.map((p, i) => (
                <li key={`${p.en}`}>
                  <button
                    className={i === phase ? "on" : i < phase ? "past" : ""}
                    onClick={() => {
                      setPhase(i);
                      setPlaying(false);
                    }}
                  >
                    <span className="num">{p.at}</span>
                    <span className="mono">{p.en}</span>
                    {i === phase && playing && <i key={phase} className="arch-phase-fill" style={{ animationDuration: `${STEP_MS}ms` }} />}
                  </button>
                </li>
              ))}
            </ol>
            <button className="btn arch-play" onClick={() => setPlaying((v) => !v)} aria-label={playing ? "暂停" : "播放"}>
              {playing ? "❚❚ PAUSE" : "▶ PLAY"}
            </button>
          </div>

          <div className="arch-scroll-hint" aria-hidden>
            <span>← SWIPE</span>
            <span>点选组件查看详情</span>
          </div>
          <div className="arch-scroll">
            <ArchMap phaseKey={current.key} hover={hover} picked={picked} onHover={setHover} onPick={setPicked} />
          </div>

          <NodeDetail node={node} fleet={fleet.data} totals={totals} />
        </section>
      </div>
    </Shell>
  );
}

/* ------------------------------------------------------------------ map */

interface Particle {
  edge: ArchEdge;
  lens: number[];
  total: number;
  offset: number;
  reverse: boolean;
}

function ArchMap({
  phaseKey,
  hover,
  picked,
  onHover,
  onPick,
}: {
  phaseKey: string;
  hover: string | null;
  picked: string;
  onHover: (id: string | null) => void;
  onPick: (id: string) => void;
}) {
  const focus = hover;
  const touching = useMemo(() => {
    if (!focus) return null;
    const ids = new Set<string>([focus]);
    EDGES.forEach((e) => {
      if (e.from === focus) ids.add(e.to);
      if (e.to === focus) ids.add(e.from);
    });
    return ids;
  }, [focus]);

  const activeEdges = useMemo(() => {
    const set = new Set<string>();
    EDGES.forEach((e) => {
      const lit = focus ? e.from === focus || e.to === focus : e.phases.includes(phaseKey as never);
      if (lit && e.kind !== "standby") set.add(e.id);
    });
    return set;
  }, [phaseKey, focus]);

  const particles = useMemo<Particle[]>(
    () =>
      EDGES.flatMap((edge) => {
        if (edge.kind === "standby") return [];
        const { lens, total } = segLengths(edge.pts);
        const n = edge.kind === "data" ? Math.max(1, Math.round(total / 110)) : 1;
        const list: Particle[] = [];
        for (let i = 0; i < n; i++) list.push({ edge, lens, total, offset: i / n, reverse: false });
        if (edge.both) for (let i = 0; i < n; i++) list.push({ edge, lens, total, offset: (i + 0.5) / n, reverse: true });
        return list;
      }),
    [],
  );

  const dots = useRef<(SVGGElement | null)[]>([]);
  const lit = useRef(activeEdges);
  lit.current = activeEdges;

  // One rAF loop moves every packet by writing transforms directly: no React render
  // per frame, so it runs at the display refresh rate (60 / 120 / 144 Hz).
  useEffect(() => {
    if (reducedMotion()) return;
    let raf = 0;
    const speed = 150; // viewBox units per second
    const loop = (now: number) => {
      const s = now / 1000;
      for (let i = 0; i < particles.length; i++) {
        const el = dots.current[i];
        if (!el) continue;
        const p = particles[i];
        if (!lit.current.has(p.edge.id)) {
          if (el.style.opacity !== "0") el.style.opacity = "0";
          continue;
        }
        let t = ((s * speed) / p.total + p.offset) % 1;
        if (p.reverse) t = 1 - t;
        const [x, y] = pointAt(p.edge.pts, p.lens, p.total, t);
        const edgeFade = Math.min(1, t * 8, (1 - t) * 8);
        el.setAttribute("transform", `translate(${x.toFixed(1)} ${y.toFixed(1)})`);
        el.style.opacity = edgeFade.toFixed(2);
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [particles]);

  const phaseNodes = new Set(NODES.filter((n) => n.phases.includes(phaseKey as never)).map((n) => n.id));

  return (
    <svg className="arch-map" viewBox={`0 0 ${VIEW_W} ${VIEW_H}`} role="img" aria-label="夜巡 系统架构图" onMouseLeave={() => onHover(null)}>
      <defs>
        <pattern id="arch-grid" width="24" height="24" patternUnits="userSpaceOnUse">
          <path d="M24 0H0V24" fill="none" stroke="var(--grid)" strokeWidth="1" />
        </pattern>
        <linearGradient id="arch-sweep" x1="0" x2="1">
          <stop offset="0" stopColor="var(--signal)" stopOpacity="0" />
          <stop offset="0.85" stopColor="var(--signal)" stopOpacity="0.07" />
          <stop offset="1" stopColor="var(--signal)" stopOpacity="0.14" />
        </linearGradient>
        <marker id="arch-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0 0.5L7 4L0 7.5" fill="none" stroke="context-stroke" strokeWidth="1.3" />
        </marker>
      </defs>

      <rect width={VIEW_W} height={VIEW_H} fill="url(#arch-grid)" />
      <rect className="arch-sweep" x={-160} y={0} width={160} height={VIEW_H} fill="url(#arch-sweep)" />

      {/* column heads */}
      {COLUMN_HEADS.map((h, i) => (
        <g key={h.en} transform={`translate(${COLS[i]} 30)`} className="arch-col">
          <text className="arch-col-no" x={0} y={0}>
            {String(i).padStart(2, "0")}
          </text>
          <text className="arch-col-en" x={24} y={0}>
            {h.en}
          </text>
          <text className="arch-col-name" x={NODE_W} y={0} textAnchor="end">
            {h.name}
          </text>
          <line x1={0} x2={NODE_W} y1={10} y2={10} />
        </g>
      ))}

      {/* cloud demo band */}
      <g className="arch-band">
        <rect x={16} y={BAND_Y - 50} width={VIEW_W - 32} height={VIEW_H - BAND_Y + 38} />
        <text className="arch-band-k" x={32} y={BAND_Y - 24}>
          CLOUD DEMO · 脱敏演示链路
        </text>
        <g transform={`translate(32 ${BAND_Y + 6})`}>
          {["不采集", "不连现场", "门禁码访问", "只放行 GET"].map((t, i) => (
            <g key={t} transform={`translate(${(i % 2) * 112} ${Math.floor(i / 2) * 30})`}>
              <rect className="arch-chip" width={102} height={22} />
              <rect x={8} y={8} width={6} height={6} fill="var(--signal)" />
              <text className="arch-chip-t" x={22} y={15}>
                {t}
              </text>
            </g>
          ))}
        </g>
      </g>

      {/* legend */}
      <g className="arch-legend" transform={`translate(${COLS[0]} 404)`}>
        <text className="arch-legend-k" x={0} y={8}>
          LEGEND
        </text>
        {(
          [
            ["data", "数据流"],
            ["control", "调度 / 触发"],
            ["lookup", "查表"],
            ["mirror", "同一代码部署"],
            ["standby", "待命 · 未启用"],
          ] as const
        ).map(([k, l], i) => (
          <g key={k} transform={`translate(0 ${22 + i * 14})`}>
            <line className={`arch-edge-base k-${k}`} x1={0} x2={28} y1={0} y2={0} />
            <text className="arch-legend-t" x={38} y={3.5}>
              {l}
            </text>
          </g>
        ))}
      </g>

      {/* edges */}
      {EDGES.map((e) => {
        const on = activeEdges.has(e.id);
        const dim = touching ? !(touching.has(e.from) && touching.has(e.to)) : false;
        return (
          <g key={e.id} className={`arch-edge k-${e.kind}`} data-on={on || undefined} data-dim={dim || undefined}>
            <path className={`arch-edge-base k-${e.kind}`} d={pathD(e.pts)} markerEnd="url(#arch-arrow)" markerStart={e.both ? "url(#arch-arrow)" : undefined} />
            <path className="arch-edge-flow" d={pathD(e.pts)} />
            {e.label && <EdgeLabel edge={e} />}
          </g>
        );
      })}

      {/* nodes */}
      {NODES.map((n) => (
        <NodeBox
          key={n.id}
          n={n}
          active={phaseNodes.has(n.id)}
          picked={picked === n.id}
          dim={touching ? !touching.has(n.id) : false}
          onHover={onHover}
          onPick={onPick}
        />
      ))}

      {/* packets */}
      <g className="arch-packets" aria-hidden>
        {particles.map((p, i) => (
          <g
            key={`${p.edge.id}-${i}`}
            ref={(el) => {
              dots.current[i] = el;
            }}
            style={{ opacity: 0 }}
          >
            <rect x={-6} y={-6} width={12} height={12} className="arch-packet-halo" />
            <rect x={-2.75} y={-2.75} width={5.5} height={5.5} className={`arch-packet k-${p.edge.kind}`} />
          </g>
        ))}
      </g>
    </svg>
  );
}

function EdgeLabel({ edge }: { edge: ArchEdge }) {
  const { lens } = segLengths(edge.pts);
  let best = 0;
  lens.forEach((l, i) => {
    if (l > lens[best]) best = i;
  });
  const [x1, y1] = edge.pts[best];
  const [x2, y2] = edge.pts[best + 1];
  const x = (x1 + x2) / 2;
  const y = (y1 + y2) / 2;
  const w = edge.label!.length * 6.4 + 12;
  const vertical = x1 === x2;
  return (
    <g className="arch-edge-label" transform={`translate(${vertical ? (x + w + 8 > VIEW_W ? x - w - 6 : x + 6) : x - w / 2} ${y - 8})`}>
      <rect width={w} height={16} />
      <text x={6} y={11.5}>
        {edge.label}
      </text>
    </g>
  );
}

function NodeBox({
  n,
  active,
  picked,
  dim,
  onHover,
  onPick,
}: {
  n: ArchNode;
  active: boolean;
  picked: boolean;
  dim: boolean;
  onHover: (id: string | null) => void;
  onPick: (id: string) => void;
}) {
  return (
    <g
      className="arch-node"
      transform={`translate(${n.x} ${n.y})`}
      data-active={active || undefined}
      data-picked={picked || undefined}
      data-dim={dim || undefined}
      data-standby={n.standby || undefined}
      tabIndex={0}
      role="button"
      aria-label={`${n.title} · ${n.sub}`}
      onMouseEnter={() => onHover(n.id)}
      onFocus={() => onHover(n.id)}
      onBlur={() => onHover(null)}
      onClick={() => onPick(n.id)}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onPick(n.id);
        }
      }}
    >
      <rect className="an-glow" x={-5} y={-5} width={NODE_W + 10} height={NODE_H + 10} />
      <rect className="an-box" width={NODE_W} height={NODE_H} />
      <rect className="an-tick" x={0} y={12} width={3} height={16} />
      <path className="an-crop" d={`M0 7V0H7M${NODE_W - 7} ${NODE_H}H${NODE_W}V${NODE_H - 7}`} />
      <text className="an-no" x={NODE_W - 10} y={17} textAnchor="end">
        {n.no}
      </text>
      <text className="an-title" x={14} y={26}>
        {n.title}
      </text>
      <text className="an-sub" x={14} y={47}>
        {n.sub}
      </text>
      {n.standby && (
        <text className="an-standby" x={NODE_W - 10} y={47} textAnchor="end">
          ◌
        </text>
      )}
    </g>
  );
}

/* --------------------------------------------------------------- detail */

function NodeDetail({ node, fleet, totals }: { node: ArchNode; fleet: FleetPayload | null; totals: FleetTotals | null }) {
  const deck = useDeck();
  const facts = nodeFacts(node.id, fleet, totals, deck);
  const flowsIn = EDGES.filter((e) => e.to === node.id).map((e) => NODES.find((n) => n.id === e.from)?.title ?? e.from);
  const flowsOut = EDGES.filter((e) => e.from === node.id).map((e) => NODES.find((n) => n.id === e.to)?.title ?? e.to);
  return (
    <div className="arch-detail" key={node.id}>
      <div className="ad-id">
        <YexunMark size={58} />
        <div>
          <span className="mono ad-no">
            {node.no}
            {node.standby ? " · STANDBY" : ""}
          </span>
          <h3>{node.title}</h3>
          <span className="mono ad-src">{node.src}</span>
        </div>
      </div>
      <div className="ad-role">
        <p>{node.role}</p>
        <div className="ad-flow mono">
          <span>IN</span>
          <b>{flowsIn.length ? flowsIn.join(" · ") : "—"}</b>
          <span>OUT</span>
          <b>{flowsOut.length ? flowsOut.join(" · ") : "—"}</b>
        </div>
      </div>
      <dl className="ad-facts">
        {facts.map(([k, v]) => (
          <div key={k}>
            <dt className="label">{k}</dt>
            <dd className="num">{v}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

type Deck = ReturnType<typeof useDeck>;

/** Live readouts for the selected component, all from the selected day's files. */
function nodeFacts(id: string, fleet: FleetPayload | null, t: FleetTotals | null, deck: Deck): [string, string][] {
  const a = fleet?.analysis;
  const dash = "—";
  const reportDays = deck.days.filter((d) => d.has_analysis).length;
  const chain = nightlyChain(fleet, deck.dayRow);
  const profileCmds = (k: "basic" | "standard") =>
    fleet ? num(fleet.devices.reduce((s, d) => s + (d.collect[k]?.commands_total ?? 0), 0)) : dash;
  switch (id) {
    case "devices":
      return [
        ["设备", t ? `${t.devices}` : dash],
        ["厂商", t ? `${t.vendors.length}` : dash],
        ["接口", t ? num(t.ifTotal) : dash],
      ];
    case "inventory":
      return [
        ["登记", `${fleet?.day.counts.inventory_total ?? dash}`],
        ["已巡检", `${fleet?.day.counts.inspected ?? dash}`],
        ["角色", t ? `${t.roles.length}` : dash],
      ];
    case "scheduler":
      return [
        ["阶段", "4"],
        ["已完成", `${chain.filter((c) => c.done).length}/4`],
        ["首段", chain[0].actual ?? chain[0].at],
      ];
    case "lock":
      return [
        ["冲突", "EXIT 3"],
        ["策略", "SKIP"],
        ["共享", "4 WRAPPERS"],
      ];
    case "recovery":
      return [
        ["状态", "未注册"],
        ["配置", "approved: false"],
      ];
    case "ssh":
      return [
        ["命令", t ? num(t.cmdTotal) : dash],
        ["成功", t ? num(t.cmdOk) : dash],
        ["原始输出", t ? bytes(t.rawBytes) : dash],
      ];
    case "collect": {
      const b = fleet?.runs.basic;
      const s = fleet?.runs.standard;
      return [
        ["BASIC", b ? `${b.succeeded_count}/${b.eligible_count} · ${duration(b.duration_s)}` : dash],
        ["STANDARD", s ? `${s.succeeded_count}/${s.eligible_count} · ${duration(s.duration_s)}` : dash],
      ];
    }
    case "vendors":
      return t ? t.vendors.map(([v, n]) => [v, `${n} 台`] as [string, string]) : [["厂商", dash]];
    case "profiles":
      return [
        ["BASIC 命令", profileCmds("basic")],
        ["STANDARD 命令", profileCmds("standard")],
      ];
    case "parsers":
      return [
        ["接口", t ? num(t.ifTotal) : dash],
        ["温度", t ? `${t.sensors}` : dash],
        ["电源 / 风扇", t ? `${t.psuCount} / ${t.fanCount}` : dash],
        ["待确认", `${a?.counts?.parse_warning_devices ?? 0}`],
      ];
    case "storage":
      return [
        ["原始输出", t ? bytes(t.rawBytes) : dash],
        ["配置备份", t ? bytes(t.backupBytes) : dash],
        ["日期目录", `${deck.days.filter((d) => d.data_present).length}`],
      ];
    case "report":
      return [
        ["生成", a ? timeOf(a.generated_at) : dash],
        ["风险", `${a?.risks?.length ?? dash}`],
        ["建议", `${a?.recommendations?.length ?? dash}`],
      ];
    case "analysis": {
      const riskDevs = fleet ? riskDeviceCount(fleet) : null;
      return [
        ["健康设备率", typeof a?.healthy_rate === "number" ? `${a.healthy_rate}%` : dash],
        ["等级", a?.risk_level ? DAY_RISK_LABEL[a.risk_level] ?? a.risk_level : dash],
        ["风险设备", riskDevs !== null ? `${riskDevs}` : dash],
      ];
    }
    case "registration":
      return [["今日", deck.dayRow?.has_registration_xlsx ? "已生成" : deck.dayRow?.withheld_exports?.includes("registration.xlsx") ? "演示不发布" : "未生成"]];
    case "index":
      return [
        ["拂晓简报天数", `${reportDays}`],
        ["最早", deck.days.length ? deck.days[deck.days.length - 1].date.slice(5) : dash],
        ["最新", deck.latest?.slice(5) ?? dash],
      ];
    case "api":
      return [
        ["绑定", "127.0.0.1"],
        ["方法", "GET"],
        ["数据", deck.dataset.mode === "demo" ? "DEMO" : "LOCAL"],
      ];
    case "spa":
      return [
        ["模块", String(MODULES.length)],
        ["运行时", "NO NODE"],
      ];
    case "demo":
      return [
        ["模式", deck.dataset.mode === "demo" ? "SANITIZED" : "本机 · 未启用"],
        ["截至", deck.dataset.last_day ?? dash],
      ];
    case "gate":
      return [
        ["锁定", "2 次 / 24H"],
        ["会话", "8H HMAC"],
      ];
    case "cloud":
      return [
        ["设备", `${deck.dataset.device_count ?? dash}`],
        ["采集", "NONE"],
      ];
    default:
      return [];
  }
}

