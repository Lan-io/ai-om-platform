import { useParams } from "react-router-dom";
import { ApiHealth } from "../components/ApiHealth";

export function DeviceDetailPage() {
  const { deviceId } = useParams();
  const extra = deviceId
    ? `当前 id：${deviceId}。`
    : "路径 /device/<id> 留给后续票。";

  return (
    <section>
      <h1 className="page-title">设备详情</h1>
      <p className="page-note">
        待 P5T7。本页不做 CPU/内存趋势，不读单命令 JSON。{extra}
      </p>
      <ApiHealth />
    </section>
  );
}
