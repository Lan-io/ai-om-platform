import { Suspense, lazy } from "react";
import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import { Loader } from "./components/ui";
import { ROUTER_BASENAME } from "./api/client";
import { DeckProvider } from "./state";
import Gate from "./pages/Gate";
import Landing from "./pages/Landing";

const Overview = lazy(() => import("./pages/Overview"));
const Fleet = lazy(() => import("./pages/Fleet"));
const Risks = lazy(() => import("./pages/Risks"));
const Timeline = lazy(() => import("./pages/Timeline"));
const Operations = lazy(() => import("./pages/Operations"));
const Device = lazy(() => import("./pages/Device"));
const Architecture = lazy(() => import("./pages/Architecture"));

function NotFound() {
  return (
    <div className="loader">
      <span className="label">404 · ROUTE NOT FOUND</span>
      <Link to="/home" className="btn">
        返回首页
      </Link>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter basename={ROUTER_BASENAME}>
      <DeckProvider>
        <Suspense fallback={<Loader text="加载模块" />}>
          <Routes>
            <Route path="/" element={<Gate />} />
            <Route path="/home" element={<Landing />} />
            <Route path="/deck" element={<Overview />} />
            <Route path="/deck/fleet" element={<Fleet />} />
            <Route path="/deck/risks" element={<Risks />} />
            <Route path="/deck/timeline" element={<Timeline />} />
            <Route path="/deck/ops" element={<Operations />} />
            <Route path="/deck/device/:id" element={<Device />} />
            <Route path="/deck/arch" element={<Architecture />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        </Suspense>
      </DeckProvider>
    </BrowserRouter>
  );
}
