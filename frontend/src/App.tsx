import { Suspense, lazy } from "react";
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Loader } from "./components/ui";
import { ROUTER_BASENAME } from "./api/client";
import { DeckProvider } from "./state";

const Overview = lazy(() => import("./pages/Overview"));
const Fleet = lazy(() => import("./pages/Fleet"));
const Risks = lazy(() => import("./pages/Risks"));
const Timeline = lazy(() => import("./pages/Timeline"));
const Operations = lazy(() => import("./pages/Operations"));
const Device = lazy(() => import("./pages/Device"));
const Architecture = lazy(() => import("./pages/Architecture"));
const Backups = lazy(() => import("./pages/Backups"));
const Wall = lazy(() => import("./wall/Wall"));

function RedirectToDeck() {
  const location = useLocation();
  return <Navigate to={{ pathname: "/deck", search: location.search }} replace />;
}

function NotFound() {
  return (
    <div className="loader">
      <span className="label">404 · ROUTE NOT FOUND</span>
      <Link to="/deck" className="btn">
        返回总览
      </Link>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter basename={ROUTER_BASENAME}>
      <DeckProvider>
        <Routes>
          <Route
            path="/wall"
            element={
              <Suspense fallback={<div style={{ position: "fixed", inset: 0, background: "var(--bg-sunk)" }} />}>
                <Wall />
              </Suspense>
            }
          />
          <Route
            path="*"
            element={
              <Suspense fallback={<Loader text="加载模块" />}>
                <Routes>
                  <Route path="/" element={<RedirectToDeck />} />
                  <Route path="/home" element={<RedirectToDeck />} />
                  <Route path="/deck" element={<Overview />} />
                  <Route path="/deck/fleet" element={<Fleet />} />
                  <Route path="/deck/risks" element={<Risks />} />
                  <Route path="/deck/timeline" element={<Timeline />} />
                  <Route path="/deck/ops" element={<Operations />} />
                  <Route path="/deck/device/:id" element={<Device />} />
                  <Route path="/deck/backups" element={<Backups />} />
                  <Route path="/deck/arch" element={<Architecture />} />
                  <Route path="*" element={<NotFound />} />
                </Routes>
              </Suspense>
            }
          />
        </Routes>
      </DeckProvider>
    </BrowserRouter>
  );
}
