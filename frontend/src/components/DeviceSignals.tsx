import {
  backupLabel,
  CLOCK_UNTRUSTED_COPY,
  formatNullableCount,
  ntpLabel,
  unresolvedDays,
} from "../device/format";
import type { DeviceDayPayload } from "../api/types";

type Props = {
  device: DeviceDayPayload;
  clockUntrusted: boolean;
};

export function DeviceSignals({ device, clockUntrusted }: Props) {
  return (
    <section className="panel">
      <h2>NTP / 备份 / 未恢复</h2>
      <p className="overview-counts">
        NTP {ntpLabel(device)}
        {" / "}
        备份 {backupLabel(device)}
        {" / "}
        连续未恢复 {formatNullableCount(unresolvedDays(device))} 天
      </p>
      {clockUntrusted ? (
        <p className="overview-missing">{CLOCK_UNTRUSTED_COPY}：趋势横轴只用采集日，不采信设备报时。</p>
      ) : null}
    </section>
  );
}
