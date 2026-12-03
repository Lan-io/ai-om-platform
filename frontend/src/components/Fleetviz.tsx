import { Link, useNavigate } from "react-router-dom";
import type { DeviceCard, TimelinePayload } from "../api/types";
import { interfaceErrorSum, tempTone } from "../lib/fleet";
import { alarmText, devNo, num, pct, shortDate, weekday } from "../lib/format";
import { STATUS_LABEL, asStatus, roleLabel, statusRank } from "../lib/status";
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

/* Overview continuous severity-sorted fleet grid (LAN-166 Slice 2). */
export function OverviewBoard({
  cards,
  role,
  hasAnalysis,
}: {
  cards: DeviceCard[];
  role: string;
  hasAnalysis: boolean;
}) {
  const filtered = role === "all" ? cards : cards.filter((c) => c.role === role);
  const sorted = [...filtered].sort(
    (a, b) => statusRank(a.status) - statusRank(b.status) || a.device_id.localeCompare(b.device_id),
  );
  const useAutoFit = sorted.length >= 4 && sorted.length <= 6 && role === "all";
  return (
    <div className={useAutoFit ? "ov-board ov-board-fit" : "ov-board"}>
      {sorted.map((c) => (
        <OverviewCard key={c.device_id} card={c} hasAnalysis={hasAnalysis} />
      ))}
    </div>
  );
}

const TEMP_TONE_VAR: Record<"critical" | "warning" | "medium", string> = {
  critical: "var(--st-critical)",
  warning: "var(--st-warning)",
  medium: "var(--st-medium)",
};

export function OverviewCard({ card, hasAnalysis }: { card: DeviceCard; hasAnalysis: boolean }) {
  const { link } = useDeck();
  const s = asStatus(card.status);
  const voided = !card.data_present || s === "collect_failed" || s === "not_run" || s === "no_data";
  const alert = hasAnalysis && Boolean(card.risk_level) && card.risk_level !== "P3";
  const t = card.temperature;
  const tTone = tempTone(t);
  const tColor = tTone ? TEMP_TONE_VAR[tTone] : undefined;
  const tTitle =
    typeof t?.headroom_ratio === "number"
      ? `热裕度 ${Math.round(t.headroom_ratio * 100)}%${t.hottest?.sensor ? ` · ${t.hottest.sensor} (${t.hottest.current_c ?? "—"}°/${t.hottest.upper_c ?? "—"}°)` : ""}`
      : typeof t?.max_c === "number"
        ? "温度上限未标"
        : undefined;

  const isUnevaluated = card.alarms?.outcome === "unevaluated";
  const isParseWarnNoAlarm = card.parse_warning && (card.alarms?.active_count === null || card.alarms?.active_count === undefined);
  const almVal = isUnevaluated ? "N/E" : isParseWarnNoAlarm ? "待核" : alarmText(card.alarms);
  const almColor =
    isUnevaluated || isParseWarnNoAlarm
      ? "var(--st-parse)"
      : (card.alarms?.active_count ?? 0) > 0
        ? "var(--st-warning)"
        : undefined;
  const almTitle = isUnevaluated
    ? "活跃告警未评估（原因见解析提示），不得当作正常"
    : isParseWarnNoAlarm
      ? "存在解析警告，告警状态待确认，不得当作正常"
      : undefined;

  const errSum = interfaceErrorSum(card.interfaces);
  const stackMembers = card.stack?.members ?? 0;
  const stackTag = stackMembers > 1 ? `${(card.stack?.type ?? "STK").toUpperCase()}×${stackMembers}` : null;
  const host = card.hostname ?? card.device_id;

  return (
    <article className={`ov-card${alert ? " alert" : ""}${voided ? " void" : ""}`} data-s={s}>
      <div className="ov-card-hd">
        <span className="ov-no">{devNo(card.device_id)}</span>
        <span className="ov-st ellipsis">{STATUS_LABEL[s]}</span>
        <span className="ov-hd-meta">
          <span className="ov-role">{roleLabel(card.role)}</span>
          {stackTag && (
            <span className="ov-stk" title={`堆叠成员 ${stackMembers}`}>
              {stackTag}
            </span>
          )}
          {hasAnalysis && card.risk_level && <Sev level={card.risk_level} />}
        </span>
      </div>
      <div className="ov-name">
        <Link to={link(`/deck/device/${card.device_id}`)} className="ov-card-link ellipsis" title={host}>
          {host}
        </Link>
        <span className="ellipsis">
          {card.vendor ?? "—"} · {card.management_ip ?? "—"}
        </span>
      </div>
      <div className="ov-metrics">
        <div>
          <span className="label">CPU</span>
          <b className="num" style={{ color: typeof card.cpu === "number" && card.cpu >= 80 ? loadTone(card.cpu) : undefined }}>
            {pct(card.cpu)}
          </b>
        </div>
        <div>
          <span className="label">MEM</span>
          <b className="num" style={{ color: typeof card.memory === "number" && card.memory >= 80 ? loadTone(card.memory) : undefined }}>
            {pct(card.memory)}
          </b>
        </div>
        <div>
          <span className="label">TMP</span>
          <b className="num" style={{ color: tColor }} title={tTitle}>
            {t?.max_c === null || t?.max_c === undefined ? "—" : `${num(t.max_c)}°`}
          </b>
        </div>
        <div>
          <span className="label">ALM</span>
          <b className="num" style={{ color: almColor }} title={almTitle}>
            {almVal}
          </b>
        </div>
      </div>
      <div className="ov-ft">
        <span className="ov-ft-if">
          <span>IF {voided || !card.interfaces ? "—" : `${card.interfaces.up ?? "—"}/${card.interfaces.total ?? "—"}`}</span>
          {errSum !== null && errSum > 0 && (
            <span className="ov-err" title={`物理端口原始误码合计 ${num(errSum)}（仅作遥测提示，不定 P 级、不扣分）`}>
              ERR {num(errSum)}
            </span>
          )}
        </span>
        <span className={`ov-ft-ntp${card.ntp_synchronized === false ? " bad" : ""}`}>
          <span>
            {voided ? "NTP —" : card.ntp_synchronized === false ? "NTP 偏差" : card.ntp_synchronized ? "NTP OK" : "NTP —"}
          </span>
          {card.clock_unreliable === true && (
            <span
              tabIndex={0}
              role="note"
              className="ov-clk-tag"
              aria-label="时钟不可靠（NTP 未对齐，不采信设备时间）"
              title="时钟不可靠（NTP 未对齐，不采信设备时间）"
              data-tip="时钟不可靠（NTP 未对齐，不采信设备时间）"
            >
              时钟!
            </span>
          )}
        </span>
        <span className={card.backup.status === "changed" ? "chg" : undefined}>
          {voided ? "CFG —" : card.backup.status === "changed" ? "CFG 变更" : card.backup.collected ? "CFG 同" : "CFG —"}
        </span>
      </div>
    </article>
  );
}
