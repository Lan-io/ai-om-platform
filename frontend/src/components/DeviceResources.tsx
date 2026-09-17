import { formatNullablePercent } from "../device/format";
import type { DeviceDayPayload } from "../api/types";

type Props = {
  device: DeviceDayPayload;
};

export function DeviceResources({ device }: Props) {
  return (
    <section className="panel">
      <h2>资源</h2>
      <p className="resource-row">
        <span>CPU {formatNullablePercent(device.cpu_percent)}</span>
        <span>内存 {formatNullablePercent(device.memory_percent)}</span>
      </p>
    </section>
  );
}
