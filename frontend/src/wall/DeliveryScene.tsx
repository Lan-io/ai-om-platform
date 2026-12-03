import type { DayRow, FleetPayload } from "../api/types";
import { YexunMark } from "../components/YexunMark";
import { YexunWordmark } from "../components/YexunWordmark";
import { DELIVERY_PRINCIPLES, buildDeliverySteps } from "./model";

export function DeliveryScene({
  fleet,
  dayRow,
}: {
  fleet: FleetPayload;
  dayRow: DayRow | undefined;
}) {
  const steps = buildDeliverySteps(fleet, dayRow);

  return (
    <div className="wall-delivery">
      <svg className="wall-watermark" viewBox="0 0 64 64" aria-hidden="true">
        <path d="M26.65 10.66A22 22 0 1 0 51.66 41.88A20 20 0 1 1 26.65 10.66Z" fill="currentColor" />
      </svg>

      <div className="wall-night">
        {steps.map((step) => (
          <div
            key={step.key}
            className={`wall-job${step.isLast && step.done ? " is-last-done" : ""}`}
          >
            <span className="wall-job-time">
              <span>{step.time}</span>
              {step.planned ? <span className="wall-plan-tag">计划</span> : null}
            </span>
            <span className="wall-job-title">{step.title}</span>
            <div className="wall-job-desc">
              {step.lines.map((line) => (
                <span key={line}>{line}</span>
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="wall-promises">
        {DELIVERY_PRINCIPLES.map((p) => (
          <div key={p.title} className="wall-promise">
            <strong>{p.title}</strong>
            {p.body ? <span>{p.body}</span> : null}
          </div>
        ))}
      </div>

      <div className="wall-sign">
        <YexunMark size={84} />
        <YexunWordmark height={58} />
        <span className="wall-sign-slogan">
          夜里它巡，<em className="wall-sign-dawn">拂晓</em>你看。
        </span>
      </div>
    </div>
  );
}
