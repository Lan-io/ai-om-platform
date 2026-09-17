import {
  latestDataDate,
  uniqueSorted,
} from "../dashboard/density";
import { useCockpit } from "../nav/cockpit";

export function NavMatrixFilters() {
  const { history, filters, toggleSite, toggleRole, jumpToDate, loading } = useCockpit();
  const sites = uniqueSorted((history?.devices ?? []).map((device) => device.site));
  const roles = uniqueSorted((history?.devices ?? []).map((device) => device.role));
  const latest = history ? latestDataDate(history) : null;

  return (
    <div className="nav-filters">
      <div className="nav-filter-group">
        <h3>站点</h3>
        {loading ? <p className="muted-copy">—</p> : null}
        {!loading && sites.length === 0 ? <p className="muted-copy">—</p> : null}
        {sites.map((site) => (
          <label key={site}>
            <input
              type="checkbox"
              checked={filters.sites.includes(site)}
              onChange={() => toggleSite(site)}
            />
            {site}
          </label>
        ))}
      </div>
      <div className="nav-filter-group">
        <h3>角色</h3>
        {!loading && roles.length === 0 ? <p className="muted-copy">—</p> : null}
        {roles.map((role) => (
          <label key={role}>
            <input
              type="checkbox"
              checked={filters.roles.includes(role)}
              onChange={() => toggleRole(role)}
            />
            {role}
          </label>
        ))}
      </div>
      {latest ? (
        <button type="button" className="nav-latest" onClick={() => jumpToDate(latest)}>
          最近有数据的一天
          <span>{latest}</span>
        </button>
      ) : (
        <p className="muted-copy">最近有数据的一天 —</p>
      )}
    </div>
  );
}
