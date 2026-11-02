import { ReactNode, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import type { DisplayStatus } from "../api/types";
import { STATUS_LABEL, STATUS_SHORT, asStatus } from "../lib/status";
import { useDeck } from "../state";

export function PageHead({
  code,
  title,
  sub,
  children,
}: {
  code: string;
  title: ReactNode;
  sub?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <header className="page-hd">
      <div className="grow">
        <div className="code">{code}</div>
        <h1>{title}</h1>
        {sub && <div className="sub">{sub}</div>}
      </div>
      {children && <div className="aside">{children}</div>}
    </header>
  );
}

export function SecHead({ idx, title, en, children }: { idx: string; title: string; en?: string; children?: ReactNode }) {
  return (
    <div className="sec-hd">
      <span className="idx">[{idx}]</span>
      <h2>{title}</h2>
      <span className="rule" />
      {children}
      {en && <span className="en">{en}</span>}
    </div>
  );
}

export function Panel({
  idx,
  title,
  meta,
  children,
  flush,
  className = "",
  style,
}: {
  idx?: string;
  title?: ReactNode;
  meta?: ReactNode;
  children: ReactNode;
  flush?: boolean;
  className?: string;
  style?: React.CSSProperties;
}) {
  return (
    <section className={`panel ${className}`} style={style}>
      {(title || meta) && (
        <div className="panel-hd">
          {idx && <span className="idx">{idx}</span>}
          {title && <h3>{title}</h3>}
          {meta && <div className="meta">{meta}</div>}
        </div>
      )}
      <div className={`panel-bd ${flush ? "flush" : ""}`}>{children}</div>
    </section>
  );
}

export function Kpi({
  label,
  value,
  unit,
  sub,
  status,
  to,
  corner,
  viz,
}: {
  label: string;
  value: ReactNode;
  unit?: string;
  sub?: ReactNode;
  status?: string;
  to?: string;
  corner?: string;
  /** A small graphic (cell bar, meter, stack) that replaces a line of prose. */
  viz?: ReactNode;
}) {
  const body = (
    <>
      {corner && <span className="corner">{corner}</span>}
      <span className="label">{label}</span>
      <span className="v">
        {value}
        {unit && <small>{unit}</small>}
      </span>
      {viz && <span className="kpi-viz">{viz}</span>}
      {sub && <span className="s">{sub}</span>}
    </>
  );
  if (to) {
    return (
      <Link to={to} className="kpi link" data-s={status}>
        {body}
      </Link>
    );
  }
  return (
    <div className="kpi" data-s={status}>
      {body}
    </div>
  );
}

export function StatusPill({ status, short, solid }: { status: string | null | undefined; short?: boolean; solid?: boolean }) {
  const s: DisplayStatus = asStatus(status);
  return (
    <span className={`pill ${solid ? "solid" : ""}`} data-s={s}>
      {short ? STATUS_SHORT[s] : STATUS_LABEL[s]}
    </span>
  );
}

export function Sev({ level }: { level: string | null | undefined }) {
  if (!level) return <span className="muted mono">—</span>;
  return (
    <span className="sev" data-s={level}>
      {level}
    </span>
  );
}

export function Empty({ title, hint }: { title: string; hint?: ReactNode }) {
  return (
    <div className="empty">
      <span className="label">{title}</span>
      {hint && <span style={{ fontSize: 12 }}>{hint}</span>}
    </div>
  );
}

export function Loader({ text = "读取本地索引" }: { text?: string }) {
  return (
    <div className="loader">
      <div className="bar" />
      <span className="label">{text}</span>
    </div>
  );
}

export function ErrorNote({ error }: { error: Error }) {
  return (
    <div className="note" data-s="critical" style={{ margin: 22 }}>
      <b>读取失败</b>
      <span className="mono">{error.message}</span>
    </div>
  );
}

export function Meter({ value, max = 100, tone, marks = [] }: { value: number | null | undefined; max?: number; tone?: string; marks?: number[] }) {
  const ratio = value === null || value === undefined ? 0 : Math.min(1, Math.max(0, value / max));
  return (
    <span className="meter ticks" style={{ ["--c" as string]: tone ?? "var(--ink)", display: "block" }}>
      <i style={{ width: `${ratio * 100}%` }} />
      {marks.map((m) => (
        <span key={m} className="mark" style={{ left: `${(m / max) * 100}%` }} />
      ))}
    </span>
  );
}

/** One cell per item (device, PSU…): a row of lamps instead of a sentence. */
export function CellBar({ cells, title }: { cells: { key: string; color: string; title?: string }[]; title?: string }) {
  return (
    <span className="cellbar" title={title} data-dense={cells.length > 30 || undefined}>
      {cells.map((c, i) => (
        <i key={c.key} style={{ background: c.color, animationDelay: `${i * 18}ms` }} title={c.title} />
      ))}
    </span>
  );
}

/** Proportional segments with tiny counts underneath. */
export function MiniStack({ segments }: { segments: { key: string; label: string; value: number; color: string }[] }) {
  const total = segments.reduce((a, s) => a + s.value, 0);
  return (
    <span className="ministack">
      <span className="ministack-bar">
        {total === 0 ? (
          <i style={{ flex: 1, background: "var(--bg-sunk)" }} />
        ) : (
          segments.filter((s) => s.value > 0).map((s) => <i key={s.key} style={{ flex: s.value, background: s.color }} />)
        )}
      </span>
      <span className="ministack-keys">
        {segments.map((s) => (
          <span key={s.key} data-zero={s.value === 0 || undefined}>
            <i style={{ background: s.color }} />
            {s.label}
            <b>{s.value}</b>
          </span>
        ))}
      </span>
    </span>
  );
}

/** Thin labelled meters stacked, e.g. CPU / MEM fleet averages. */
export function MiniMeters({ rows }: { rows: { key: string; label: string; value: number | null | undefined; max?: number; tone?: string; text?: string }[] }) {
  return (
    <span className="minimeters">
      {rows.map((r) => {
        const max = r.max ?? 100;
        const ratio = typeof r.value === "number" && max > 0 ? Math.min(1, Math.max(0, r.value / max)) : 0;
        return (
          <span key={r.key} className="mm-row">
            <span className="mm-k">{r.label}</span>
            <span className="mm-track">
              <i style={{ width: `${ratio * 100}%`, background: r.tone ?? "var(--ink)" }} />
            </span>
            <b className="mm-v">{r.text ?? (typeof r.value === "number" ? r.value : "—")}</b>
          </span>
        );
      })}
    </span>
  );
}

/** CPU / memory tone against reporting thresholds (P3 ≥ 80, P2 ≥ 90, defaults). */
export function loadTone(value: number | null | undefined): string {
  if (value === null || value === undefined) return "var(--ink-4)";
  if (value >= 90) return "var(--st-critical)";
  if (value >= 80) return "var(--st-medium)";
  return "var(--ink)";
}

export function Tabs<T extends string>({
  tabs,
  value,
  onChange,
}: {
  tabs: { key: T; label: string; count?: number }[];
  value: T;
  onChange: (key: T) => void;
}) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t.key} role="tab" aria-selected={value === t.key} className={value === t.key ? "on" : ""} onClick={() => onChange(t.key)}>
          {t.label}
          {t.count !== undefined && <span className="count">{t.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Seg<T extends string | number>({
  options,
  value,
  onChange,
}: {
  options: { key: T; label: string }[];
  value: T;
  onChange: (key: T) => void;
}) {
  return (
    <div className="seg">
      {options.map((o) => (
        <button key={String(o.key)} className={o.key === value ? "on" : ""} onClick={() => onChange(o.key)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export interface Column<T> {
  key: string;
  label: ReactNode;
  render: (row: T) => ReactNode;
  sort?: (row: T) => number | string | null | undefined;
  num?: boolean;
  width?: number | string;
}

export function DataTable<T>({
  rows,
  columns,
  rowKey,
  onRow,
  initialSort,
  compact,
  maxHeight,
}: {
  rows: T[];
  columns: Column<T>[];
  rowKey: (row: T) => string;
  onRow?: (row: T) => void;
  initialSort?: { key: string; dir: 1 | -1 };
  compact?: boolean;
  maxHeight?: number | string;
}) {
  const [sort, setSort] = useState(initialSort ?? null);
  const sorted = useMemo(() => {
    if (!sort) return rows;
    const col = columns.find((c) => c.key === sort.key);
    if (!col?.sort) return rows;
    const get = col.sort;
    return [...rows].sort((a, b) => {
      const va = get(a);
      const vb = get(b);
      if (va === vb) return 0;
      if (va === null || va === undefined) return 1;
      if (vb === null || vb === undefined) return -1;
      return (va < vb ? -1 : 1) * sort.dir;
    });
  }, [rows, columns, sort]);
  return (
    <div className="tbl-wrap" style={{ maxHeight }}>
      <table className={`tbl ${compact ? "compact" : ""}`}>
        <thead>
          <tr>
            {columns.map((c) => (
              <th
                key={c.key}
                className={`${c.sort ? "sortable" : ""} ${c.num ? "num" : ""}`}
                style={{ width: c.width }}
                onClick={() => {
                  if (!c.sort) return;
                  setSort((prev) => (prev?.key === c.key ? { key: c.key, dir: prev.dir === 1 ? -1 : 1 } : { key: c.key, dir: c.num ? -1 : 1 }));
                }}
              >
                {c.label}
                {sort?.key === c.key && <span className="arrow">{sort.dir === 1 ? "↑" : "↓"}</span>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sorted.map((row) => (
            <tr key={rowKey(row)} className={onRow ? "click" : ""} onClick={() => onRow?.(row)}>
              {columns.map((c) => (
                <td key={c.key} className={c.num ? "num" : ""}>
                  {c.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Says plainly that the page shows a sanitized demo dataset, never live data. */
export function DatasetBadge({ block, compact }: { block?: boolean; compact?: boolean }) {
  const { dataset } = useDeck();
  if (dataset.mode !== "demo") return null;
  return (
    <span className={`ds-badge${block ? " block" : ""}`} title="现场真实巡检结果；主机名、站点、IP、MAC、序列号与账号已替换。本环境不连接设备、不执行采集。">
      <i aria-hidden />
      <b>DEMO</b>
      {!compact && <span>脱敏现场数据{dataset.last_day ? ` · 截至 ${dataset.last_day}` : ""}</span>}
    </span>
  );
}

/** Counts up once on first paint; respects reduced motion; non-numbers render as —. */
export function CountUp({ value, digits = 0, ms = 900 }: { value: number | null | undefined; digits?: number; ms?: number }) {
  const [shown, setShown] = useState<number | null>(() =>
    typeof value === "number" ? (prefersReducedMotion() ? value : 0) : null,
  );
  useEffect(() => {
    if (typeof value !== "number") {
      setShown(null);
      return;
    }
    if (prefersReducedMotion()) {
      setShown(value);
      return;
    }
    // Timer (not rAF) driven by elapsed time: a hidden or throttled tab still
    // lands on the true value at its first late tick.
    const start = performance.now();
    const timer = window.setInterval(() => {
      const k = Math.min(1, (performance.now() - start) / ms);
      setShown(k >= 1 ? value : value * (1 - Math.pow(1 - k, 3)));
      if (k >= 1) window.clearInterval(timer);
    }, 33);
    return () => window.clearInterval(timer);
  }, [value, ms]);
  if (shown === null) return <>—</>;
  return <>{shown.toFixed(digits)}</>;
}

function prefersReducedMotion(): boolean {
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

export function BrandMark({ className = "brand-mark" }: { className?: string }) {
  // A routed-port glyph: square frame, four leads, offset core — "AION".
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" aria-hidden>
      <rect x="4.5" y="4.5" width="15" height="15" stroke="currentColor" strokeWidth="1.5" />
      <path d="M12 0.5V4.5M12 19.5V23.5M0.5 12H4.5M19.5 12H23.5" stroke="currentColor" strokeWidth="1.5" />
      <rect x="9" y="9" width="6" height="6" fill="var(--signal)" />
    </svg>
  );
}
