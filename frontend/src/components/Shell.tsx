import { NavLink, Outlet } from "react-router-dom";

const links = [
  { to: "/", label: "态势", end: true },
  { to: "/day", label: "当日巡检", end: false },
  { to: "/device", label: "设备详情", end: false },
];

export function Shell() {
  return (
    <div className="app-shell">
      <nav className="app-nav" aria-label="工作台">
        <p className="app-brand">AI-OM</p>
        <ul className="app-nav-list">
          {links.map((link) => (
            <li key={link.to}>
              <NavLink to={link.to} end={link.end}>
                {link.label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <main className="app-main">
        <Outlet />
      </main>
    </div>
  );
}
