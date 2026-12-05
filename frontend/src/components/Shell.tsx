import { ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { api, useResource } from "../api/client";
import type { FleetPayload } from "../api/types";
import { devNo } from "../lib/format";
import { STATUS_LABEL, asStatus } from "../lib/status";
import { useDeck } from "../state";
import { DatePicker } from "./DatePicker";
import { DatasetBadge } from "./ui";
import { YexunLockup, YexunMark } from "./YexunMark";

const RAIL_PINNED_KEY = "yexun-rail-pinned";

export function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
  if (target.isContentEditable) return true;
  const ce = target.getAttribute("contenteditable");
  return ce === "" || ce === "true" || ce === "plaintext-only";
}

export const MODULES = [
  { idx: "00", path: "/deck", name: "总览", short: "总览", en: "OVERVIEW", end: true },
  { idx: "01", path: "/deck/fleet", name: "设备群", short: "设备", en: "FLEET" },
  { idx: "02", path: "/deck/risks", name: "风险台账", short: "风险", en: "RISK LEDGER" },
  { idx: "03", path: "/deck/timeline", name: "历史时间线", short: "历史", en: "TIMELINE" },
  { idx: "04", path: "/deck/ops", name: "采集作业", short: "作业", en: "OPERATIONS" },
  { idx: "05", path: "/deck/backups", name: "配置备份", short: "备份", en: "BACKUPS" },
  { idx: "06", path: "/deck/arch", name: "系统架构", short: "架构", en: "ARCHITECTURE" },
];

/** Tab glyphs for the phone bar: drawn on a 20px grid, stroke follows currentColor. */
function TabGlyph({ path }: { path: string }) {
  const i = ["/deck", "/deck/fleet", "/deck/risks", "/deck/timeline", "/deck/ops", "/deck/arch", "/deck/backups"].indexOf(path);
  const common = { fill: "none", stroke: "currentColor", strokeWidth: 1.5 } as const;
  return (
    <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden>
      {i === 0 && (
        <g {...common}>
          <rect x="3" y="3" width="6" height="6" />
          <rect x="11" y="3" width="6" height="6" />
          <rect x="3" y="11" width="6" height="6" />
          <rect x="11" y="11" width="6" height="6" fill="currentColor" />
        </g>
      )}
      {i === 1 && (
        <g {...common}>
          <rect x="3" y="3" width="14" height="4" />
          <rect x="3" y="8" width="14" height="4" />
          <rect x="3" y="13" width="14" height="4" />
        </g>
      )}
      {i === 2 && (
        <g {...common}>
          <path d="M10 3 L18 17 H2 Z" />
          <path d="M10 8v4.5M10 14.5v.5" />
        </g>
      )}
      {i === 3 && (
        <g {...common}>
          <path d="M2 14 L6 9 L9 11 L13 5 L18 8" />
          <path d="M2 17.5h16" />
        </g>
      )}
      {i === 4 && (
        <g {...common}>
          <circle cx="10" cy="10" r="7" />
          <path d="M10 5.5V10l3 2" />
        </g>
      )}
      {i === 5 && (
        <g {...common}>
          <rect x="2.5" y="2.5" width="5" height="5" />
          <rect x="12.5" y="7.5" width="5" height="5" />
          <rect x="2.5" y="12.5" width="5" height="5" fill="currentColor" />
          <path d="M7.5 5h2.5v5h2.5M7.5 15h2.5v-5" />
        </g>
      )}
      {i === 6 && (
        <g {...common}>
          <rect x="2.5" y="3.5" width="15" height="13" />
          <path d="M2.5 7.5h15" />
          <rect x="5" y="10" width="3" height="3" fill="currentColor" />
          <rect x="9" y="10" width="3" height="3" />
          <rect x="13" y="10" width="2.5" height="3" />
        </g>
      )}
    </svg>
  );
}

function PinGlyph({ pinned }: { pinned: boolean }) {
  return (
    <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden>
      <rect x="2" y="2.5" width="12" height="11" fill="none" stroke="currentColor" strokeWidth="1.3" />
      <line x1="6" y1="2.5" x2="6" y2="13.5" stroke="currentColor" strokeWidth="1.3" />
      {pinned && <rect x="2" y="2.5" width="4" height="11" fill="currentColor" opacity="0.55" />}
    </svg>
  );
}

function LogoutGlyph() {
  return (
    <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden>
      <path d="M6.5 2.5H3v11h3.5" fill="none" stroke="currentColor" strokeWidth="1.3" />
      <path d="M6.5 8h7M11 5.5L13.5 8 11 10.5" fill="none" stroke="currentColor" strokeWidth="1.3" />
    </svg>
  );
}

function useClock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(t);
  }, []);
  return now;
}

function readPinned(): boolean {
  try {
    return window.localStorage.getItem(RAIL_PINNED_KEY) === "1";
  } catch {
    return false;
  }
}

/**
 * LAN-172: a missing export is not a link. Without href the anchor leaves the tab
 * order and Enter cannot open the 404; pointer-events alone only blocked the mouse.
 */
function exportLinkProps(href: string, available: boolean | undefined) {
  return available
    ? { href }
    : { "aria-disabled": true as const, tabIndex: -1, style: { opacity: 0.4, pointerEvents: "none" as const } };
}

export function Shell({ children, crumbs }: { children: ReactNode; crumbs: { label: string; to?: string }[] }) {
  const deck = useDeck();
  const { link, date, setPaletteOpen, dayRow, dataset, gated } = deck;
  const [sheet, setSheet] = useState(false);
  const [openPicker, setOpenPicker] = useState<"desktop" | "mobile" | null>(null);
  const pickerOpen = openPicker !== null;
  const sheetRef = useRef<HTMLDialogElement>(null);
  const [pinned, setPinned] = useState<boolean>(readPinned);
  const location = useLocation();
  useEffect(() => {
    setSheet(false);
    setOpenPicker(null);
  }, [location.pathname, location.search]);

  useEffect(() => {
    const mq = window.matchMedia("(max-width: 900px)");
    const onChange = () => setOpenPicker(null);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  useEffect(() => {
    const dlg = sheetRef.current;
    if (!dlg) return;
    if (sheet) {
      if (!dlg.open) dlg.showModal();
    } else if (dlg.open) {
      dlg.close();
    }
  }, [sheet]);

  useEffect(() => {
    const dlg = sheetRef.current;
    if (!dlg || "closedBy" in HTMLDialogElement.prototype) return;
    let pressedOutside = false;
    const isOutside = (e: PointerEvent) => {
      const r = dlg.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    const onDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e)) dlg.close();
    };
    dlg.addEventListener("pointerdown", onDown);
    dlg.addEventListener("pointerup", onUp);
    return () => {
      dlg.removeEventListener("pointerdown", onDown);
      dlg.removeEventListener("pointerup", onUp);
    };
  }, []);
  const demo = dataset.mode === "demo";
  const xlsxWithheld = dayRow?.withheld_exports?.includes("registration.xlsx") ?? false;
  // The device dossier lives under the fleet module.
  const current = location.pathname.startsWith("/deck/device/")
    ? MODULES[1]
    : MODULES.find((m) => (m.end ? location.pathname === m.path : location.pathname.startsWith(m.path))) ?? MODULES[0];
  const pageTitle = crumbs.length ? crumbs[crumbs.length - 1].label : current.name;
  const navigate = useNavigate();
  const now = useClock();
  const dataDays = useMemo(() => deck.days.filter((d) => d.data_present || d.has_analysis), [deck.days]);
  const pos = dataDays.findIndex((d) => d.date === date);
  const older = pos >= 0 ? dataDays[pos + 1] : undefined;
  const newer = pos > 0 ? dataDays[pos - 1] : undefined;

  const togglePinned = () => {
    setPinned((prev) => {
      const next = !prev;
      try {
        if (next) window.localStorage.setItem(RAIL_PINNED_KEY, "1");
        else window.localStorage.removeItem(RAIL_PINNED_KEY);
      } catch {
        // Ignore storage errors under restricted browser modes.
      }
      return next;
    });
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpenPicker(null);
        setPaletteOpen(true);
        return;
      }
      if (e.key === "Escape") {
        if (deck.paletteOpen) {
          e.preventDefault();
          e.stopPropagation();
          setPaletteOpen(false);
          return;
        }
        if (sheet) {
          e.preventDefault();
          e.stopPropagation();
          setSheet(false);
          return;
        }
        if (pickerOpen) {
          if (e.target instanceof Element && e.target.closest(".dp-pop")) {
            return;
          }
          e.preventDefault();
          e.stopPropagation();
          setOpenPicker(null);
          return;
        }
        return;
      }
      // LAN-172: any open date picker (also page-owned ones such as 05 配置备份) blocks page shortcuts.
      if (deck.paletteOpen || sheet || pickerOpen || document.querySelector(".dp-pop")) return;
      if (isEditableTarget(e.target) || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "[" && older) {
        deck.setDate(older.date);
        return;
      }
      if (e.key === "]" && newer) {
        deck.setDate(newer.date);
        return;
      }
      if (/^\d$/.test(e.key)) {
        const mod = MODULES[Number(e.key)];
        if (mod) navigate(link(mod.path));
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [older, newer, deck, link, navigate, setPaletteOpen, sheet, pickerOpen]);

  const clock = now.toLocaleTimeString("zh-CN", { hour12: false });

  return (
    <div className="shell" data-pinned={pinned || undefined}>
      <aside className="rail" aria-label="主导航">
        <Link to={link("/deck")} className="rail-brand" title="夜巡 · 返回总览" aria-label="夜巡 · 返回总览">
          <YexunLockup compact />
        </Link>
        <nav className="rail-group">
          <div className="label">
            <span>模块</span>
            <span>MODULES</span>
          </div>
          {MODULES.map((m) => (
            <NavLink
              key={m.path}
              to={link(m.path)}
              end={m.end}
              title={`${m.idx} ${m.name}`}
              aria-label={`${m.idx} ${m.name}`}
              className={({ isActive }) => `rail-link ${isActive ? "active" : ""}`}
            >
              <span className="idx">{m.idx}</span>
              <span className="name">{m.name}</span>
              <span className="en">{m.en}</span>
            </NavLink>
          ))}
        </nav>
        <div className="rail-group rail-group-keys">
          <div className="label">
            <span>快捷</span>
            <span>KEYS</span>
          </div>
          <div className="rail-keys">
            <span><i className="kbd">Ctrl</i><i className="kbd">K</i> 查找设备</span>
            <span><i className="kbd">[</i><i className="kbd">]</i> 前 / 后一日</span>
            <span><i className="kbd">0</i>–<i className="kbd">{MODULES.length - 1}</i> 切换模块</span>
          </div>
          <button
            type="button"
            className="rail-pin"
            aria-pressed={pinned}
            aria-label={pinned ? "取消锁定侧栏" : "锁定展开侧栏"}
            title={pinned ? "取消锁定侧栏" : "锁定展开侧栏"}
            onClick={togglePinned}
          >
            <PinGlyph pinned={pinned} />
            <span className="rail-pin-label">{pinned ? "侧栏已锁定" : "锁定侧栏"}</span>
          </button>
        </div>
        <div className="rail-foot">
          <div className="rail-foot-details">
            {demo && <DatasetBadge block />}
            <div className="kv"><span>MODE</span><b>READ-ONLY</b></div>
            <div className="kv"><span>DATA</span><b>{demo ? "SANITIZED" : "LOCAL"}</b></div>
            <div className="kv"><span>MODEL</span><b>NONE</b></div>
            <div className="kv"><span>LOCAL</span><b className="num">{clock}</b></div>
          </div>
          <div className="rail-foot-bar">
            <span
              className="rail-dot"
              data-s={demo ? "warning" : undefined}
              title={demo ? "DEMO · 脱敏只读 · 无模型" : "READ-ONLY · NO MODEL"}
              aria-hidden
            />
            {gated && (
              <form className="rail-logout-form" method="post" action={`${import.meta.env.BASE_URL}_gate/logout`}>
                <button type="submit" className="rail-logout" title="退出登录" aria-label="退出登录">
                  <LogoutGlyph />
                  <span className="rail-logout-label">退出</span>
                </button>
              </form>
            )}
          </div>
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <nav className="crumbs grow">
            <Link to={link("/deck")}>夜巡</Link>
            {crumbs.map((c, i) => (
              <span key={i} className="row" style={{ gap: 8 }}>
                <span className="sep">/</span>
                {c.to ? <Link to={c.to}>{c.label}</Link> : <span className="here">{c.label}</span>}
              </span>
            ))}
          </nav>
          {demo && <DatasetBadge />}
          <div className="datebox">
            <button className="btn icon" disabled={!older} onClick={() => older && deck.setDate(older.date)} title="前一日 [">
              ‹
            </button>
            <DatePicker
              mode="day"
              variant="desktop"
              value={date}
              onChange={deck.setDate}
              days={deck.days}
              latest={deck.latest}
              loading={deck.daysLoading}
              open={openPicker === "desktop"}
              onOpenChange={(open) => setOpenPicker(open ? "desktop" : null)}
            />
            <button className="btn icon" disabled={!newer} onClick={() => newer && deck.setDate(newer.date)} title="后一日 ]">
              ›
            </button>
          </div>
          <button className="btn" onClick={() => { setOpenPicker(null); setPaletteOpen(true); }}>
            <span>查找</span>
            <span className="kbd">Ctrl K</span>
          </button>
          <a className="btn" {...exportLinkProps(api.export("daily_inspection.html", date), dayRow?.has_daily_inspection_html)}>
            拂晓简报 ↓
          </a>
          <a
            className="btn"
            {...exportLinkProps(api.export("registration.xlsx", date), dayRow?.has_registration_xlsx)}
            title={xlsxWithheld ? "演示环境不发布登记表（二进制文件未脱敏）" : undefined}
          >
            登记表 ↓
          </a>
        </header>
        <header className="mtop">
          <Link to={link("/deck")} className="mtop-brand" aria-label="返回总览">
            <YexunMark size={24} />
          </Link>
          <div className="mtop-title">
            <span className="mono mtop-code">
              {current.idx} / {current.en}
            </span>
            <b className="ellipsis">{pageTitle}</b>
          </div>
          <button className="btn icon" onClick={() => { setOpenPicker(null); setPaletteOpen(true); }} aria-label="查找设备">
            <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden>
              <circle cx="8.5" cy="8.5" r="5.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
              <path d="M13 13l4.5 4.5" stroke="currentColor" strokeWidth="1.6" />
            </svg>
          </button>
          <button className="btn icon" onClick={() => { setOpenPicker(null); setSheet(true); }} aria-label="更多" aria-expanded={sheet}>
            <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden>
              <path d="M3 6h14M3 10h14M3 14h14" stroke="currentColor" strokeWidth="1.6" />
            </svg>
          </button>
        </header>
        <div className="mdate">
          <button className="btn icon" disabled={!older} onClick={() => older && deck.setDate(older.date)} aria-label="前一日">
            ‹
          </button>
          <DatePicker
            mode="day"
            variant="mobile"
            value={date}
            onChange={deck.setDate}
            days={deck.days}
            latest={deck.latest}
            loading={deck.daysLoading}
            open={openPicker === "mobile"}
            onOpenChange={(open) => setOpenPicker(open ? "mobile" : null)}
          />
          <button className="btn icon" disabled={!newer} onClick={() => newer && deck.setDate(newer.date)} aria-label="后一日">
            ›
          </button>
        </div>
        {demo && (
          <div className="demo-strip">
            <DatasetBadge />
          </div>
        )}
        {children}
      </div>
      <nav className="mtabs" aria-label="模块">
        {MODULES.map((m) => (
          <NavLink key={m.path} to={link(m.path)} end={m.end} className={({ isActive }) => `mtab ${isActive ? "active" : ""}`}>
            <TabGlyph path={m.path} />
            <span>{m.short}</span>
          </NavLink>
        ))}
      </nav>
      <dialog
        ref={sheetRef}
        className="msheet-dlg"
        aria-label="更多"
        onCancel={(e) => {
          e.preventDefault();
          setSheet(false);
        }}
        onClose={() => {
          if (sheetRef.current) sheetRef.current.returnValue = "";
          setSheet(false);
        }}
        {...({ closedby: "any" } as Record<string, unknown>)}
      >
        {sheet && (
          <div className="msheet">
            <div className="msheet-grip" aria-hidden />
            <div className="label msheet-hd">
              <span>更多 · MORE</span>
              <span className="mono">{date}</span>
            </div>
            <Link className="btn" to={link("/deck")}>
              返回总览
            </Link>
            {date !== deck.latest && deck.latest && (
              <button type="button" className="btn" onClick={() => deck.setDate(deck.latest!)}>
                跳到最新巡检日 · {deck.latest}
              </button>
            )}
            <a className="btn" {...exportLinkProps(api.export("daily_inspection.html", date), dayRow?.has_daily_inspection_html)} data-off={dayRow?.has_daily_inspection_html ? undefined : ""}>
              下载拂晓简报 HTML
            </a>
            <a className="btn" {...exportLinkProps(api.export("registration.xlsx", date), dayRow?.has_registration_xlsx)} data-off={dayRow?.has_registration_xlsx ? undefined : ""}>
              {xlsxWithheld ? "登记表 · 演示环境不发布" : "下载登记表 xlsx"}
            </a>
            {gated && (
              <form className="msheet-logout" method="post" action={`${import.meta.env.BASE_URL}_gate/logout`}>
                <button type="submit" className="btn msheet-logout-btn">
                  <LogoutGlyph />
                  <span>退出登录</span>
                </button>
              </form>
            )}
            <button type="button" className="btn ink" onClick={() => setSheet(false)}>
              关闭
            </button>
          </div>
        )}
      </dialog>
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
  const dlgRef = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const dlg = dlgRef.current;
    if (!dlg) return;
    if (paletteOpen) {
      if (!dlg.open) dlg.showModal();
      setQ("");
      setCursor(0);
      window.setTimeout(() => input.current?.focus(), 10);
    } else if (dlg.open) {
      dlg.close();
    }
  }, [paletteOpen]);

  useEffect(() => {
    const dlg = dlgRef.current;
    if (!dlg || "closedBy" in HTMLDialogElement.prototype) return;
    let pressedOutside = false;
    const isOutside = (e: PointerEvent) => {
      const r = dlg.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    const onDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e)) dlg.close();
    };
    dlg.addEventListener("pointerdown", onDown);
    dlg.addEventListener("pointerup", onUp);
    return () => {
      dlg.removeEventListener("pointerdown", onDown);
      dlg.removeEventListener("pointerup", onUp);
    };
  }, []);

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

  const go = (i: number) => {
    const it = items[i];
    if (it) navigate(it.to);
    setPaletteOpen(false);
  };
  return (
    <dialog
      ref={dlgRef}
      className="palette-dlg"
      aria-label="查找"
      onCancel={(e) => {
        e.preventDefault();
        setPaletteOpen(false);
      }}
      onClose={() => {
        if (dlgRef.current) dlgRef.current.returnValue = "";
        setPaletteOpen(false);
      }}
      {...({ closedby: "any" } as Record<string, unknown>)}
    >
      {paletteOpen && (
        <div className="palette">
          <input
            ref={input}
            value={q}
            placeholder="输入主机名、IP、设备编号或模块…"
            onChange={(e) => {
              setQ(e.target.value);
              setCursor(0);
            }}
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                e.preventDefault();
                e.stopPropagation();
                setPaletteOpen(false);
              }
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
      )}
    </dialog>
  );
}
