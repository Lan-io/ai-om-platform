import type { DayRow, FleetPayload } from "../api/types";
import { buildOverviewModel } from "./model";

export function OverviewScene({
  fleet,
  dayRow,
  shortNames,
}: {
  fleet: FleetPayload;
  dayRow: DayRow | undefined;
  shortNames: Map<string, string>;
}) {
  const analysis = fleet.analysis;
  if (!analysis) return null;

  const model = buildOverviewModel(fleet, analysis, dayRow, shortNames);

  return (
    <div className="wall-overview">
      <svg className="wall-watermark" viewBox="0 0 64 64" aria-hidden="true">
        <path d="M26.65 10.66A22 22 0 1 0 51.66 41.88A20 20 0 1 1 26.65 10.66Z" fill="currentColor" />
      </svg>

      <div className="wall-kpis">
        <div className="wall-kpi">
          <span className="wall-kpi-label">今晚巡检</span>
          <div className="wall-kpi-num-row">
            <span className="wall-kpi-num">{model.inspectedCount}</span>
          </div>
          <div className="wall-kpi-sub">
            {model.vendorBreakdown
              ? model.vendorBreakdown.map((v) => (
                  <span key={v.name} className="wall-kpi-sub-item">
                    {v.name}
                    <strong className="wall-data">{v.count}</strong>
                  </span>
                ))
              : <span>共 {model.inspectedCount} 台</span>}
          </div>
        </div>

        <div className="wall-kpi">
          <span className="wall-kpi-label">健康设备</span>
          <div className="wall-kpi-num-row">
            <span className="wall-kpi-num">{model.healthyDevices}</span>
          </div>
          <div className="wall-kpi-sub">
            <span className="wall-kpi-sub-item">
              <i className="wall-dot" style={{ background: "var(--st-healthy)" }} />
              健康率
              <strong className="wall-data">
                {model.healthyRate === null ? "—" : `${model.healthyRate}%`}
              </strong>
            </span>
          </div>
        </div>

        <div className="wall-kpi">
          <span className="wall-kpi-label">需要处理</span>
          <div className="wall-kpi-num-row">
            <span className="wall-kpi-num" style={{ color: model.needsAttentionColor }}>
              {model.needsAttentionCount}
            </span>
            {model.collectFailedCount > 0 ? (
              <span className="wall-kpi-aside">
                <i className="wall-dot" style={{ background: "var(--st-failed)" }} />
                其中 <strong className="wall-data">{model.collectFailedCount}</strong> 台采集失败
              </span>
            ) : null}
          </div>
          <div className="wall-kpi-sub">
            {model.severityCounts.length > 0 ? (
              model.severityCounts.map((s) => (
                <span key={s.level} className="wall-kpi-sub-item">
                  <i className="wall-dot" style={{ background: s.color }} />
                  {s.level}
                  <strong className="wall-data">{s.count}</strong>
                </span>
              ))
            ) : (
              <span>无 P0–P2 风险</span>
            )}
          </div>
        </div>
      </div>

      <p className="wall-verdict">
        {model.verdictSegments.map((seg, idx) =>
          seg.color ? (
            <span key={idx} style={{ color: seg.color }}>
              {seg.text}
            </span>
          ) : (
            <span key={idx}>{seg.text}</span>
          ),
        )}
      </p>

      <div className="wall-chain">
        {model.steps.map((step) => (
          <div
            key={step.key}
            className={`wall-chain-step${step.done ? " is-done" : ""}${step.isLast ? " is-last" : ""}`}
          >
            <i className="wall-chain-pt" aria-hidden="true" />
            <span className="wall-chain-time">
              <span>{step.time}</span>
              {step.planned ? <span className="wall-plan-tag">计划</span> : null}
            </span>
            <span className="wall-chain-desc">{step.label}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
