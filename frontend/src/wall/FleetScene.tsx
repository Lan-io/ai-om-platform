import { useCallback, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { FleetPayload } from "../api/types";
import { SEV_COLOR, STATUS_COLOR } from "../lib/fleet";
import { buildFleetModel, type FleetDensity, type FleetModel } from "./model";

export function FleetScene({
  fleet,
  shortNames,
  locked,
}: {
  fleet: FleetPayload;
  shortNames: Map<string, string>;
  locked: boolean;
}) {
  const analysis = fleet.analysis;
  const model = useMemo(
    () => (analysis ? buildFleetModel(fleet, analysis, shortNames, locked) : null),
    [fleet, analysis, shortNames, locked],
  );
  if (!model) return null;

  const resetKey = `${fleet.date}::${locked ? 1 : 0}::${fleet.devices.length}::${analysis?.generated_at ?? ""}`;
  return <FleetBoard key={resetKey} model={model} />;
}

function FleetBoard({ model }: { model: FleetModel }) {
  const [density, setDensity] = useState<FleetDensity>(model.initialDensity);
  const tiersRef = useRef<HTMLDivElement | null>(null);

  const downgradeIfOverflow = useCallback(() => {
    if (density === "summary") return;
    const container = tiersRef.current;
    if (!container) return;

    let overflow =
      container.scrollHeight > container.clientHeight ||
      container.scrollWidth > container.clientWidth;

    if (!overflow) {
      const tiles = container.querySelectorAll<HTMLElement>(".wall-tile");
      for (const tile of tiles) {
        if (tile.scrollHeight > tile.clientHeight || tile.scrollWidth > tile.clientWidth) {
          overflow = true;
          break;
        }
      }
    }

    if (overflow) {
      setDensity((prev) =>
        prev === "cards" ? "compact" : prev === "compact" ? "summary" : prev,
      );
    }
  }, [density]);

  useLayoutEffect(() => {
    downgradeIfOverflow();
    let cancelled = false;
    const fonts = typeof document !== "undefined" ? document.fonts : undefined;
    if (fonts?.ready) {
      fonts.ready.then(() => {
        if (!cancelled) downgradeIfOverflow();
      });
    }
    return () => {
      cancelled = true;
    };
  }, [downgradeIfOverflow]);

  const maxAbnormal = 12;
  const visibleAbnormal =
    model.abnormalTiles.length > maxAbnormal
      ? model.abnormalTiles.slice(0, maxAbnormal - 1)
      : model.abnormalTiles;
  const hiddenAbnormal = Math.max(0, model.abnormalTiles.length - visibleAbnormal.length);

  return (
    <div className="wall-fleet">
      {density === "summary" ? (
        <div className="wall-summary-wrap" ref={tiersRef}>
          <div className="wall-summary-rows">
            {model.tiers.map((tier) => (
              <div key={tier.key} className="wall-summary-row">
                <span className="wall-summary-tier">
                  {tier.label}（<span className="wall-data">{tier.counts.total}</span>）
                </span>
                <span className="wall-summary-cell">
                  <i className="wall-dot" style={{ background: STATUS_COLOR.healthy }} />
                  正常 <strong className="wall-data">{tier.counts.healthy}</strong>
                </span>
                <span className="wall-summary-cell">
                  <i className="wall-dot" style={{ background: SEV_COLOR.P3 }} />
                  提示 <strong className="wall-data">{tier.counts.p3}</strong>
                </span>
                <span className="wall-summary-cell">
                  <i className="wall-dot" style={{ background: SEV_COLOR.P2 }} />
                  P2 <strong className="wall-data">{tier.counts.p2}</strong>
                </span>
                <span className="wall-summary-cell">
                  <i className="wall-dot" style={{ background: SEV_COLOR.P1 }} />
                  P1 <strong className="wall-data">{tier.counts.p1}</strong>
                </span>
                <span className="wall-summary-cell">
                  <i className="wall-dot" style={{ background: SEV_COLOR.P0 }} />
                  P0 <strong className="wall-data">{tier.counts.p0}</strong>
                </span>
                <span className="wall-summary-cell">
                  <i className="wall-dot" style={{ background: STATUS_COLOR.collect_failed }} />
                  失败 <strong className="wall-data">{tier.counts.collectFailed}</strong>
                </span>
                <span className="wall-summary-cell">
                  <i className="wall-dot" style={{ background: STATUS_COLOR.parse_warning }} />
                  待确认 <strong className="wall-data">{tier.counts.parseWarning}</strong>
                </span>
              </div>
            ))}
          </div>

          <div className="wall-summary-abn">
            <div className="wall-summary-abn-hd">
              异常设备（{model.abnormalTiles.length} 台）
            </div>
            {model.abnormalTiles.length === 0 ? (
              <div className="wall-state-sub" style={{ textAlign: "left" }}>
                当前无异常设备
              </div>
            ) : (
              <div className="wall-summary-abn-grid">
                {visibleAbnormal.map((t) => (
                  <div
                    key={t.deviceId}
                    className="wall-tile"
                    style={t.bordered ? { borderColor: t.color, borderWidth: "2px" } : undefined}
                  >
                    <div className="wall-tile-hd">
                      <span className="wall-tile-nm">{t.shortName}</span>
                      <i className="wall-dot" style={{ background: t.color }} />
                    </div>
                    <span className="wall-tile-md">{t.vendorModel}</span>
                    {t.reason ? (
                      <span className="wall-tile-why" style={{ color: t.color }}>
                        {t.reason}
                      </span>
                    ) : null}
                  </div>
                ))}
                {hiddenAbnormal > 0 ? (
                  <div className="wall-tile">
                    <span className="wall-tile-nm">另有 {hiddenAbnormal} 台异常</span>
                    <span className="wall-tile-md">见拂晓简报</span>
                  </div>
                ) : null}
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="wall-fleet-tiers" ref={tiersRef}>
          {model.tiers.map((tier) => {
            const cols = density === "compact" ? 8 : tier.columns;
            return (
              <div key={tier.key} className="wall-tier">
                <div className="wall-tier-name">
                  <strong>{tier.label}</strong>
                  <span className="wall-data">{tier.counts.total} 台</span>
                </div>
                <div className={`wall-tiles wall-tiles-cols-${cols}`}>
                  {tier.tiles.map((t) => (
                    <div
                      key={t.deviceId}
                      className={`wall-tile${density === "compact" ? " is-compact" : ""}`}
                      style={t.bordered ? { borderColor: t.color, borderWidth: "2px" } : undefined}
                    >
                      <div className="wall-tile-hd">
                        <span className="wall-tile-nm">{t.shortName}</span>
                        <i className="wall-dot" style={{ background: t.color }} />
                      </div>
                      {density === "cards" ? (
                        <>
                          <span className="wall-tile-md">{t.vendorModel}</span>
                          {t.reason ? (
                            <span className="wall-tile-why" style={{ color: t.color }}>
                              {t.reason}
                            </span>
                          ) : null}
                        </>
                      ) : t.isAbnormal && t.reason ? (
                        <span className="wall-tile-why" style={{ color: t.color }}>
                          {t.reason}
                        </span>
                      ) : null}
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}

      <div className="wall-legend">
        <span className="wall-legend-item">
          <i className="wall-dot" style={{ background: STATUS_COLOR.healthy }} />
          正常
        </span>
        <span className="wall-legend-item">
          <i className="wall-dot" style={{ background: SEV_COLOR.P3 }} />
          P3 提示（仍算健康）
        </span>
        <span className="wall-legend-item">
          <i className="wall-dot" style={{ background: SEV_COLOR.P2 }} />
          P2
        </span>
        <span className="wall-legend-item">
          <i className="wall-dot" style={{ background: SEV_COLOR.P1 }} />
          P1
        </span>
        <span className="wall-legend-item">
          <i className="wall-dot" style={{ background: SEV_COLOR.P0 }} />
          P0
        </span>
        {model.extraLegend.map((item) => (
          <span key={item.label} className="wall-legend-item">
            <i className="wall-dot" style={{ background: item.color }} />
            {item.label}
          </span>
        ))}
      </div>
    </div>
  );
}
