import { Link, useNavigate } from "react-router-dom";
import type { DeviceCard, TimelinePayload } from "../api/types";
import { TEMP_TONE_VAR, interfaceErrorSum, tempTone } from "../lib/fleet";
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
                      <div className="row">
                        <span>{typeof cell.device_score === "number" ? `设备分 ${cell.device_score}` : "分数未评估"}</span>
                      </div>
                      {cell.parse_warning && <div className="label">含解析提示</div>}
                    </div>,
                  )
                }
                onMouseLeave={tip.hide}
                aria-label={`${dev.device_id} ${cell.date} ${STATUS_LABEL[s]}${typeof cell.device_score === "number" ? ` 设备分 ${cell.device_score}` : " 分数未评估"}`}
              />
            );
          })}
        </div>
      ))}
      {tip.node}
    </div>
  );
}

/* Overview continuous severity-sorted fleet grid (LAN-166 Slice 2/3). */
export function OverviewBoard({
  cards,
  role,
  hasAnalysis,
  inspectId,
  onInspect,
}: {
  cards: DeviceCard[];
  role: string;
  hasAnalysis: boolean;
  inspectId: string | null;
  onInspect: (id: string) => void;
}) {
  const useAutoFit = cards.length >= 4 && cards.length <= 6 && role === "all";
  return (
    <div className={useAutoFit ? "ov-board ov-board-fit" : "ov-board"}>
      {cards.map((c) => (
        <OverviewCard
          key={c.device_id}
          card={c}
          hasAnalysis={hasAnalysis}
          selected={c.device_id === inspectId}
          onInspect={onInspect}
        />
      ))}
    </div>
  );
}

export function OverviewCard({
  card,
  hasAnalysis,
  selected,
  onInspect,
}: {
  card: DeviceCard;
  hasAnalysis: boolean;
  selected: boolean;
  onInspect: (id: string) => void;
}) {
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
    <article className={`ov-card${alert ? " alert" : ""}${voided ? " void" : ""}`} data-s={s} data-selected={selected || undefined}>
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
        <div className="ov-name-row">
          <button
            type="button"
            className="ov-card-link ov-card-trigger ellipsis"
            onClick={() => onInspect(card.device_id)}
            title={host}
          >
            {host}
          </button>
          <Link to={link(`/deck/device/${card.device_id}`)} className="ov-dossier-link" title="打开完整设备档案">
            档案
          </Link>
        </div>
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
