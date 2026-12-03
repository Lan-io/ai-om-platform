import { useCallback, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { DeviceCard, FleetPayload, RiskRow } from "../api/types";
import { SEV_COLOR } from "../lib/fleet";
import { codeLabel } from "../lib/status";
import { buildP3Summary, extractRiskEvidence, sortP0P2Risks, vendorLabel } from "./model";

type CardStage = 0 | 1 | 2;

export function RisksScene({
  fleet,
  shortNames,
}: {
  fleet: FleetPayload;
  shortNames: Map<string, string>;
}) {
  const analysis = fleet.analysis;
  const p0p2 = useMemo(() => sortP0P2Risks(analysis?.risks), [analysis?.risks]);
  const p3 = useMemo(() => buildP3Summary(analysis?.risks), [analysis?.risks]);
  const deviceMap = useMemo(
    () => new Map(fleet.devices.map((d) => [d.device_id, d])),
    [fleet.devices],
  );

  if (!analysis) return null;

  const resetKey = `${fleet.date}::${analysis.generated_at ?? ""}::${p0p2.length}`;
  return (
    <RisksBoard
      key={resetKey}
      p0p2={p0p2}
      p3={p3}
      deviceMap={deviceMap}
      shortNames={shortNames}
    />
  );
}

function RisksBoard({
  p0p2,
  p3,
  deviceMap,
  shortNames,
}: {
  p0p2: RiskRow[];
  p3: ReturnType<typeof buildP3Summary>;
  deviceMap: Map<string, DeviceCard>;
  shortNames: Map<string, string>;
}) {
  const [stages, setStages] = useState<Record<number, CardStage>>({});
  const [capTwo, setCapTwo] = useState(false);
  const cardRefs = useRef<(HTMLElement | null)[]>([]);

  const baseLimit = p0p2.length > 4 ? 3 : p0p2.length;
  const maxCards = capTwo && baseLimit > 2 ? 2 : baseLimit;
  const visible = p0p2.slice(0, maxCards);
  const hiddenCount = p0p2.length - visible.length;
  const slotCount = visible.length + (hiddenCount > 0 ? 1 : 0);
  const isCapTwoLayout = capTwo && hiddenCount > 0;
  const twoRows = !isCapTwoLayout && slotCount > 2;
  const isTall = slotCount <= 2 || isCapTwoLayout;

  const checkOverflow = useCallback(() => {
    let nextStages: Record<number, CardStage> | null = null;
    let needCapTwo = false;

    visible.forEach((risk, idx) => {
      const el = cardRefs.current[idx];
      if (!el) return;
      if (el.scrollHeight <= el.clientHeight && el.scrollWidth <= el.clientWidth) return;

      const cur = stages[idx] ?? 0;
      const card = deviceMap.get(risk.device_id);
      const hasEvidence = extractRiskEvidence(risk, card).length > 0;
      const hasImpact = !hasEvidence && Boolean(risk.impact);

      if (cur === 0) {
        nextStages = { ...(nextStages ?? stages), [idx]: 1 };
      } else if (cur === 1 && hasImpact) {
        nextStages = { ...(nextStages ?? stages), [idx]: 2 };
      } else if (!capTwo && baseLimit > 2) {
        needCapTwo = true;
      }
    });

    if (nextStages) {
      setStages(nextStages);
    } else if (needCapTwo) {
      setCapTwo(true);
    }
  }, [visible, stages, deviceMap, capTwo, baseLimit]);

  useLayoutEffect(() => {
    checkOverflow();
    let cancelled = false;
    const fonts = typeof document !== "undefined" ? document.fonts : undefined;
    if (fonts?.ready) {
      fonts.ready.then(() => {
        if (!cancelled) checkOverflow();
      });
    }
    return () => {
      cancelled = true;
    };
  }, [checkOverflow]);

  const maxChips = 4;
  const visibleP3 = p3.groups.slice(0, maxChips);
  const restP3Count = p3.groups.slice(maxChips).reduce((s, g) => s + g.count, 0);

  return (
    <div className="wall-risks">
      {p0p2.length === 0 ? (
        <div className="wall-state">
          <div className="wall-state-title">今晚无 P0–P2 需要处理</div>
          <div className="wall-state-sub">所有已巡检设备均未触发阻塞或重要告警</div>
        </div>
      ) : (
        <div
          className={`wall-risk-cards${twoRows ? " is-two-rows" : ""}${isCapTwoLayout ? " is-cap-two" : ""}`}
        >
          {visible.map((r, idx) => {
            const sev = (r.severity ?? "P1").toUpperCase();
            const color = SEV_COLOR[sev] ?? "var(--st-warning)";
            const card = deviceMap.get(r.device_id);
            const shortName = shortNames.get(r.device_id) ?? r.hostname ?? r.device_id;
            const host = r.hostname ?? card?.hostname ?? r.device_id;
            const ip = r.management_ip ?? card?.management_ip ?? "—";
            const vendor = vendorLabel(r.vendor ?? card?.vendor);
            const stage = stages[idx] ?? 0;
            const problemText = stage >= 1 ? codeLabel(r.code) : (r.problem ?? codeLabel(r.code));
            const evidence = extractRiskEvidence(r, card);
            const showImpact = evidence.length === 0 && stage < 2 && Boolean(r.impact);

            return (
              <article
                key={`${r.device_id}-${r.code ?? idx}`}
                ref={(el) => {
                  cardRefs.current[idx] = el;
                }}
                className={`wall-risk-card${isTall ? " is-tall" : ""}`}
                style={{ borderColor: color }}
              >
                <div className="wall-risk-hd">
                  <span className="wall-lv" style={{ background: color }}>
                    {sev}
                  </span>
                  <span className="wall-risk-dev">{shortName}</span>
                </div>
                <div className="wall-risk-host">
                  {host} · {ip} · {vendor}
                </div>
                <p className="wall-risk-what">{problemText}</p>
                {evidence.length > 0 ? (
                  <div className="wall-risk-ev">
                    {evidence.map((ev) => (
                      <span key={ev.label}>
                        <strong>{ev.value}</strong>
                        {ev.label}
                      </span>
                    ))}
                  </div>
                ) : showImpact ? (
                  <p className="wall-risk-impact">{r.impact}</p>
                ) : null}
                <p className="wall-risk-todo">
                  <span>建议</span>
                  {r.recommendation ?? "见拂晓简报。"}
                </p>
              </article>
            );
          })}

          {hiddenCount > 0 ? (
            <div className="wall-risk-overflow">
              <div className="wall-risk-overflow-title">另有 {hiddenCount} 条，见拂晓简报</div>
              <div className="wall-risk-overflow-sub">
                共 {p0p2.length} 条 P0–P2，已按等级与主机名排序展示前 {visible.length} 条
              </div>
            </div>
          ) : null}
        </div>
      )}

      <div className="wall-p3-row">
        {p3.total === 0 ? (
          <span>无 P3 提示</span>
        ) : (
          <>
            <span>
              另有 <strong className="wall-data">{p3.total}</strong> 条 P3 提示，不影响健康率
            </span>
            {visibleP3.map((g) => (
              <span key={g.code} className="wall-chip">
                <i className="wall-dot" style={{ background: SEV_COLOR.P3 }} />
                {g.label} <span className="wall-data">{g.count}</span>
              </span>
            ))}
            {restP3Count > 0 ? (
              <span className="wall-chip">
                <i className="wall-dot" style={{ background: SEV_COLOR.P3 }} />
                其他 <span className="wall-data">{restP3Count}</span>
              </span>
            ) : null}
          </>
        )}
      </div>
    </div>
  );
}
