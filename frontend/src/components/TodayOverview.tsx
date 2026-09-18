import { formatNullableCount, isMissingDay, MISSING_DAY_COPY } from "../dashboard/format";
import { cellStatusClass, statusLabel } from "../dashboard/status";
import type { OverviewPayload } from "../api/types";

type Props = {
  overview: OverviewPayload;
};

export function TodayOverview({ overview }: Props) {
  const missing = isMissingDay(overview.day_status, overview.data_present);
  const counts = overview.counts;

  return (
    <section className="panel">
      <h2>今日概览</h2>
      <p className="overview-line">
        <span>{overview.date}</span>
        <span
          className={`status-chip ${cellStatusClass(overview.day_status)}`}
          title={overview.day_status}
        >
          {statusLabel(overview.day_status)}
        </span>
        <code className="status-code">{overview.day_status}</code>
      </p>
      {missing ? <p className="overview-missing">{MISSING_DAY_COPY}</p> : null}
      <p className="overview-counts">
        已采 {formatNullableCount(counts.attempted)}
        {" / "}
        已巡检 {formatNullableCount(counts.inspected)}
        {" / "}
        失败 {formatNullableCount(counts.failed)}
        {" / "}
        未跑 {formatNullableCount(counts.not_run)}
        {" / "}
        高风险(P0–P2) {formatNullableCount(counts.high_risk)}
        {" / "}
        提示(P3) {formatNullableCount(counts.info)}
      </p>
    </section>
  );
}
