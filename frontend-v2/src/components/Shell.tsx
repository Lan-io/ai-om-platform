import { ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { api, useResource } from "../api/client";
import type { FleetPayload } from "../api/types";
import { devNo, weekday } from "../lib/format";
import { STATUS_LABEL, asStatus } from "../lib/status";
import { useDeck } from "../state";
import { BrandMark } from "./ui";

export const MODULES = [
  { idx: "00", path: "/deck", name: "总览", en: "OVERVIEW", end: true },
  { idx: "01", path: "/deck/fleet", name: "设备群", en: "FLEET" },
  { idx: "02", path: "/deck/risks", name: "风险台账", en: "RISK LEDGER" },
  { idx: "03", path: "/deck/timeline", name: "历史时间线", en: "TIMELINE" },
  { idx: "04", path: "/deck/ops", name: "采集作业", en: "OPERATIONS" },
];

function useClock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(t);
  }, []);
  return now;
}

export function Shell({ children, crumbs }: { children: ReactNode; crumbs: { label: string; to?: string }[] }) {
  const deck = useDeck();
  const { link, date, theme, toggleTheme, setPaletteOpen, dayRow } = deck;
  const navigate = useNavigate();
  const now = useClock();
  const dataDays = useMemo(() => deck.days.filter((d) => d.data_present || d.has_analysis), [deck.days]);
  const pos = dataDays.findIndex((d) => d.date === date);
  const older = pos >= 0 ? dataDays[pos + 1] : undefined;
  const newer = pos > 0 ? dataDays[pos - 1] : undefined;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const typing = target && (target.tagName === "INPUT" || target.tagName === "SELECT" || target.tagName === "TEXTAREA");
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen(true);
        return;
      }
      if (typing || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "[" && older) deck.setDate(older.date);
      if (e.key === "]" && newer) deck.setDate(newer.date);
      const m = MODULES[Number(e.key)];
      if (/^[0-4]$/.test(e.key) && m) navigate(link(m.path));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [older, newer, deck, link, navigate, setPaletteOpen]);

  const clock = now.toLocaleTimeString("zh-CN", { hour12: false });

  return (
    <div className="shell">
      <aside className="rail">
        <Link to={link("/home")} className="rail-brand" title="返回首页">
          <BrandMark />
          <span className="brand-word">AION</span>
          <span className="brand-ver">V2</span>
        </Link>
        <nav className="rail-group">
          <div className="label">
            <span>模块</span>
            <span>MODULES</span>
          </div>
          {MODULES.map((m) => (
            <NavLink key={m.path} to={link(m.path)} end={m.end} className={({ isActive }) => `rail-link ${isActive ? "active" : ""}`}>
              <span className="idx">{m.idx}</span>
              <span className="name">{m.name}</span>
              <span className="en">{m.en}</span>
            </NavLink>
          ))}
        </nav>
        <div className="rail-group">
          <div className="label">
            <span>快捷</span>
            <span>KEYS</span>
          </div>
          <div className="rail-keys">
            <span><i className="kbd">Ctrl</i><i className="kbd">K</i> 查找设备</span>
            <span><i className="kbd">[</i><i className="kbd">]</i> 前 / 后一日</span>
            <span><i className="kbd">0</i>–<i className="kbd">4</i> 切换模块</span>
          </div>
        </div>
        <div className="rail-foot">
          <div className="kv"><span>MODE</span><b>READ-ONLY</b></div>
          <div className="kv"><span>BIND</span><b>127.0.0.1</b></div>
          <div className="kv"><span>MODEL</span><b>NONE</b></div>
          <div className="kv"><span>LOCAL</span><b className="num">{clock}</b></div>
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <nav className="crumbs grow">
            <Link to={link("/home")}>AION</Link>
            {crumbs.map((c, i) => (
              <span key={i} className="row" style={{ gap: 8 }}>
                <span className="sep">/</span>
                {c.to ? <Link to={c.to}>{c.label}</Link> : <span className="here">{c.label}</span>}
              </span>
            ))}
          </nav>
          <div className="datebox">
            <button className="btn icon" disabled={!older} onClick={() => older && deck.setDate(older.date)} title="前一日 [">
              ‹
            </button>
            <label className="datesel">
              <span className="label">DATE</span>
              <select value={date} onChange={(e) => deck.setDate(e.target.value)} aria-label="巡检日期">
                {!dataDays.some((d) => d.date === date) && (
                  <option value={date}>
                    {date} {deck.daysLoading ? "" : "· 无数据"}
                  </option>
                )}
                {dataDays.map((d) => (
                  <option key={d.date} value={d.date}>
                    {d.date} {weekday(d.date)} {d.has_analysis ? "" : "· 无日报"}
                  </option>
                ))}
              </select>
            </label>
            <button className="btn icon" disabled={!newer} onClick={() => newer && deck.setDate(newer.date)} title="后一日 ]">
              ›
            </button>
          </div>
          {date !== deck.latest && deck.latest && (
            <button className="btn" onClick={() => deck.setDate(deck.latest!)} title="跳到最新巡检日">
              最新
            </button>
          )}
          <button className="btn" onClick={() => setPaletteOpen(true)}>
            <span>查找</span>
            <span className="kbd">Ctrl K</span>
          </button>
          <a className="btn" href={api.export("daily_inspection.html", date)} aria-disabled={!dayRow?.has_daily_inspection_html} style={dayRow?.has_daily_inspection_html ? undefined : { opacity: 0.4, pointerEvents: "none" }}>
            日报 ↓
          </a>
          <a className="btn" href={api.export("registration.xlsx", date)} style={dayRow?.has_registration_xlsx ? undefined : { opacity: 0.4, pointerEvents: "none" }}>
            登记表 ↓
          </a>
          <button className="btn icon" onClick={toggleTheme} title={theme === "light" ? "切换到石墨（暗色）" : "切换到纸面（亮色）"}>
            {theme === "light" ? "◐" : "◑"}
          </button>
        </header>
        <div className="ruler" />
        {children}
      </div>
      <Palette />
    </div>
  );
}

function Palette() {
  const { paletteOpen, setPaletteOpen, date, link } = useDeck();
  const fleet = useResource<FleetPayload>(paletteOpen ? api.fleet(date) : null);
  const [q, setQ] = useState("");
  const [cursor, setCursor] = useState(0);
  const navigate = useNavigate();
  const location = useLocation();
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (paletteOpen) {
      setQ("");
      setCursor(0);
      window.setTimeout(() => input.current?.focus(), 10);
    }
  }, [paletteOpen]);

  useEffect(() => setPaletteOpen(false), [location.pathname, setPaletteOpen]);

  const items = useMemo(() => {
    const pages = MODULES.map((m) => ({ key: m.path, kind: "page" as const, title: m.name, sub: m.en, to: link(m.path), status: undefined as string | undefined }));
    const devices = (fleet.data?.devices ?? []).map((d) => ({
      key: d.device_id,
      kind: "device" as const,
      title: d.hostname ?? d.device_id,
      sub: `${d.device_id} · ${d.management_ip ?? ""} · ${d.vendor ?? ""} ${d.model ?? ""}`,
      to: link(`/deck/device/${d.device_id}`),
      status: d.status as string | undefined,
    }));
    const needle = q.trim().toLowerCase();
    const all = [...pages, ...devices];
    if (!needle) return all;
    return all.filter((it) => `${it.title} ${it.sub}`.toLowerCase().includes(needle));
  }, [fleet.data, q, link]);

  if (!paletteOpen) return null;
  const go = (i: number) => {
    const it = items[i];
    if (it) navigate(it.to);
    setPaletteOpen(false);
  };
  return (
    <div className="palette-veil" onMouseDown={() => setPaletteOpen(false)}>
      <div className="palette" onMouseDown={(e) => e.stopPropagation()} role="dialog" aria-label="查找">
        <input
          ref={input}
          value={q}
          placeholder="输入主机名、IP、设备编号或模块…"
          onChange={(e) => {
            setQ(e.target.value);
            setCursor(0);
          }}
          onKeyDown={(e) => {
            if (e.key === "Escape") setPaletteOpen(false);
            if (e.key === "ArrowDown") {
              e.preventDefault();
              setCursor((c) => Math.min(items.length - 1, c + 1));
            }
            if (e.key === "ArrowUp") {
              e.preventDefault();
              setCursor((c) => Math.max(0, c - 1));
            }
            if (e.key === "Enter") go(cursor);
          }}
        />
        <ul>
          {items.map((it, i) => (
            <li key={it.kind + it.key} className={i === cursor ? "on" : ""} onMouseEnter={() => setCursor(i)} onClick={() => go(i)}>
              <span className="mono label">{it.kind === "page" ? "PAGE" : devNo(it.key)}</span>
              <span className="ellipsis">
                {it.title}
                <span className="muted" style={{ marginLeft: 8, fontSize: 11 }}>
                  {it.sub}
                </span>
              </span>
              {it.status ? (
                <span className="pill" data-s={asStatus(it.status)}>
                  {STATUS_LABEL[asStatus(it.status)]}
                </span>
              ) : (
                <span />
              )}
            </li>
          ))}
          {items.length === 0 && <li className="muted">没有匹配项</li>}
        </ul>
        <div className="foot">
          <span><i className="kbd">↑</i><i className="kbd">↓</i> 选择</span>
          <span><i className="kbd">Enter</i> 打开</span>
          <span><i className="kbd">Esc</i> 关闭</span>
          <span style={{ marginLeft: "auto" }} className="mono">{date}</span>
        </div>
      </div>
    </div>
  );
}
