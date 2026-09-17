import { ApiHealth } from "../components/ApiHealth";

export function DashboardPage() {
  return (
    <section>
      <h1 className="page-title">态势</h1>
      <p className="page-note">待 P5T6。本页不做 14 日矩阵、今日态势或备份摘要。</p>
      <ApiHealth />
    </section>
  );
}
