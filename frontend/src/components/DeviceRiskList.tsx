import { formatNullableCount } from "../device/format";
import type { DeviceDayPayload } from "../api/types";

type Props = {
  device: DeviceDayPayload;
};

function eventTitle(problem: string | null | undefined, code: string | null | undefined): string {
  if (problem) {
    return problem;
  }
  if (code) {
    return code;
  }
  return "—";
}

export function DeviceRiskList({ device }: Props) {
  const events =
    device.status === "no_data" || device.status === "not_run"
      ? null
      : (device.risks ?? null);
  const count = events === null ? null : events.length;

  return (
    <section className="panel">
      <h2>风险要点</h2>
      {events === null ? (
        <p className="muted-copy">风险条数 {formatNullableCount(count)}</p>
      ) : events.length === 0 ? (
        <p className="muted-copy">当日无风险条目</p>
      ) : (
        <ul className="risk-list">
          {events.map((event, index) => (
            <li key={`${event.code || "risk"}-${index}`} className="risk-row">
              <span className="risk-sev">{event.severity || "—"}</span>
              <span>{eventTitle(event.problem, event.code)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
