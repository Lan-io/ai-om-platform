import {
  backupLabel,
  clockLabel,
  CLOCK_UNTRUSTED_COPY,
  deviceRecordedTimeLabel,
  ntpLabel,
  unresolvedDaysLabel,
} from "../device/format";
import type { DeviceDayPayload } from "../api/types";

type Props = {
  device: DeviceDayPayload;
  clockUntrusted: boolean;
};

export function DeviceSignals({ device, clockUntrusted }: Props) {
  const recorded = deviceRecordedTimeLabel(device);
  return (
    <section className="panel">
      <h2>NTP / 备份 / 未恢复</h2>
      <p className="overview-counts">
        时钟 {clockLabel(device)}
        {" / "}
        NTP {ntpLabel(device)}
        {" / "}
        备份 {backupLabel(device)}
        {" / "}
        连续未恢复 {unresolvedDaysLabel(device)}
      </p>
      {device.clock_note ? (
        <p className="muted-copy">{device.clock_note}</p>
      ) : null}
      {clockUntrusted ? (
        <p className="overview-missing">{CLOCK_UNTRUSTED_COPY}：趋势横轴只用采集日，不采信设备报时。</p>
      ) : (
        <p className="muted-copy">设备记录时间 {recorded}</p>
      )}
    </section>
  );
}
