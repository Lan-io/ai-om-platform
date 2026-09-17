import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Shell } from "./components/Shell";
import { DashboardPage } from "./pages/Dashboard";
import { DayInspectionPage } from "./pages/DayInspection";
import { DeviceDetailPage } from "./pages/DeviceDetail";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Shell />}>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/day" element={<DayInspectionPage />} />
          <Route path="/device" element={<DeviceDetailPage />} />
          <Route path="/device/:deviceId" element={<DeviceDetailPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
