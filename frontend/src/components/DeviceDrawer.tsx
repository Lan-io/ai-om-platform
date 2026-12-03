import { useEffect, useId, useMemo, useRef } from "react";
import { Link } from "react-router-dom";
import { ApiError, api, useResource } from "../api/client";
import type { DeviceCard, DevicePayload, DeviceTrendPayload } from "../api/types";
import { interfaceErrorSum, tempTone } from "../lib/fleet";
import { alarmText, bytes, devNo, num, pct, shortDate, signed, uptimeShort } from "../lib/format";
import { STATUS_LABEL, asStatus, codeLabel, roleLabel, typeLabel } from "../lib/status";
import { useDeck } from "../state";
import { Sparkline } from "./charts/Charts";
import { PortStrip } from "./Fleetviz";
import { isEditableTarget } from "./Shell";
import { Empty, ErrorNote, Loader, Meter, Sev, StatusPill, loadTone } from "./ui";

const TEMP_TONE_VAR: Record<"critical" | "warning" | "medium", string> = {
  critical: "var(--st-critical)",
  warning: "var(--st-warning)",
  medium: "var(--st-medium)",
};

export function DeviceDrawer({
  deviceId,
  orderedIds,
  cards,
  onSelect,
  onClose,
}: {
  deviceId: string | null;
  orderedIds: string[];
  cards?: DeviceCard[];
  onSelect: (id: string) => void;
  onClose: () => void;
}) {
  const { date, link, paletteOpen } = useDeck();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  const pos = deviceId ? orderedIds.indexOf(deviceId) : -1;
  const prevId = pos > 0 ? orderedIds[pos - 1] : undefined;
  const nextId = pos >= 0 && pos < orderedIds.length - 1 ? orderedIds[pos + 1] : undefined;

  const dossier = useResource<DevicePayload>(deviceId ? api.device(deviceId, date) : null);
  const trend = useResource<DeviceTrendPayload>(deviceId ? api.deviceTrend(deviceId, date, 14) : null);
  const fallbackCard = useMemo(() => cards?.find((c) => c.device_id === deviceId), [cards, deviceId]);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (deviceId) {
      if (!dlg.open) dlg.showModal();
    } else if (dlg.open) {
      dlg.close();
    }
  }, [deviceId]);

  // Progressive enhancement fallback where <dialog closedby="any"> is unsupported.
  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg || "closedBy" in HTMLDialogElement.prototype) return;
    let pressedOutside = false;
    const isOutside = (e: PointerEvent) => {
      const sheet = dlg.firstElementChild;
      if (!sheet) return false;
      const r = sheet.getBoundingClientRect();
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

  useEffect(() => {
    if (!deviceId) return;
    const onKey = (e: KeyboardEvent) => {
      if (paletteOpen || document.querySelector(".msheet-dlg[open]")) return;
      if (isEditableTarget(e.target) || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "j" && nextId) {
        e.preventDefault();
        onSelect(nextId);
      } else if (e.key === "k" && prevId) {
        e.preventDefault();
        onSelect(prevId);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [deviceId, nextId, prevId, onSelect, paletteOpen]);

  const d = dossier.data && dossier.data.card.device_id === deviceId ? dossier.data : null;
  const trendPoints = trend.data && trend.data.device_id === deviceId ? trend.data.points : [];
  const card = d?.card ?? fallbackCard;

  const is404 = dossier.error instanceof ApiError && dossier.error.status === 404;
  const risks = d?.analysis?.risks ?? [];
  const recommendations = d?.analysis?.recommendations ?? [];

  const t = card?.temperature;
  const tTone = tempTone(t);
  const tColor = tTone ? TEMP_TONE_VAR[tTone] : undefined;
  const headroomPct = typeof t?.headroom_ratio === "number" ? Math.round(t.headroom_ratio * 100) : null;

  const iface = card?.interfaces;
  const errSum = interfaceErrorSum(iface);

  const psuSupplying = d?.environment?.power?.supplying ?? card?.power?.supplying;
  const psuPresent = d?.environment?.power?.present ?? card?.power?.present;
  const psuCount = d?.environment?.power?.count ?? card?.power?.count;
  const psuStates = card?.power?.states ? Object.entries(card.power.states) : [];

  const fanPresent = d?.environment?.fans?.present ?? card?.fans?.present;
  const fanCount = d?.environment?.fans?.count ?? card?.fans?.count;

  const stackMembers = card?.stack?.members ?? 0;
  const stackType = (card?.stack?.type ?? d?.stack?.stack_type ?? "STK").toUpperCase();

  const alarmUnevaluated = card?.alarms?.outcome === "unevaluated";
  const clockUnreliable = card?.clock_unreliable === true;

  return (
    <dialog
      ref={dialogRef}
      className="dev-drawer"
      aria-labelledby={titleId}
      onCancel={(e) => {
        if (paletteOpen || document.querySelector(".msheet-dlg[open]")) {
          e.preventDefault();
        }
      }}
      onClose={() => {
        if (dialogRef.current) dialogRef.current.returnValue = "";
        if (deviceId) onClose();
      }}
      {...({ closedby: "any" } as Record<string, unknown>)}
    >
      <div className="drawer-sheet" data-s={card ? asStatus(card.status) : undefined}>
        <header className="drawer-hd">
          <div className="drawer-top">
            <span className="drawer-no mono">{deviceId ? devNo(deviceId) : "—"}</span>
            {card && <StatusPill status={card.status} short />}
            {card?.risk_level && <Sev level={card.risk_level} />}
            {typeof card?.device_score === "number" && (
              <span className={`drawer-score mono ${card.device_score < 100 ? "warn" : ""}`}>
                设备分 {card.device_score}
              </span>
            )}
            {stackMembers > 1 && (
              <span className="chip" title={`堆叠成员 ${stackMembers}`}>
                {stackType}×{stackMembers}
              </span>
            )}
          </div>
          <h1 id={titleId} className="drawer-title ellipsis" title={card?.hostname ?? deviceId ?? undefined}>
            {card?.hostname ?? deviceId ?? "设备详情"}
          </h1>
          <div className="drawer-sub mono ellipsis">
            {card
              ? `${card.management_ip ?? "—"} · ${card.vendor ?? "—"} ${card.model ?? ""} · ${roleLabel(card.role)} · ${typeLabel(card.device_type)}`
              : `日期 ${date}`}
          </div>
          <div className="drawer-bar">
            <div className="drawer-nav">
              <button
                type="button"
                className="btn icon"
                disabled={!prevId}
                onClick={() => prevId && onSelect(prevId)}
                aria-label="上一台设备 (k)"
                title="上一台 (k)"
              >
                ‹
              </button>
              <span className="mono muted drawer-pos">
                {pos >= 0 ? `${pos + 1}/${orderedIds.length}` : "—"}
              </span>
              <button
                type="button"
                className="btn icon"
                disabled={!nextId}
                onClick={() => nextId && onSelect(nextId)}
                aria-label="下一台设备 (j)"
                title="下一台 (j)"
              >
                ›
              </button>
            </div>
            {deviceId && !is404 && (
              <Link className="btn" to={link(`/deck/device/${deviceId}`)}>
                完整档案 →
              </Link>
            )}
            <button
              type="button"
              className="btn icon"
              autoFocus
              onClick={onClose}
              aria-label="关闭抽屉"
              title="关闭 (Esc)"
            >
              ✕
            </button>
          </div>
        </header>

        <div className="drawer-body">
          {is404 ? (
            <div className="drawer-state">
              <Empty title="未知设备 (404)" hint={`当前日期 ${date} 的设备清单与巡检记录中未找到 ${deviceId ?? ""}`} />
              <div className="row" style={{ justifyContent: "center", marginTop: 12 }}>
                <button type="button" className="btn" onClick={onClose}>
                  关闭抽屉
                </button>
              </div>
            </div>
          ) : dossier.error ? (
            <ErrorNote error={dossier.error} onRetry={dossier.retry} />
          ) : !d && dossier.loading ? (
            <Loader text="读取设备详情" />
          ) : (
            <>
              {(alarmUnevaluated || clockUnreliable) && (
                <div className="drawer-alerts">
                  {alarmUnevaluated && (
                    <div className="note drawer-alert" data-s="parse_warning" tabIndex={0} role="note">
                      <b>告警未评估 (N/E)</b>
                      <span>该设备告警命令未通过或型号不支持，不得当作正常。</span>
                    </div>
                  )}
                  {clockUnreliable && (
                    <div className="note drawer-alert" data-s="parse_warning" tabIndex={0} role="note">
                      <b>时钟不可靠</b>
                      <span>NTP 未同步，不采信设备本地时间。</span>
                    </div>
                  )}
                </div>
              )}

              <section className="drawer-sec">
                <div className="drawer-sec-hd">
                  <span>01 / 风险与建议</span>
                  <span className="mono muted">
                    {d?.analysis?.present ? `${risks.length} 条风险` : "无简报"}
                  </span>
                </div>
                {!d?.analysis?.present ? (
                  <div className="drawer-hint muted">当日拂晓简报缺失，不作风险研判。</div>
                ) : risks.length === 0 ? (
                  <div className="drawer-hint">
                    {d.card.status === "collect_failed"
                      ? d.commands.basic?.error ?? "采集失败"
                      : "当前日期未检出 P0–P3 风险条目"}
                  </div>
                ) : (
                  <div className="drawer-risks">
                    {risks.map((r, i) => (
                      <div key={i} className="drawer-risk">
                        <div className="drawer-risk-hd">
                          <Sev level={r.severity} />
                          <b className="ellipsis">{codeLabel(r.code)}</b>
                          {r.clock_unreliable && (
                            <span
                              tabIndex={0}
                              role="note"
                              className="ov-clk-tag"
                              title="时钟不可靠（NTP 未对齐，不采信设备时间）"
                              data-tip="时钟不可靠（NTP 未对齐，不采信设备时间）"
                            >
                              时钟!
                            </span>
                          )}
                          {typeof r.consecutive_days === "number" && (
                            <span className="mono muted">{r.consecutive_days}d</span>
                          )}
                        </div>
                        {r.problem && <div className="drawer-risk-prob">{r.problem}</div>}
                        {r.recommendation && <div className="drawer-risk-rec">{r.recommendation}</div>}
                        {(r.sample_full || r.sample) && (
                          <pre className="term drawer-term">{r.sample_full ?? r.sample}</pre>
                        )}
                      </div>
                    ))}
                  </div>
                )}
                {recommendations.length > 0 && (
                  <ul className="drawer-recs">
                    {recommendations.map((rec, i) => (
                      <li key={i}>{rec}</li>
                    ))}
                  </ul>
                )}
              </section>

              <section className="drawer-sec">
                <div className="drawer-sec-hd">
                  <span>02 / 资源与热裕度</span>
                  <span className="mono muted">
                    运行 {uptimeShort(card?.uptime_minutes)}
                  </span>
                </div>
                <div className="drawer-meters">
                  <div className="drawer-meter-row">
                    <span className="label">CPU</span>
                    <Meter value={card?.cpu} tone={loadTone(card?.cpu)} marks={[80, 90]} />
                    <span className="num">
                      {pct(card?.cpu)} <small className="muted">Δ {signed(card?.cpu_delta, 1)}</small>
                    </span>
                  </div>
                  <div className="drawer-meter-row">
                    <span className="label">MEM</span>
                    <Meter value={card?.memory} tone={loadTone(card?.memory)} marks={[80, 90]} />
                    <span className="num">
                      {pct(card?.memory, 1)} <small className="muted">Δ {signed(card?.memory_delta, 1)}</small>
                    </span>
                  </div>
                  <div className="drawer-meter-row">
                    <span className="label">热裕度</span>
                    <Meter
                      value={headroomPct}
                      tone={tColor ?? "var(--ink)"}
                      marks={[75, 85]}
                    />
                    <span className="num" style={{ color: tColor }}>
                      {t?.max_c !== null && t?.max_c !== undefined ? `${num(t.max_c)}°C` : "—"}
                      <small className="muted">
                        {" "}
                        {headroomPct !== null ? `${headroomPct}% 上限` : "上限未标"}
                      </small>
                    </span>
                  </div>
                </div>
                {t?.hottest && (
                  <div className="drawer-subline mono">
                    最热点：{t.hottest.sensor ?? "传感器"}
                    {t.hottest.slot !== null && t.hottest.slot !== undefined ? ` (槽 ${t.hottest.slot})` : ""} ·{" "}
                    {t.hottest.current_c ?? "—"}° / {t.hottest.upper_c ?? "—"}°
                    {(t.abnormal ?? 0) > 0 ? ` · ${t.abnormal} 异常` : ""}
                  </div>
                )}
              </section>

              <section className="drawer-sec">
                <div className="drawer-sec-hd">
                  <span>03 / 硬件、告警与时钟</span>
                </div>
                <dl className="drawer-kv">
                  <dt>电源</dt>
                  <dd className="mono">
                    供电 {psuSupplying ?? "—"} / 在位 {psuPresent ?? "—"} / 槽位 {psuCount ?? "—"}
                    {psuStates.length > 0 && (
                      <span className="muted">
                        {" "}
                        ({psuStates.map(([k, v]) => `${k} ${v}`).join(" · ")})
                      </span>
                    )}
                  </dd>
                  <dt>风扇</dt>
                  <dd className="mono">
                    在位 {fanPresent ?? "—"} / 槽位 {fanCount ?? "—"}
                  </dd>
                  {stackMembers > 1 && (
                    <>
                      <dt>堆叠</dt>
                      <dd className="mono">
                        {stackType} · {stackMembers} 成员
                      </dd>
                    </>
                  )}
                  <dt>告警</dt>
                  <dd className="mono">
                    {alarmUnevaluated ? (
                      <span
                        tabIndex={0}
                        role="note"
                        className="drawer-ne-badge"
                        title="活跃告警未评估，不得当作正常"
                      >
                        N/E · 未评估
                      </span>
                    ) : (
                      <span>
                        活跃 {alarmText(card?.alarms)} · 24h 日志 {card?.alarms?.log_24h ?? "—"} 条
                      </span>
                    )}
                  </dd>
                  <dt>NTP 时钟</dt>
                  <dd className="mono">
                    {card?.ntp_synchronized === null || card?.ntp_synchronized === undefined
                      ? "—"
                      : card.ntp_synchronized
                        ? "已同步"
                        : "未同步"}
                    {clockUnreliable && (
                      <span
                        tabIndex={0}
                        role="note"
                        className="ov-clk-tag"
                        style={{ marginLeft: 8 }}
                        title="时钟不可靠（NTP 未对齐，不采信设备时间）"
                        data-tip="时钟不可靠（NTP 未对齐，不采信设备时间）"
                      >
                        时钟不可靠
                      </span>
                    )}
                  </dd>
                  <dt>配置备份</dt>
                  <dd className="mono">
                    {card?.backup.label ?? (card?.backup.collected ? "已备份" : "—")} · {bytes(card?.backup.bytes)}
                  </dd>
                </dl>
              </section>

              <section className="drawer-sec">
                <div className="drawer-sec-hd">
                  <span>04 / 接口与端口原始误码</span>
                  <span className="mono muted">
                    UP {iface?.up ?? "—"}/{iface?.total ?? "—"}
                  </span>
                </div>
                {card && <PortStrip card={card} slots={32} />}
                <div className="drawer-if-meta mono">
                  <span>
                    Down {iface?.down ?? "—"} · Admin {iface?.admin_down ?? "—"}
                  </span>
                  {errSum === null ? (
                    <span className="muted">原始误码 —（未上报）</span>
                  ) : errSum === 0 ? (
                    <span className="muted">原始误码 0（IN 0 / OUT 0）</span>
                  ) : (
                    <span
                      className="ov-err"
                      title="物理端口原始误码计数，仅作遥测提示，不定 P 级、不扣分"
                    >
                      原始误码 {num(errSum)}（IN {num(iface?.error_in_sum)} / OUT {num(iface?.error_out_sum)} · 不定级）
                    </span>
                  )}
                </div>
              </section>

              <section className="drawer-sec">
                <div className="drawer-sec-hd">
                  <span>05 / 14 日趋势</span>
                  <span className="mono muted">
                    {trendPoints.length
                      ? `${shortDate(trendPoints[0].date)} → ${shortDate(trendPoints[trendPoints.length - 1].date)}`
                      : "—"}
                  </span>
                </div>
                {trend.error ? (
                  <div className="drawer-hint row">
                    <span className="muted">趋势读取失败</span>
                    <button type="button" className="btn" onClick={trend.retry}>
                      重试
                    </button>
                  </div>
                ) : trendPoints.length > 0 ? (
                  <div className="drawer-14d-wrap">
                    <div className="drawer-14d">
                      {trendPoints.map((p) => {
                        const st = asStatus(p.status);
                        return (
                          <span
                            key={p.date}
                            className="drawer-14d-cell"
                            data-s={st}
                            title={`${p.date} · ${STATUS_LABEL[st]} · 设备分 ${p.device_score ?? "未评估"} · CPU ${pct(p.cpu)} · MEM ${pct(p.memory)}`}
                          />
                        );
                      })}
                    </div>
                    <div className="drawer-sparks">
                      <div>
                        <span className="label">CPU %</span>
                        <Sparkline values={trendPoints.map((p) => p.cpu)} color="var(--signal)" max={100} height={28} />
                      </div>
                      <div>
                        <span className="label">MEM %</span>
                        <Sparkline values={trendPoints.map((p) => p.memory)} color="var(--st-info)" max={100} height={28} />
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="drawer-hint muted">暂无 14 日历史趋势</div>
                )}
              </section>
            </>
          )}
        </div>
      </div>
    </dialog>
  );
}
