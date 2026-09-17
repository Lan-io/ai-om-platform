import { DISPLAY_STATUSES, cellStatusClass, statusLabel } from "../dashboard/status";

type Props = {
  statusCounts: Record<string, number>;
};

export function HealthDistribution({ statusCounts }: Props) {
  const total = DISPLAY_STATUSES.reduce(
    (sum, status) => sum + (statusCounts[status] ?? 0),
    0,
  );

  return (
    <section className="panel">
      <h2>健康分布</h2>
      {total === 0 ? (
        <p className="muted-copy">无分布</p>
      ) : (
        <div
          className="status-bar"
          role="img"
          aria-label="当日状态堆叠"
        >
          {DISPLAY_STATUSES.map((status) => {
            const count = statusCounts[status] ?? 0;
            if (count === 0) {
              return null;
            }
            return (
              <span
                key={status}
                className={`status-bar-seg ${cellStatusClass(status)}`}
                style={{ flexGrow: count, flexBasis: 0 }}
                title={`${statusLabel(status)} ${count}`}
              />
            );
          })}
        </div>
      )}
      <ul className="status-legend">
        {DISPLAY_STATUSES.map((status) => (
          <li key={status}>
            <span className={`legend-swatch ${cellStatusClass(status)}`} />
            {statusLabel(status)} {statusCounts[status] ?? 0}
          </li>
        ))}
      </ul>
    </section>
  );
}
