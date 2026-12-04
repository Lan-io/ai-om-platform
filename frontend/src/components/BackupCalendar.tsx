import { KeyboardEvent, MouseEvent, FocusEvent, ReactNode, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { BackupCell, BackupDevice } from "../api/types";
import {
  type GridKey,
  basisLabel,
  cellAriaLabel,
  computeRowModel,
  formatBytes,
  formatDelta,
  moveFocus,
  rollbackDate,
  shortChangeDate,
  statusText,
} from "../lib/backups";
import { devNo, shortDate, weekday } from "../lib/format";
import { useDeck } from "../state";
import { useTip } from "./charts/hooks";

const GRID_KEYS = new Set<string>(["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"]);

function isWeekend(iso: string): boolean {
  const d = new Date(`${iso}T00:00:00`).getDay();
  return d === 0 || d === 6;
}

function Diamond() {
  return (
    <svg className="bk-dia" viewBox="0 0 10 10" width="8" height="8" aria-hidden>
      <path d="M5 0.8 9.2 5 5 9.2 0.8 5Z" />
    </svg>
  );
}

function TipBody({
  dev,
  cell,
  rollback,
  demo,
  today,
}: {
  dev: BackupDevice;
  cell: BackupCell;
  rollback: string | null;
  demo: boolean;
  today: string;
}) {
  const st = cell.status;
  return (
    <div className="bk-tip">
      <div className="label">
        {dev.device_id} · {shortDate(cell.date)} {weekday(cell.date)}
      </div>
      <div>{dev.hostname ?? dev.device_id}</div>
      <div className="row" style={{ marginTop: 4 }}>
        <span className={st === "changed" ? "signal" : st === "missing" ? "crit" : ""}>{statusText(cell, today)}</span>
        {cell.present && <b className="mono">{formatBytes(cell.bytes)}</b>}
      </div>
      {cell.present && cell.previous_date && (
        <div className="row">
          <span className="muted">较 {shortDate(cell.previous_date)}</span>
          <span className="mono">Δ {formatDelta(cell.delta_bytes)}</span>
        </div>
      )}
      {cell.change_summary && <div className="bk-tip-sum">{cell.change_summary}</div>}
      {st !== "none" && <div className="muted">依据：{basisLabel(cell)}</div>}
      {rollback && <div className="signal">回退候选：{shortDate(rollback)}</div>}
      {cell.downloadable ? (
        <div className="label">点击下载 · ENTER</div>
      ) : demo && cell.present ? (
        <div className="label">演示环境不提供配置下载</div>
      ) : null}
    </div>
  );
}

export function BackupCalendar({
  month,
  today,
  dates,
  devices,
  demo,
}: {
  month: string;
  today: string;
  dates: string[];
  devices: BackupDevice[];
  demo: boolean;
}) {
  const { link } = useDeck();
  const tip = useTip();
  const gridRef = useRef<HTMLDivElement>(null);
  const [focus, setFocus] = useState({ row: 0, col: 0 });
  const [hover, setHover] = useState<{ row: number; col: number } | null>(null);
  const [hoverCol, setHoverCol] = useState<number | null>(null);
  const models = useMemo(() => devices.map((d) => computeRowModel(d.days)), [devices]);
  const rows = devices.length;
  const cols = dates.length;
  const safeFocus = { row: Math.min(focus.row, Math.max(0, rows - 1)), col: Math.min(focus.col, Math.max(0, cols - 1)) };

  const active = hover ?? null;
  const activeCell = active ? devices[active.row]?.days[active.col] : undefined;
  const rollback = activeCell ? rollbackDate(activeCell) : null;

  const showTip = (e: { clientX: number; clientY: number }, r: number, c: number) => {
    const dev = devices[r];
    const cell = dev.days[c];
    tip.show(e, <TipBody dev={dev} cell={cell} rollback={rollbackDate(cell)} demo={demo} today={today} />);
  };

  const enter = (r: number, c: number, e: { clientX: number; clientY: number }) => {
    setHover({ row: r, col: c });
    showTip(e, r, c);
  };
  const leave = () => {
    setHover(null);
    tip.hide();
  };
  const onFocusCell = (r: number, c: number, e: FocusEvent<HTMLElement>) => {
    setFocus({ row: r, col: c });
    const box = e.currentTarget.getBoundingClientRect();
    enter(r, c, { clientX: box.right, clientY: box.bottom });
  };

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (!GRID_KEYS.has(e.key)) return;
    const target = e.target as HTMLElement;
    if (!target.dataset.pos) return;
    e.preventDefault();
    const next = moveFocus(safeFocus, e.key as GridKey, rows, cols);
    setFocus(next);
    gridRef.current?.querySelector<HTMLElement>(`[data-pos="${next.row}-${next.col}"]`)?.focus();
  };

  const onDemoClick = (e: MouseEvent<HTMLButtonElement>, r: number, c: number) => {
    // Enter / Space fire click with no pointer position: anchor the tip to the square.
    if (e.detail === 0) {
      const box = e.currentTarget.getBoundingClientRect();
      enter(r, c, { clientX: box.right, clientY: box.bottom });
      return;
    }
    enter(r, c, e);
  };

  return (
    <div className="bk-scroll" onMouseLeave={() => setHoverCol(null)}>
      <div
        key={month}
        ref={gridRef}
        className="bk-grid"
        role="grid"
        aria-label={`配置备份月历 ${month}，方向键移动，Enter 下载`}
        aria-rowcount={rows + 1}
        aria-colcount={cols + 1}
        style={{ ["--days" as string]: cols }}
        onKeyDown={onKeyDown}
      >
        <div className="bk-row bk-head" role="row">
          <div className="bk-dev bk-dev-h" role="columnheader">
            <span className="label">设备 · {devices.length}</span>
          </div>
          {dates.map((d, c) => (
            <div
              key={d}
              role="columnheader"
              className={`bk-day${isWeekend(d) ? " wkend" : ""}${d === today ? " today" : ""}${hoverCol === c ? " colhov" : ""}`}
              style={{ ["--col" as string]: c }}
              onMouseEnter={() => setHoverCol(c)}
              title={`${d} ${weekday(d)}`}
            >
              <span>{Number(d.slice(8))}</span>
            </div>
          ))}
        </div>
        {devices.map((dev, r) => {
          const model = models[r];
          return (
            <div className="bk-row" role="row" key={dev.device_id}>
              <div className="bk-dev" role="rowheader">
                <span className="bk-no mono">{devNo(dev.device_id)}</span>
                <span className="bk-dev-main">
                  <Link className="bk-host ellipsis" to={link(`/deck/device/${dev.device_id}`)} title={dev.hostname ?? dev.device_id}>
                    {dev.hostname ?? dev.device_id}
                  </Link>
                  <span className="bk-model ellipsis">
                    {[dev.vendor, dev.model].filter(Boolean).join(" / ") || "—"}
                  </span>
                  <span className={`bk-chg mono${dev.month_changes ? " signal" : ""}`}>
                    <span className="bk-chg-l">本月变更 </span>
                    {dev.month_changes} 次 · 最近 {shortChangeDate(dev.last_change, month)}
                  </span>
                </span>
              </div>
              {dev.days.map((cell, c) => {
                const m = model[c];
                const focused = safeFocus.row === r && safeFocus.col === c;
                const common = {
                  "data-pos": `${r}-${c}`,
                  tabIndex: focused ? 0 : -1,
                  "aria-label": cellAriaLabel(dev.device_id, cell, demo, today),
                  onMouseEnter: (e: MouseEvent<HTMLElement>) => enter(r, c, e),
                  onMouseMove: (e: MouseEvent<HTMLElement>) => showTip(e, r, c),
                  onMouseLeave: leave,
                  onFocus: (e: FocusEvent<HTMLElement>) => onFocusCell(r, c, e),
                  onBlur: leave,
                };
                const cls = `bk-sq s-${cell.status}${cell.basis === "bytes" ? " weak" : ""}`;
                let inner: ReactNode;
                if (cell.downloadable) {
                  inner = (
                    <a
                      {...common}
                      className={cls}
                      href={api.backupFile(cell.date, dev.device_id)}
                      download={`${dev.device_id}_${cell.date}.cfg`}
                    >
                      {cell.status === "changed" && cell.basis === "analysis" && <Diamond />}
                    </a>
                  );
                } else {
                  inner = (
                    <button
                      {...common}
                      type="button"
                      className={cls}
                      aria-disabled="true"
                      onClick={(e) => onDemoClick(e, r, c)}
                    >
                      {cell.status === "changed" && cell.basis === "analysis" && <Diamond />}
                    </button>
                  );
                }
                return (
                  <div
                    key={cell.date}
                    role="gridcell"
                    className={`bk-td${hoverCol === c ? " colhov" : ""}${m.linkLeft ? " ll" : ""}${m.linkRight ? " lr" : ""}`}
                    data-band={m.band ?? undefined}
                    data-rollback={active && active.row === r && rollback === cell.date ? "1" : undefined}
                    style={{ ["--col" as string]: c }}
                    onMouseEnter={() => setHoverCol(c)}
                  >
                    {inner}
                  </div>
                );
              })}
            </div>
          );
        })}
      </div>
      {tip.node}
    </div>
  );
}
