import { Link } from "react-router-dom";
import type { DayDevice } from "../api/types";
import { cellStatusClass, deviceHref, statusLabel } from "../dashboard/status";
import { backupLabel, dashIfMissing, deviceName, resourceLabel } from "../day/format";

type Props = {
  devices: DayDevice[];
  date: string | null;
  emptyCopy: string;
};

export function DayDeviceTable({ devices, date, emptyCopy }: Props) {
  if (devices.length === 0) {
    return <p className="muted-copy">{emptyCopy}</p>;
  }

  return (
    <div className="day-table-wrap">
      <div className="day-table-head" role="row">
        <span>设备</span>
        <span>状态</span>
        <span>级别</span>
        <span>CPU / 内存</span>
        <span>备份</span>
      </div>
      <ul className="day-table">
        {devices.map((device) => {
          const status = device.status || "no_data";
          return (
            <li key={device.device_id}>
              <Link
                className="day-row"
                to={deviceHref(device.device_id, date || device.date)}
              >
                <span>{deviceName(device)}</span>
                <span>
                  <span
                    className={`status-chip ${cellStatusClass(status)}`}
                    title={status}
                  >
                    {statusLabel(status)}
                  </span>
                </span>
                <span>{dashIfMissing(device.risk_level)}</span>
                <span>{resourceLabel(device)}</span>
                <span>{backupLabel(device)}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
