import { Link } from "react-router-dom";
import { MISSING_DAY_COPY } from "../dashboard/format";
import { deviceHref, statusLabel } from "../dashboard/status";
import type { AttentionItem } from "../api/types";

type Props = {
  items: AttentionItem[];
  missingDay: boolean;
};

export function AttentionList({ items, missingDay }: Props) {
  return (
    <section className="panel">
      <h2>需关注</h2>
      {items.length === 0 ? (
        <p className="muted-copy">
          {missingDay ? MISSING_DAY_COPY : "无 P0–P2 或采集失败设备"}
        </p>
      ) : (
        <ul className="attention-list attention-scroll">
          {items.map((item) => (
            <li key={`${item.device_id}-${item.date}`}>
              <Link className="attention-row" to={deviceHref(item.device_id, item.date)}>
                <span>{item.hostname || item.device_id}</span>
                <span>{statusLabel(item.status)}</span>
                <span>{item.risk_level || "—"}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
