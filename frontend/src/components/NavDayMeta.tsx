import { formatNullableCount } from "../dashboard/format";
import { sidebarDayLine } from "../dashboard/density";
import { useCockpit } from "../nav/cockpit";

export function NavDayMeta() {
  const { overview, loading, error } = useCockpit();

  if (loading) {
    return <p className="nav-meta">加载中…</p>;
  }
  if (error || !overview) {
    return <p className="nav-meta">当日 —</p>;
  }

  return (
    <div className="nav-meta">
      <p>{sidebarDayLine(overview)}</p>
      <p>清单 {formatNullableCount(overview.counts.inventory_total)} 台</p>
    </div>
  );
}
