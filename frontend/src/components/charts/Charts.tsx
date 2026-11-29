import { Fragment, ReactNode, useMemo, useState } from "react";
import { niceMax, useSize, useTip } from "./hooks";
import { shortDate } from "../../lib/format";

function tick(v: number): string {
  const a = Math.abs(v);
  if (a >= 1_000_000) return `${Math.round(v / 100_000) / 10}M`;
  if (a >= 10_000) return `${Math.round(v / 1000)}k`;
  return String(Math.round(v * 10) / 10);
}

/* ----------------------------------------------------------------- spark */

export function Sparkline({
  values,
  height = 28,
  color = "var(--ink)",
  fill = true,
  max,
  min = 0,
}: {
  values: (number | null)[];
  height?: number;
  color?: string;
  fill?: boolean;
  max?: number;
  min?: number;
}) {
  const w = 100;
  const nums = values.filter((v): v is number => v !== null);
  if (nums.length === 0) {
    return <svg className="spark" viewBox={`0 0 ${w} ${height}`} preserveAspectRatio="none" height={height} width="100%" />;
  }
  const hi = max ?? Math.max(...nums, min + 1);
  const span = hi - min || 1;
  const step = values.length > 1 ? w / (values.length - 1) : w;
  const pts: [number, number][] = [];
  const segments: string[] = [];
  let cur = "";
  values.forEach((v, i) => {
    if (v === null) {
      if (cur) segments.push(cur);
      cur = "";
      return;
    }
    const x = i * step;
    const y = height - 2 - ((v - min) / span) * (height - 4);
    pts.push([x, y]);
    cur += `${cur ? "L" : "M"}${x.toFixed(2)},${y.toFixed(2)}`;
  });
  if (cur) segments.push(cur);
  const last = pts[pts.length - 1];
  const area =
    fill && pts.length > 1
      ? `M${pts[0][0]},${height} ` + pts.map(([x, y]) => `L${x},${y}`).join(" ") + ` L${last[0]},${height} Z`
      : "";
  return (
    <svg viewBox={`0 0 ${w} ${height}`} preserveAspectRatio="none" height={height} width="100%" style={{ display: "block", overflow: "visible" }}>
      {area && <path d={area} fill={color} opacity={0.08} />}
      {segments.map((d, i) => (
        <path key={i} d={d} fill="none" stroke={color} strokeWidth={1.25} vectorEffect="non-scaling-stroke" />
      ))}
      {last && <circle cx={last[0]} cy={last[1]} r={1.8} fill={color} vectorEffect="non-scaling-stroke" />}
    </svg>
  );
}

/* ----------------------------------------------------------------- gauge */

export function Gauge({
  value,
  max = 100,
  label,
  sub,
  unit,
  tone = "var(--ink)",
  size = 220,
}: {
  value: number | null | undefined;
  max?: number;
  label: string;
  sub?: ReactNode;
  unit?: string;
  tone?: string;
  size?: number;
}) {
  const r = 84;
  const cx = 100;
  const cy = 100;
  const start = -210;
  const sweep = 240;
  const ratio = value === null || value === undefined ? 0 : Math.max(0, Math.min(1, value / max));
  const polar = (deg: number, rad: number) => {
    const a = (deg * Math.PI) / 180;
    return [cx + rad * Math.cos(a), cy + rad * Math.sin(a)];
  };
  const arc = (from: number, to: number, rad: number) => {
    const [x1, y1] = polar(from, rad);
    const [x2, y2] = polar(to, rad);
    const large = to - from > 180 ? 1 : 0;
    return `M${x1},${y1} A${rad},${rad} 0 ${large} 1 ${x2},${y2}`;
  };
  const ticks = [];
  for (let i = 0; i <= 40; i++) {
    const deg = start + (sweep * i) / 40;
    const major = i % 10 === 0;
    const [x1, y1] = polar(deg, r + 8);
    const [x2, y2] = polar(deg, r + (major ? 16 : 12));
    ticks.push(
      <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke={major ? "var(--ink-2)" : "var(--ink-4)"} strokeWidth={major ? 1.2 : 0.8} />,
    );
    if (major) {
      const [tx, ty] = polar(deg, r + 27);
      ticks.push(
        <text key={`t${i}`} x={tx} y={ty} textAnchor="middle" dominantBaseline="middle" fontSize={8} fontFamily="var(--font-mono)" fill="var(--ink-3)">
          {Math.round((max * i) / 40)}
        </text>,
      );
    }
  }
  const needle = polar(start + sweep * ratio, r - 14);
  return (
    <svg viewBox="-20 -20 240 210" width={size} height={size * 0.875} style={{ display: "block", overflow: "visible" }}>
      <path d={arc(start, start + sweep, r)} fill="none" stroke="var(--bg-sunk)" strokeWidth={10} />
      {ratio > 0 && (
        <path
          d={arc(start, start + sweep * ratio, r)}
          fill="none"
          stroke={tone}
          strokeWidth={10}
          strokeDasharray="2.4 1.2"
          style={{ transition: "all .8s" }}
        />
      )}
      {ticks}
      <line x1={cx} y1={cy} x2={needle[0]} y2={needle[1]} stroke="var(--ink)" strokeWidth={1.4} />
      <circle cx={cx} cy={cy} r={4} fill="var(--panel)" stroke="var(--ink)" strokeWidth={1.4} />
      <text x={cx} y={cy + 38} textAnchor="middle" fontFamily="var(--font-mono)" fontSize={34} fontWeight={500} fill={tone} letterSpacing="-1">
        {value === null || value === undefined ? "—" : value}
        {unit && value !== null && value !== undefined && (
          <tspan fontSize={16} dx={2} fill="var(--ink-3)">
            {unit}
          </tspan>
        )}
      </text>
      <text x={cx} y={cy + 56} textAnchor="middle" fontFamily="var(--font-mono)" fontSize={8.5} letterSpacing="1.2" fill="var(--ink-3)">
        {label}
      </text>
      {sub && (
        <text x={cx} y={cy + 70} textAnchor="middle" fontSize={9} fill="var(--ink-3)">
          {sub}
        </text>
      )}
    </svg>
  );
}

/* --------------------------------------------------------------- stacked */

export interface Segment {
  key: string;
  label: string;
  value: number;
  color: string;
}

export function StackBar({ segments, height = 14, showLegend = true }: { segments: Segment[]; height?: number; showLegend?: boolean }) {
  const total = segments.reduce((a, s) => a + s.value, 0);
  const tip = useTip();
  return (
    <div className="col" style={{ gap: 10 }}>
      <div style={{ display: "flex", height, background: "var(--bg-sunk)", gap: 2 }}>
        {total > 0 &&
          segments
            .filter((s) => s.value > 0)
            .map((s) => (
              <div
                key={s.key}
                style={{ flex: s.value, background: s.color, minWidth: 3, transition: "flex .6s" }}
                onMouseMove={(e) =>
                  tip.show(
                    e,
                    <div className="row">
                      <span>{s.label}</span>
                      <b className="num">
                        {s.value} · {Math.round((s.value / total) * 100)}%
                      </b>
                    </div>,
                  )
                }
                onMouseLeave={tip.hide}
              />
            ))}
      </div>
      {showLegend && (
        <div className="legend">
          {segments.map((s) => (
            <span key={s.key}>
              <i className="sq" style={{ background: s.color }} />
              {s.label}
              <b className="num">{s.value}</b>
            </span>
          ))}
        </div>
      )}
      {tip.node}
    </div>
  );
}

/* ------------------------------------------------------------------ ring */

export function Ring({ segments, size = 120, thickness = 14, center }: { segments: Segment[]; size?: number; thickness?: number; center?: ReactNode }) {
  const total = segments.reduce((a, s) => a + s.value, 0);
  const r = 50 - thickness / 2;
  const c = 2 * Math.PI * r;
  let offset = 0;
  const tip = useTip();
  return (
    <div style={{ position: "relative", width: size, height: size }}>
      <svg viewBox="0 0 100 100" width={size} height={size} style={{ transform: "rotate(-90deg)" }}>
        <circle cx={50} cy={50} r={r} fill="none" stroke="var(--bg-sunk)" strokeWidth={thickness} />
        {total > 0 &&
          segments
            .filter((s) => s.value > 0)
            .map((s) => {
              const len = (s.value / total) * c;
              const el = (
                <circle
                  key={s.key}
                  cx={50}
                  cy={50}
                  r={r}
                  fill="none"
                  stroke={s.color}
                  strokeWidth={thickness}
                  strokeDasharray={`${Math.max(len - 0.8, 0.4)} ${c}`}
                  strokeDashoffset={-offset}
                  onMouseMove={(e) => tip.show(e, <div className="row"><span>{s.label}</span><b className="num">{s.value}</b></div>)}
                  onMouseLeave={tip.hide}
                />
              );
              offset += len;
              return el;
            })}
      </svg>
      {center && (
        <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", textAlign: "center" }}>{center}</div>
      )}
      {tip.node}
    </div>
  );
}

/* ------------------------------------------------------------ line chart */

export interface Series {
  key: string;
  label: string;
  color: string;
  values: (number | null)[];
  dashed?: boolean;
  area?: boolean;
  unit?: string;
}

export function LineChart({
  dates,
  series,
  height = 220,
  yMax,
  yMin = 0,
  thresholds = [],
  unit = "",
  onPick,
  marker,
}: {
  dates: string[];
  series: Series[];
  height?: number;
  yMax?: number;
  yMin?: number;
  thresholds?: { value: number; label: string; color?: string }[];
  unit?: string;
  onPick?: (date: string) => void;
  marker?: string;
}) {
  const [ref, { width }] = useSize<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const pad = { l: 38, r: 18, t: 12, b: 24 };
  const w = Math.max(width, 200);
  const innerW = w - pad.l - pad.r;
  const innerH = height - pad.t - pad.b;
  const all = series.flatMap((s) => s.values.filter((v): v is number => v !== null));
  const hi = yMax ?? niceMax(Math.max(...all, ...thresholds.map((t) => t.value), 1));
  const lo = yMin;
  const x = (i: number) => pad.l + (dates.length > 1 ? (i / (dates.length - 1)) * innerW : innerW / 2);
  const y = (v: number) => pad.t + innerH - ((v - lo) / (hi - lo || 1)) * innerH;
  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => lo + (hi - lo) * t);
  const labelEvery = Math.max(1, Math.ceil(dates.length / Math.max(2, Math.floor(innerW / 64))));
  const minGap = Math.max(1, Math.ceil(labelEvery * 0.6));
  const showXLabel = (i: number) => i === dates.length - 1 || (i % labelEvery === 0 && dates.length - 1 - i >= minGap);

  const paths = useMemo(
    () =>
      series.map((s) => {
        let d = "";
        let pen = false;
        const pts: [number, number][] = [];
        s.values.forEach((v, i) => {
          if (v === null) {
            pen = false;
            return;
          }
          const px = x(i);
          const py = y(v);
          pts.push([px, py]);
          d += `${pen ? "L" : "M"}${px.toFixed(1)},${py.toFixed(1)}`;
          pen = true;
        });
        const area =
          s.area && pts.length > 1
            ? `M${pts[0][0]},${y(lo)} ${pts.map(([a, b]) => `L${a},${b}`).join(" ")} L${pts[pts.length - 1][0]},${y(lo)} Z`
            : "";
        return { s, d, area, pts };
      }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [series, w, hi, lo, height, dates.length],
  );

  const onMove = (e: React.MouseEvent<SVGRectElement>) => {
    const box = (e.currentTarget as SVGRectElement).getBoundingClientRect();
    const px = e.clientX - box.left;
    const i = dates.length > 1 ? Math.round((px / box.width) * (dates.length - 1)) : 0;
    setHover(Math.max(0, Math.min(dates.length - 1, i)));
  };

  const markerIdx = marker ? dates.indexOf(marker) : -1;

  return (
    <div ref={ref} style={{ position: "relative", width: "100%" }}>
      {width > 0 && (
        <svg width={w} height={height} style={{ display: "block" }}>
          {yTicks.map((t, i) => (
            <g key={i}>
              <line x1={pad.l} x2={w - pad.r} y1={y(t)} y2={y(t)} stroke="var(--line)" strokeDasharray={i === 0 ? undefined : "2 3"} />
              <text x={pad.l - 6} y={y(t)} textAnchor="end" dominantBaseline="middle" fontSize={9.5} fontFamily="var(--font-mono)" fill="var(--ink-3)">
                {tick(t)}
              </text>
            </g>
          ))}
          {dates.map((d, i) =>
            showXLabel(i) ? (
              <g key={d}>
                <line x1={x(i)} x2={x(i)} y1={pad.t + innerH} y2={pad.t + innerH + 4} stroke="var(--ink-4)" />
                <text
                  x={x(i)}
                  y={height - 6}
                  textAnchor={i === dates.length - 1 && dates.length > 2 ? "end" : "middle"}
                  fontSize={9.5}
                  fontFamily="var(--font-mono)"
                  fill="var(--ink-3)"
                >
                  {shortDate(d)}
                </text>
              </g>
            ) : null,
          )}
          {markerIdx >= 0 && (
            <g>
              <line x1={x(markerIdx)} x2={x(markerIdx)} y1={pad.t} y2={pad.t + innerH} stroke="var(--signal)" strokeDasharray="3 3" />
              <path d={`M${x(markerIdx) - 4},${pad.t + innerH + 7} L${x(markerIdx) + 4},${pad.t + innerH + 7} L${x(markerIdx)},${pad.t + innerH + 1} Z`} fill="var(--signal)" />
            </g>
          )}
          {thresholds.map((t) => (
            <g key={t.label}>
              <line x1={pad.l} x2={w - pad.r} y1={y(t.value)} y2={y(t.value)} stroke={t.color ?? "var(--st-warning)"} strokeDasharray="6 4" opacity={0.8} />
              <text x={w - pad.r} y={y(t.value) - 4} textAnchor="end" fontSize={9} fontFamily="var(--font-mono)" fill={t.color ?? "var(--st-warning)"}>
                {t.label}
              </text>
            </g>
          ))}
          {paths.map(({ s, d, area, pts }) => (
            <g key={s.key}>
              {area && <path d={area} fill={s.color} opacity={0.08} />}
              <path d={d} fill="none" stroke={s.color} strokeWidth={1.6} strokeDasharray={s.dashed ? "4 3" : undefined} strokeLinejoin="round" />
              {pts.length < 40 &&
                pts.map(([a, b], i) => <rect key={i} x={a - 1.6} y={b - 1.6} width={3.2} height={3.2} fill="var(--panel)" stroke={s.color} strokeWidth={1} />)}
            </g>
          ))}
          {hover !== null && (
            <g pointerEvents="none">
              <line x1={x(hover)} x2={x(hover)} y1={pad.t} y2={pad.t + innerH} stroke="var(--ink)" strokeWidth={0.8} />
              {series.map((s) => {
                const v = s.values[hover];
                return v === null || v === undefined ? null : (
                  <circle key={s.key} cx={x(hover)} cy={y(v)} r={3.5} fill={s.color} stroke="var(--panel)" strokeWidth={1.5} />
                );
              })}
            </g>
          )}
          <rect
            x={pad.l}
            y={pad.t}
            width={innerW}
            height={innerH}
            fill="transparent"
            style={{ cursor: onPick ? "pointer" : "crosshair" }}
            onMouseMove={onMove}
            onMouseLeave={() => setHover(null)}
            onClick={() => hover !== null && onPick?.(dates[hover])}
          />
        </svg>
      )}
      {hover !== null && width > 0 && (
        <div
          className="tip"
          style={{
            position: "absolute",
            left: Math.min(x(hover) + 12, w - 190),
            top: 8,
          }}
        >
          <div className="label" style={{ marginBottom: 4 }}>
            {dates[hover]}
          </div>
          {series.map((s) => (
            <div key={s.key} className="row">
              <span className="row" style={{ gap: 6 }}>
                <i className="sq" style={{ background: s.color }} />
                {s.label}
              </span>
              <b className="num">
                {s.values[hover] === null || s.values[hover] === undefined ? "—" : `${s.values[hover]}${s.unit ?? unit}`}
              </b>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- columns */

export interface ColumnStack {
  key: string;
  label: string;
  color: string;
}

export function Columns({
  dates,
  stacks,
  values,
  height = 160,
  onPick,
  marker,
}: {
  dates: string[];
  stacks: ColumnStack[];
  values: Record<string, (number | null)[]>;
  height?: number;
  onPick?: (date: string) => void;
  marker?: string;
}) {
  const [ref, { width }] = useSize<HTMLDivElement>();
  const tip = useTip();
  const pad = { l: 30, r: 14, t: 8, b: 22 };
  const w = Math.max(width, 200);
  const innerW = w - pad.l - pad.r;
  const innerH = height - pad.t - pad.b;
  const totals = dates.map((_, i) => stacks.reduce((a, s) => a + (values[s.key]?.[i] ?? 0), 0));
  const hi = niceMax(Math.max(...totals, 1));
  const bw = innerW / Math.max(dates.length, 1);
  const labelEvery = Math.max(1, Math.ceil(dates.length / Math.max(2, Math.floor(innerW / 60))));
  const minGap = Math.max(1, Math.ceil(labelEvery * 0.6));
  const showXLabel = (i: number) => i === dates.length - 1 || (i % labelEvery === 0 && dates.length - 1 - i >= minGap);
  return (
    <div ref={ref} style={{ width: "100%" }}>
      {width > 0 && (
        <svg width={w} height={height} style={{ display: "block" }}>
          {[0, 0.5, 1].map((t) => (
            <g key={t}>
              <line x1={pad.l} x2={w - pad.r} y1={pad.t + innerH * (1 - t)} y2={pad.t + innerH * (1 - t)} stroke="var(--line)" strokeDasharray={t ? "2 3" : undefined} />
              <text x={pad.l - 5} y={pad.t + innerH * (1 - t)} textAnchor="end" dominantBaseline="middle" fontSize={9} fontFamily="var(--font-mono)" fill="var(--ink-3)">
                {Math.round(hi * t)}
              </text>
            </g>
          ))}
          {dates.map((d, i) => {
            let acc = 0;
            const gx = pad.l + i * bw;
            const isMarker = d === marker;
            const empty = stacks.every((s) => values[s.key]?.[i] === null || values[s.key]?.[i] === undefined);
            return (
              <g
                key={d}
                style={{ cursor: onPick ? "pointer" : "default" }}
                onClick={() => onPick?.(d)}
                onMouseMove={(e) =>
                  tip.show(
                    e,
                    <div>
                      <div className="label">{d}</div>
                      {empty ? (
                        <div>无分析数据</div>
                      ) : (
                        stacks.map((s) => (
                          <div key={s.key} className="row">
                            <span className="row" style={{ gap: 6 }}>
                              <i className="sq" style={{ background: s.color }} />
                              {s.label}
                            </span>
                            <b className="num">{values[s.key]?.[i] ?? 0}</b>
                          </div>
                        ))
                      )}
                    </div>,
                  )
                }
                onMouseLeave={tip.hide}
              >
                <rect x={gx} y={pad.t} width={bw} height={innerH} fill={isMarker ? "var(--signal-soft)" : "transparent"} />
                {empty && (
                  <line x1={gx + bw / 2} x2={gx + bw / 2} y1={pad.t + innerH - 4} y2={pad.t + innerH} stroke="var(--ink-4)" />
                )}
                {stacks.map((s) => {
                  const v = values[s.key]?.[i] ?? 0;
                  if (!v) return null;
                  const h = (v / hi) * innerH;
                  acc += h;
                  return (
                    <rect
                      key={s.key}
                      x={gx + Math.max(1, bw * 0.18)}
                      y={pad.t + innerH - acc}
                      width={Math.max(1.5, bw * 0.64)}
                      height={Math.max(h - 1, 0.5)}
                      fill={s.color}
                    />
                  );
                })}
                {showXLabel(i) && (
                  <text
                    x={i === dates.length - 1 && dates.length > 4 ? gx + bw : gx + bw / 2}
                    y={height - 6}
                    textAnchor={i === dates.length - 1 && dates.length > 4 ? "end" : "middle"}
                    fontSize={9}
                    fontFamily="var(--font-mono)"
                    fill={isMarker ? "var(--signal)" : "var(--ink-3)"}
                  >
                    {shortDate(d)}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      )}
      {tip.node}
    </div>
  );
}

/* ------------------------------------------------------------ hbar list */

export function HBars({
  rows,
  max = 100,
  unit = "%",
  thresholds = [],
  onPick,
}: {
  rows: { key: string; label: ReactNode; sub?: ReactNode; value: number | null; tone?: string }[];
  max?: number;
  unit?: string;
  thresholds?: number[];
  onPick?: (key: string) => void;
}) {
  return (
    <div className="col" style={{ gap: 0 }}>
      {rows.map((r, i) => (
        <Fragment key={r.key}>
          <button
            className="hbar"
            onClick={() => onPick?.(r.key)}
            style={{ cursor: onPick ? "pointer" : "default" }}
          >
            <span className="mono muted" style={{ fontSize: 10.5 }}>
              {String(i + 1).padStart(2, "0")}
            </span>
            <span className="ellipsis" style={{ textAlign: "left" }}>
              {r.label}
              {r.sub && <span className="muted" style={{ marginLeft: 6, fontSize: 11 }}>{r.sub}</span>}
            </span>
            <span className="meter ticks" style={{ ["--c" as string]: r.tone ?? "var(--ink)" }}>
              <i style={{ width: `${Math.min(100, ((r.value ?? 0) / max) * 100)}%` }} />
              {thresholds.map((t) => (
                <span key={t} className="mark" style={{ left: `${(t / max) * 100}%` }} />
              ))}
            </span>
            <span className="num right">
              {r.value === null ? "—" : `${r.value}${unit}`}
            </span>
          </button>
        </Fragment>
      ))}
    </div>
  );
}
