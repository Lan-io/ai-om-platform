import { useEffect, useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { ApiError, apiQuery, getJson } from "../api/client";
import type { DeviceDayPayload, DeviceHistoryPayload } from "../api/types";
import { DeviceDayStatus } from "../components/DeviceDayStatus";
import { DeviceIdentity } from "../components/DeviceIdentity";
import { DeviceResources } from "../components/DeviceResources";
import { DeviceRiskList } from "../components/DeviceRiskList";
import { DeviceSignals } from "../components/DeviceSignals";
import { DeviceTrendChart } from "../components/DeviceTrendChart";
import { isClockUntrusted } from "../device/clock";
import { NO_DEVICE_ID_COPY, UNKNOWN_DEVICE_COPY } from "../device/format";
import { alignHistoryPoints, anyClockUntrusted } from "../device/history";
import { dashboardHref, dayHref } from "../nav/date";

const HISTORY_DAYS = "14";

type DeviceState =
  | { kind: "no_id" }
  | { kind: "loading" }
  | { kind: "unknown" }
  | { kind: "error"; detail: string }
  | { kind: "ok"; device: DeviceDayPayload };

type HistoryState =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "error"; detail: string }
  | { kind: "ok"; payload: DeviceHistoryPayload };

export function DeviceDetailPage() {
  const { deviceId } = useParams();
  const [params] = useSearchParams();
  const date = params.get("date");
  const [deviceState, setDeviceState] = useState<DeviceState>(
    deviceId ? { kind: "loading" } : { kind: "no_id" },
  );
  const [historyState, setHistoryState] = useState<HistoryState>({ kind: "idle" });

  const devicePath = useMemo(() => {
    if (!deviceId) {
      return null;
    }
    return `/api/device/${encodeURIComponent(deviceId)}${apiQuery(date)}`;
  }, [deviceId, date]);

  const historyPath = useMemo(() => {
    if (!deviceId) {
      return null;
    }
    return `/api/device/${encodeURIComponent(deviceId)}/history${apiQuery(date, { days: HISTORY_DAYS })}`;
  }, [deviceId, date]);

  useEffect(() => {
    if (!devicePath) {
      setDeviceState({ kind: "no_id" });
      setHistoryState({ kind: "idle" });
      return;
    }
    let cancelled = false;
    setDeviceState({ kind: "loading" });
    setHistoryState({ kind: "idle" });

    async function loadDevice() {
      try {
        const device = await getJson<DeviceDayPayload>(devicePath as string);
        if (!cancelled) {
          setDeviceState({ kind: "ok", device });
        }
      } catch (err) {
        if (cancelled) {
          return;
        }
        if (err instanceof ApiError && err.code === "unknown_device") {
          setDeviceState({ kind: "unknown" });
          return;
        }
        const detail = err instanceof Error ? err.message : "load failed";
        setDeviceState({ kind: "error", detail });
      }
    }

    void loadDevice();
    return () => {
      cancelled = true;
    };
  }, [devicePath]);

  useEffect(() => {
    if (deviceState.kind !== "ok" || !historyPath) {
      return;
    }
    let cancelled = false;
    setHistoryState({ kind: "loading" });

    async function loadHistory() {
      try {
        const payload = await getJson<DeviceHistoryPayload>(historyPath as string);
        if (!cancelled) {
          setHistoryState({ kind: "ok", payload });
        }
      } catch (err) {
        const detail = err instanceof Error ? err.message : "load failed";
        if (!cancelled) {
          setHistoryState({ kind: "error", detail });
        }
      }
    }

    void loadHistory();
    return () => {
      cancelled = true;
    };
  }, [deviceState.kind, historyPath]);

  const shownDate =
    deviceState.kind === "ok"
      ? deviceState.device.date
      : date;
  const points =
    historyState.kind === "ok"
      ? alignHistoryPoints(historyState.payload.days, historyState.payload.history)
      : [];
  const clockUntrusted =
    (deviceState.kind === "ok" && isClockUntrusted(deviceState.device)) ||
    anyClockUntrusted(points);

  return (
    <section className="page-device">
      <header className="device-toolbar">
        <h1 className="page-title">设备详情</h1>
        <p className="device-toolbar-meta">
          <span>{shownDate || "今天"}</span>
          {" · "}
          <Link to={dashboardHref(date || shownDate)}>返回态势</Link>
          {" · "}
          <Link to={dayHref(date || shownDate)}>当日巡检</Link>
        </p>
      </header>

      {deviceState.kind === "no_id" ? (
        <p className="page-note">{NO_DEVICE_ID_COPY}</p>
      ) : null}
      {deviceState.kind === "loading" ? <p className="page-note">加载中…</p> : null}
      {deviceState.kind === "unknown" ? (
        <p className="page-note overview-missing">{UNKNOWN_DEVICE_COPY}</p>
      ) : null}
      {deviceState.kind === "error" ? (
        <p className="page-note overview-missing">无法读取设备：{deviceState.detail}</p>
      ) : null}

      {deviceState.kind === "ok" ? (
        <>
          <div className="device-upper">
            <DeviceIdentity device={deviceState.device} />
            <DeviceDayStatus device={deviceState.device} />
            <DeviceResources device={deviceState.device} />
          </div>
          <DeviceSignals
            device={deviceState.device}
            clockUntrusted={clockUntrusted}
          />
          {historyState.kind === "loading" ? (
            <p className="page-note">趋势加载中…</p>
          ) : null}
          {historyState.kind === "error" ? (
            <p className="page-note overview-missing">无法读取趋势：{historyState.detail}</p>
          ) : null}
          {historyState.kind === "ok" ? (
            <DeviceTrendChart points={points} clockUntrusted={clockUntrusted} />
          ) : null}
          <div className="device-risk-scroll">
            <DeviceRiskList device={deviceState.device} />
          </div>
        </>
      ) : null}
    </section>
  );
}
