import { Link, useNavigate } from "react-router-dom";
import type { DeviceCard, TimelinePayload } from "../api/types";
import { alarmText, devNo, num, pct, shortDate, weekday } from "../lib/format";
import { STATUS_LABEL, asStatus, roleLabel } from "../lib/status";
import { useTip } from "./charts/hooks";
import { Sev, loadTone } from "./ui";
import { useDeck } from "../state";

/* Port strip: one tick per interface (scaled to 48), up = filled, down = outline,
   admin-down = hatched. Shows link density at a glance, not individual ports. */
export function PortStrip({ card, slots = 48 }: { card: DeviceCard; slots?: number }) {
  const i = card.interfaces;
  if (!i || !i.total) return <div className="portstrip empty-strip" />;
  const scale = Math.min(1, slots / i.total);
  const up = Math.round((i.up ?? 0) * scale);
  const adm = Math.round((i.admin_down ?? 0) * scale);
  const down = Math.max(0, Math.min(slots, Math.round(i.total * scale)) - up - adm);
  const cells = [
    ...Array(up).fill("u"),
    ...Array(down).fill("d"),
    ...Array(adm).fill("a"),
  ];
  return (
    <div className="portstrip" aria-label={`接口 ${i.up}/${i.total} up`}>
      {cells.map((c, k) => (
        <i key={k} className={`p-${c}`} />
      ))}
    </div>
  );
}

export function RackUnit({ card, index }: { card: DeviceCard; index: number }) {
  const { link } = useDeck();
  const s = asStatus(card.status);
  return (
    <Link to={link(`/deck/device/${card.device_id}`)} className="ru" data-s={s} style={{ animationDelay: `${index * 40}ms` }}>
      <span className="ru-ear">
        <i />
        <i />
      </span>
      <span className="led blink" />
      <span className="ru-no mono">{devNo(card.device_id)}</span>
      <span className="ru-name ellipsis">{card.hostname}</span>
      <span className="ru-model mono ellipsis">{card.vendor} {card.model}</span>
      <PortStrip card={card} slots={32} />
      <span className="ru-sev">{card.risk_level ? <Sev level={card.risk_level} /> : <span className="mono muted">OK</span>}</span>
      <span className="ru-ear">
        <i />
        <i />
      </span>
    </Link>
  );
}

export function Rack({ cards, title }: { cards: DeviceCard[]; title: string }) {
  return (
    <div className="rack">
      <div className="rack-top">
        <span className="label">{title}</span>
        <span className="label">{cards.length}U</span>
      </div>
      <div className="rack-body">
        {cards.map((c, i) => (
          <div key={c.device_id} className="rack-row">
            <span className="ru-index mono">{String(i + 1).padStart(2, "0")}</span>
            <RackUnit card={c} index={i} />
          </div>
        ))}
      </div>
      <div className="rack-foot" />
    </div>
  );
}

/* Patch-panel board: one tile per device, grouped by role. */
export function DeviceTile({ card }: { card: DeviceCard }) {
  const { link } = useDeck();
  const s = asStatus(card.status);
  const t = card.temperature;
  return (
    <Link to={link(`/deck/device/${card.device_id}`)} className="tile" data-s={s}>
      <div className="tile-top">
        <span className="mono tile-no">{devNo(card.device_id)}</span>
        <span className="tile-status">{STATUS_LABEL[s]}</span>
        {card.risk_level && <Sev level={card.risk_level} />}
      </div>
      <div className="tile-name ellipsis" title={card.hostname}>
        {card.hostname}
      </div>
      <div className="tile-model mono ellipsis">
        {card.vendor} · {card.model} · {card.management_ip}
      </div>
      <div className="tile-gauges">
        <MiniGauge label="CPU" value={card.cpu} />
        <MiniGauge label="MEM" value={card.memory} />
        <div className="mg">
          <span className="label">TMP</span>
          <span className="num">{t?.max_c === null || t?.max_c === undefined ? "—" : `${num(t.max_c)}°`}</span>
        </div>
        <div className="mg">
          <span className="label">ALM</span>
          <span
            className="num"
            title={card.alarms?.outcome === "unevaluated" ? "活跃告警未评估（原因见解析提示），不得当作正常" : undefined}
            style={{ color: card.alarms?.outcome === "unevaluated" ? "var(--st-parse)" : card.alarms?.active_count ? "var(--signal)" : undefined }}
          >
            {alarmText(card.alarms)}
          </span>
        </div>
      </div>
      <PortStrip card={card} />
      <div className="tile-foot mono">
        <span>
          IF {card.interfaces?.up ?? "—"}/{card.interfaces?.total ?? "—"}
        </span>
        <span>{card.ntp_synchronized === false ? "NTP ✕" : card.ntp_synchronized ? "NTP ✓" : "NTP —"}</span>
        <span className={card.backup.status === "changed" ? "signal" : ""}>
          CFG {card.backup.status === "changed" ? "Δ" : card.backup.collected ? "✓" : "—"}
        </span>
      </div>
    </Link>
  );
}

function MiniGauge({ label, value }: { label: string; value: number | null | undefined }) {
  return (
    <div className="mg">
      <span className="label">{label}</span>
      <span className="num" style={{ color: value !== null && value !== undefined && value >= 80 ? loadTone(value) : undefined }}>
        {pct(value)}
      </span>
      <span className="mg-bar">
        <i style={{ width: `${Math.min(100, value ?? 0)}%`, background: loadTone(value) }} />
      </span>
    </div>
  );
}

const ROLE_ORDER = ["core", "border", "aggregation", "access"];

export function groupByRole(cards: DeviceCard[]): { role: string; cards: DeviceCard[] }[] {
  const map = new Map<string, DeviceCard[]>();
  for (const c of cards) {
    const key = c.role ?? "other";
    map.set(key, [...(map.get(key) ?? []), c]);
  }
  return [...map.entries()]
    .sort((a, b) => {
      const ia = ROLE_ORDER.indexOf(a[0]);
      const ib = ROLE_ORDER.indexOf(b[0]);
      return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
    })
    .map(([role, list]) => ({ role, cards: list }));
}

export function TileBoard({ cards }: { cards: DeviceCard[] }) {
  return (
    <div className="board">
      {groupByRole(cards).map((g) => (
        <div key={g.role} className="board-group">
          <div className="board-hd">
            <span className="label">{roleLabel(g.role)}</span>
            <span className="label">{g.role.toUpperCase()}</span>
            <span className="rule" />
            <span className="mono muted" style={{ fontSize: 10.5 }}>
              ×{g.cards.length}
            </span>
          </div>
          <div className="board-tiles">
            {g.cards.map((c) => (
              <DeviceTile key={c.device_id} card={c} />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

/* Device × day status matrix. */
export function StatusMatrix({ matrix, current, compact }: { matrix: TimelinePayload["matrix"]; current: string; compact?: boolean }) {
  const navigate = useNavigate();
  const { setDate, link } = useDeck();
  const tip = useTip();
  const days = matrix.days;
  return (
    <div className={`matrix ${compact ? "compact" : ""}`} style={{ ["--cols" as string]: days.length }}>
      <div className="mx-row mx-head">
        <span className="mx-label" />
        {days.map((d) => (
          <button key={d} className={`mx-day ${d === current ? "cur" : ""}`} onClick={() => setDate(d)} title={`切换到 ${d}`}>
            <span>{d.slice(8)}</span>
            {!compact && <span className="wd">{weekday(d).slice(1)}</span>}
          </button>
        ))}
      </div>
      {matrix.devices.map((dev) => (
        <div key={dev.device_id} className="mx-row">
          <button className="mx-label ellipsis" onClick={() => navigate(link(`/deck/device/${dev.device_id}`))}>
            <span className="mono muted">{devNo(dev.device_id)}</span> {dev.hostname}
          </button>
          {dev.cells.map((cell) => {
            const s = asStatus(cell.status);
            return (
              <button
                key={cell.date}
                className={`mx-cell ${cell.date === current ? "cur" : ""} ${cell.parse_warning ? "pw" : ""}`}
                data-s={s}
                onClick={() => navigate(link(`/deck/device/${dev.device_id}`, cell.date))}
                onMouseMove={(e) =>
                  tip.show(
                    e,
                    <div>
                      <div className="label">
                        {dev.device_id} · {shortDate(cell.date)} {weekday(cell.date)}
                      </div>
                      <div>{dev.hostname}</div>
                      <div className="row" style={{ marginTop: 4 }}>
                        <span>{STATUS_LABEL[s]}</span>
                        <b className="mono">{cell.risk_level ?? ""}</b>
                      </div>
                      {cell.parse_warning && <div className="label">含解析提示</div>}
                    </div>,
                  )
                }
                onMouseLeave={tip.hide}
                aria-label={`${dev.device_id} ${cell.date} ${STATUS_LABEL[s]}`}
              />
            );
          })}
        </div>
      ))}
      {tip.node}
    </div>
  );
}
