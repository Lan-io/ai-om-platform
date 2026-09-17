import { dashIfMissing } from "../device/format";
import type { DeviceDayPayload } from "../api/types";

type Props = {
  device: DeviceDayPayload;
};

export function DeviceIdentity({ device }: Props) {
  const rows: Array<[string, string]> = [
    ["id", device.device_id],
    ["hostname", dashIfMissing(device.hostname)],
    ["IP", dashIfMissing(device.management_ip)],
    ["vendor", dashIfMissing(device.vendor)],
    ["role", dashIfMissing(device.role)],
    ["site", dashIfMissing(device.site)],
  ];

  return (
    <section className="panel">
      <h2>身份</h2>
      <dl className="identity-grid">
        {rows.map(([label, value]) => (
          <div key={label} className="identity-row">
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
