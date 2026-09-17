import { BrowserRouter, Navigate, Route, Routes, useSearchParams } from "react-router-dom";
import { Shell } from "./components/Shell";
import { CockpitProvider } from "./nav/cockpit";
import { dashboardHref } from "./nav/date";
import { DashboardPage } from "./pages/Dashboard";
import { DayInspectionPage } from "./pages/DayInspection";
import { DeviceDetailPage } from "./pages/DeviceDetail";

function RedirectHome() {
  const [params] = useSearchParams();
  return <Navigate to={dashboardHref(params.get("date"))} replace />;
}

function AppRoutes() {
  return (
    <CockpitProvider>
      <Routes>
        <Route element={<Shell />}>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/day" element={<DayInspectionPage />} />
          <Route path="/device" element={<DeviceDetailPage />} />
          <Route path="/device/:deviceId" element={<DeviceDetailPage />} />
          <Route path="*" element={<RedirectHome />} />
        </Route>
      </Routes>
    </CockpitProvider>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  );
}
