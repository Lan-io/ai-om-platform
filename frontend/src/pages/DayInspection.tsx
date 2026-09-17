import { ApiHealth } from "../components/ApiHealth";

export function DayInspectionPage() {
  return (
    <section>
      <h1 className="page-title">当日巡检</h1>
      <p className="page-note">待 P5T8。本页不做筛选、设备列表或风险明细。</p>
      <ApiHealth />
    </section>
  );
}
