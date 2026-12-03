import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, useResource } from "../api/client";
import type { DeviceCard, FleetPayload } from "../api/types";
import { PortStrip, TileBoard } from "../components/Fleetviz";
import { Shell } from "../components/Shell";
import { Column, DataTable, ErrorNote, Loader, Meter, PageHead, Seg, Sev, StatusPill, loadTone } from "../components/ui";
import { alarmText, bytes, devNo, num, pct, signed, uptimeShort } from "../lib/format";
import { STATUS_LABEL, STATUS_ORDER, asStatus, codeLabel, roleLabel, severityRank, statusRank, typeLabel } from "../lib/status";
import { useDeck } from "../state";

type View = "table" | "tiles";

export default function Fleet() {
  const { date, link } = useDeck();
  const fleet = useResource<FleetPayload>(api.fleet(date));
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [vendor, setVendor] = useState("all");
  const [role, setRole] = useState("all");
  const [status, setStatus] = useState("all");
  // Phones open on the tile board; a wide table is the desktop default.
  const [view, setView] = useState<View>(() => {
    try {
      return window.matchMedia("(max-width: 900px)").matches ? "tiles" : "table";
    } catch {
      return "table";
    }
  });

  const devices = fleet.data?.devices ?? [];
  const vendors = useMemo(() => [...new Set(devices.map((d) => d.vendor ?? "—"))].sort(), [devices]);
  const roles = useMemo(() => [...new Set(devices.map((d) => d.role ?? "—"))].sort(), [devices]);
  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return devices.filter((d) => {
      if (vendor !== "all" && d.vendor !== vendor) return false;
      if (role !== "all" && d.role !== role) return false;
      if (status !== "all" && asStatus(d.status) !== status) return false;
      if (!needle) return true;
      return [d.device_id, d.hostname, d.management_ip, d.model, d.model_full, d.software_version, ...d.risk_codes]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()
        .includes(needle);
    });
  }, [devices, q, vendor, role, status]);

  const columns: Column<DeviceCard>[] = [
    { key: "no", label: "#", render: (d) => <span className="mono muted">{devNo(d.device_id)}</span>, sort: (d) => d.device_id, width: 40 },
    {
      key: "host",
      label: "设备",
      render: (d) => (
        <span className="rowhead">
          {d.hostname}
          <span className="sub mono">
            {d.management_ip} · {d.site}
          </span>
        </span>
      ),
      sort: (d) => d.hostname,
    },
    {
      key: "model",
      label: "厂商 / 型号",
      render: (d) => (
        <span>
          {d.vendor} {d.model}
          <span className="sub">
            {typeLabel(d.device_type)} · {roleLabel(d.role)}
            {d.tags.includes("critical") && <b className="signal"> · 关键</b>}
          </span>
        </span>
      ),
      sort: (d) => `${d.vendor} ${d.model}`,
    },
    { key: "status", label: "状态", render: (d) => <StatusPill status={d.status} short />, sort: (d) => statusRank(d.status) },
    {
      key: "risk",
      label: "风险",
      render: (d) =>
        d.risk_count ? (
          <span className="row" style={{ gap: 6 }}>
            <Sev level={d.risk_level} />
            <span className="sub" style={{ display: "inline" }} title={d.risk_codes.map(codeLabel).join("、")}>
              {d.risk_count} 条 · {d.risk_codes.map(codeLabel).slice(0, 2).join("、")}
            </span>
          </span>
        ) : (
          <span className="muted mono">—</span>
        ),
      sort: (d) => severityRank(d.risk_level) * 100 - d.risk_count,
    },
    {
      key: "score",
      label: "设备分",
      num: true,
      render: (d) =>
        typeof d.device_score === "number" ? (
          <span className={d.device_score < 100 ? "num" : "num muted"} title="100 − 本机风险扣分，最低 0">
            {d.device_score}
          </span>
        ) : (
          <span className="muted">—</span>
        ),
      sort: (d) => d.device_score,
    },
    {
      key: "cpu",
      label: "CPU",
      num: true,
      render: (d) => (
        <span className="cellmeter">
          <span className="num" style={{ color: (d.cpu ?? 0) >= 80 ? loadTone(d.cpu) : undefined }}>{pct(d.cpu)}</span>
          <Meter value={d.cpu} tone={loadTone(d.cpu)} marks={[80, 90]} />
          <span className="sub num">{signed(d.cpu_delta, 1)}</span>
        </span>
      ),
      sort: (d) => d.cpu,
    },
    {
      key: "mem",
      label: "内存",
      num: true,
      render: (d) => (
        <span className="cellmeter">
          <span className="num" style={{ color: (d.memory ?? 0) >= 80 ? loadTone(d.memory) : undefined }}>{pct(d.memory, 1)}</span>
          <Meter value={d.memory} tone={loadTone(d.memory)} marks={[80, 90]} />
          <span className="sub num">{signed(d.memory_delta, 1)}</span>
        </span>
      ),
      sort: (d) => d.memory,
    },
    {
      key: "temp",
      label: "温度",
      num: true,
      render: (d) =>
        d.temperature?.max_c !== undefined && d.temperature?.max_c !== null ? (
          <span className="num">
            {num(d.temperature.max_c)}°C
            <span className="sub">
              {d.temperature.count} 传感器{d.temperature.abnormal ? ` · ${d.temperature.abnormal} 异常` : ""}
            </span>
          </span>
        ) : (
          <span className="muted">—</span>
        ),
      sort: (d) => d.temperature?.max_c,
    },
    {
      key: "if",
      label: "接口",
      render: (d) => (
        <span style={{ display: "block", minWidth: 120 }}>
          <span className="num">
            {d.interfaces?.up ?? "—"}
            <span className="muted">/{d.interfaces?.total ?? "—"}</span>
          </span>
          <PortStrip card={d} slots={40} />
        </span>
      ),
      sort: (d) => (d.interfaces?.total ? (d.interfaces.up ?? 0) / d.interfaces.total : null),
    },
    {
      key: "psu",
      label: "电源 / 风扇",
      render: (d) => (
        <span className="mono" style={{ fontSize: 11.5 }}>
          PSU {d.power?.present ?? "—"}/{d.power?.count ?? "—"}
          <span className="sub">FAN {d.fans?.present ?? "—"}/{d.fans?.count ?? "—"}</span>
        </span>
      ),
      sort: (d) => d.power?.present,
    },
    {
      key: "alarm",
      label: "告警 / 日志",
      num: true,
      render: (d) => (
        <span className="num">
          <span
            title={d.alarms?.outcome === "unevaluated" ? "活跃告警未评估（原因见解析提示），不得当作正常" : undefined}
            style={{ color: d.alarms?.outcome === "unevaluated" ? "var(--st-parse)" : d.alarms?.active_count ? "var(--signal)" : undefined }}
          >
            {alarmText(d.alarms)}
          </span>
          <span className="sub">24h {d.alarms?.log_24h ?? "—"} 条</span>
        </span>
      ),
      sort: (d) => (d.alarms?.outcome === "unevaluated" ? -1 : d.alarms?.active_count),
    },
    {
      key: "ntp",
      label: "NTP",
      render: (d) => (
        <span className={d.ntp_synchronized === false ? "signal mono" : "mono"} style={{ fontSize: 11.5 }}>
          {d.ntp_synchronized === null || d.ntp_synchronized === undefined ? "—" : d.ntp_synchronized ? "SYNC" : "UNSYNC"}
        </span>
      ),
      sort: (d) => (d.ntp_synchronized === false ? 0 : 1),
    },
    {
      key: "cfg",
      label: "配置",
      render: (d) => (
        <span>
          <span className={d.backup.status === "changed" ? "signal" : ""}>{d.backup.label ?? (d.backup.collected ? "已备份" : "—")}</span>
          <span className="sub mono">{bytes(d.backup.bytes)}</span>
        </span>
      ),
      sort: (d) => (d.backup.status === "changed" ? 0 : 1),
    },
    { key: "up", label: "运行时长", num: true, render: (d) => <span className="num">{uptimeShort(d.uptime_minutes)}</span>, sort: (d) => d.uptime_minutes },
  ];

  return (
    <Shell crumbs={[{ label: "设备群" }]}>
      {fleet.error ? (
        <ErrorNote error={fleet.error} onRetry={fleet.retry} />
      ) : !fleet.data ? (
        <Loader />
      ) : (
        <div className="page">
          <PageHead code={`01 / FLEET · ${date}`} title="设备群" sub={<span className="mono">{`${rows.length} / ${devices.length} DEVICES · CLICK ROW → DOSSIER`}</span>}>
            <Seg<View> options={[{ key: "table", label: "表格" }, { key: "tiles", label: "面板" }]} value={view} onChange={setView} />
          </PageHead>
          <div className="filters">
            <input className="field" placeholder="搜索主机名 / IP / 型号 / 版本 / 风险代码" value={q} onChange={(e) => setQ(e.target.value)} style={{ width: 320 }} />
            <select className="field" value={vendor} onChange={(e) => setVendor(e.target.value)} aria-label="厂商">
              <option value="all">全部厂商</option>
              {vendors.map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </select>
            <select className="field" value={role} onChange={(e) => setRole(e.target.value)} aria-label="角色">
              <option value="all">全部角色</option>
              {roles.map((r) => (
                <option key={r} value={r}>
                  {roleLabel(r)}
                </option>
              ))}
            </select>
            <div className="status-filter">
              <button className={status === "all" ? "on" : ""} onClick={() => setStatus("all")}>
                全部 <b className="num">{devices.length}</b>
              </button>
              {STATUS_ORDER.filter((s) => devices.some((d) => asStatus(d.status) === s)).map((s) => (
                <button key={s} className={status === s ? "on" : ""} data-s={s} onClick={() => setStatus(status === s ? "all" : s)}>
                  <i className="sq" />
                  {STATUS_LABEL[s]} <b className="num">{devices.filter((d) => asStatus(d.status) === s).length}</b>
                </button>
              ))}
            </div>
          </div>
          {view === "table" ? (
            <section className="panel">
              <DataTable
                rows={rows}
                columns={columns}
                rowKey={(d) => d.device_id}
                onRow={(d) => navigate(link(`/deck/device/${d.device_id}`))}
                initialSort={{ key: "status", dir: 1 }}
              />
              {rows.length === 0 && <div className="empty"><span className="label">没有匹配的设备</span></div>}
            </section>
          ) : (
            <TileBoard cards={rows} />
          )}
        </div>
      )}
    </Shell>
  );
}
