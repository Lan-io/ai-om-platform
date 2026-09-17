import { type ChangeEvent } from "react";
import { NavLink, Outlet, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { isIsoDate, withDate } from "../nav/date";
import { NavDayMeta } from "./NavDayMeta";
import { NavMatrixFilters } from "./NavMatrixFilters";

export function Shell() {
  const [params] = useSearchParams();
  const date = params.get("date");
  const dateValue = isIsoDate(date) ? date : "";
  const location = useLocation();
  const navigate = useNavigate();
  const onDevice = location.pathname.startsWith("/device");

  function onDateChange(event: ChangeEvent<HTMLInputElement>) {
    const next = event.target.value;
    const nextParams = new URLSearchParams(params);
    if (isIsoDate(next)) {
      nextParams.set("date", next);
    } else {
      nextParams.delete("date");
    }
    const query = nextParams.toString();
    navigate(`${location.pathname}${query ? `?${query}` : ""}`);
  }

  return (
    <div className="app-shell">
      <nav className="app-nav" aria-label="工作台">
        <p className="app-brand">AI-OM</p>
        <label className="date-field">
          日期
          <input
            type="date"
            value={dateValue}
            onChange={onDateChange}
            aria-label="查看日期"
          />
        </label>
        <NavDayMeta />
        <NavMatrixFilters />
        <ul className="app-nav-list">
          <li>
            <NavLink to={withDate("/", date)} end>
              态势
            </NavLink>
          </li>
          <li>
            <NavLink to={withDate("/day", date)}>当日巡检</NavLink>
          </li>
          <li>
            {onDevice ? (
              <span className="nav-current">设备详情</span>
            ) : (
              <span className="nav-disabled">从矩阵或当日表点入</span>
            )}
          </li>
        </ul>
      </nav>
      <main className="app-main">
        <Outlet />
      </main>
    </div>
  );
}
