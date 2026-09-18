import { cellStatusClass, statusLabel } from "../dashboard/status";
import {
  collectStateLabel,
  formatNullableCount,
  isMissingDeviceDay,
  MISSING_DAY_COPY,
  parseWarningCount,
  parseWarningSummary,
  profileStatusLabel,
  riskEventCount,
} from "../device/format";
import type { DeviceDayPayload } from "../api/types";

type Props = {
  device: DeviceDayPayload;
};

export function DeviceDayStatus({ device }: Props) {
  const missing = isMissingDeviceDay(device.status);
  const warningCount = parseWarningCount(device);
  const warningSummary = parseWarningSummary(device);

  return (
    <section className="panel">
      <h2>当日状态</h2>
      <p className="overview-line">
        <span>{device.date}</span>
        <span
          className={`status-chip ${cellStatusClass(device.status)}`}
          title={device.status}
        >
          {statusLabel(device.status)}
        </span>
        <code className="status-code">{device.status}</code>
      </p>
      {missing ? <p className="overview-missing">{MISSING_DAY_COPY}</p> : null}
      <p className="overview-counts">
        采集 {collectStateLabel(device)}
        {" / "}
        basic {profileStatusLabel(device.basic_status)}
        {" / "}
        standard {profileStatusLabel(device.standard_status)}
      </p>
      <p className="overview-counts">
        解析提示 {warningCount} 条
        {" / "}
        风险级别 {device.risk_level || "—"}
      </p>
      {warningCount > 0 ? (
        <p className="muted-copy">解析摘要 {warningSummary}</p>
      ) : (
        <p className="muted-copy">无解析提示；解析提示不是 0 风险。</p>
      )}
      {missing ? (
        <p className="muted-copy">缺日不等于健康；风险计数为 — 不是 0。</p>
      ) : (
        <p className="muted-copy">
          采集失败不等于设备风险。风险条数{" "}
          {formatNullableCount(riskEventCount(device))}
        </p>
      )}
    </section>
  );
}
