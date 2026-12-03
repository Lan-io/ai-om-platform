import { ReactNode, useCallback, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, useResource } from "../api/client";
import type { DeviceCard, FleetPayload, MatrixCell, TimelinePayload } from "../api/types";
import { DeviceDrawer } from "../components/DeviceDrawer";
import { PortStrip } from "../components/Fleetviz";
import { Shell } from "../components/Shell";
import { Empty, ErrorNote, Loader, Meter, PageHead, Seg, Sev, StatusPill, loadTone } from "../components/ui";
import { interfaceErrorSum, tempTone } from "../lib/fleet";
import { devNo, num, pct, signed } from "../lib/format";
import { STATUS_LABEL, STATUS_ORDER, asStatus, codeLabel, roleLabel, severityRank, statusRank } from "../lib/status";
import { useDeck } from "../state";

type View = "table" | "tiles";
type SortDir = 1 | -1;

interface FleetCol {
  key: string;
  label: ReactNode;
  width?: string;
  num?: boolean;
  sort?: (d: DeviceCard) => number | string | null | undefined;
  render: (d: DeviceCard, cells14: MatrixCell[]) => ReactNode;
}

const TEMP_TONE_VAR: Record<"critical" | "warning" | "medium", string> = {
  critical: "var(--st-critical)",
  warning: "var(--st-warning)",
  medium: "var(--st-medium)",
};

export default function Fleet() {
  const { date, link } = useDeck();
  const fleet = useResource<FleetPayload>(api.fleet(date));
  const timeline = useResource<TimelinePayload>(api.timeline(date, 30));
  const [searchParams, setSearchParams] = useSearchParams();
  const [sort, setSort] = useState<{ key: string; dir: SortDir }>({ key: "status", dir: 1 });

  const q = searchParams.get("q") ?? "";
  const vendor = searchParams.get("vendor") ?? "all";
  const role = searchParams.get("role") ?? "all";
  const status = searchParams.get("status") ?? "all";
  const abn = searchParams.get("abn") === "1";
  const inspectId = searchParams.get("inspect");
  const viewParam = searchParams.get("view");
  const view: View =
    viewParam === "tiles" || viewParam === "table"
      ? viewParam
      : (() => {
          try {
            return window.matchMedia("(max-width: 900px)").matches ? "tiles" : "table";
          } catch {
            return "table";
          }
        })();

  const setFilterParam = useCallback(
    (key: string, value: string, fallback = "") => {
      const next = new URLSearchParams(searchParams);
      if (!value || value === fallback) next.delete(key);
      else next.set(key, value);
      setSearchParams(next, { replace: true });
    },
    [searchParams, setSearchParams],
  );

  const openInspect = useCallback(
    (id: string) => {
      const next = new URLSearchParams(searchParams);
      next.set("inspect", id);
      setSearchParams(next, { replace: true });
    },
    [searchParams, setSearchParams],
  );

  const closeInspect = useCallback(() => {
    if (!searchParams.has("inspect")) return;
    const next = new URLSearchParams(searchParams);
    next.delete("inspect");
    setSearchParams(next, { replace: true });
  }, [searchParams, setSearchParams]);

  const resetFilters = useCallback(() => {
    const next = new URLSearchParams(searchParams);
    for (const k of ["q", "vendor", "role", "status", "abn"]) next.delete(k);
    setSearchParams(next, { replace: true });
  }, [searchParams, setSearchParams]);

  const matrixByDevice = useMemo(() => {
    const m = new Map<string, MatrixCell[]>();
    for (const dev of timeline.data?.matrix?.devices ?? []) {
      m.set(dev.device_id, dev.cells.slice(-14));
    }
    return m;
  }, [timeline.data]);

  const devices = fleet.data?.devices ?? [];
  const vendors = useMemo(() => [...new Set(devices.map((d) => d.vendor ?? "—"))].sort(), [devices]);
  const roles = useMemo(() => [...new Set(devices.map((d) => d.role ?? "—"))].sort(), [devices]);

  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return devices.filter((d) => {
      if (vendor !== "all" && d.vendor !== vendor) return false;
      if (role !== "all" && d.role !== role) return false;
      if (status !== "all" && asStatus(d.status) !== status) return false;
      if (abn && asStatus(d.status) === "healthy") return false;
      if (!needle) return true;
      return [d.device_id, d.hostname, d.management_ip, d.model, d.model_full, d.software_version, ...d.risk_codes]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()
        .includes(needle);
    });
  }, [devices, q, vendor, role, status, abn]);

  const columns: FleetCol[] = useMemo(
    () => [
      {
        key: "no",
        label: "#",
        width: "42px",
        sort: (d) => d.device_id,
        render: (d) => <span className="mono muted">{devNo(d.device_id)}</span>,
      },
      {
        key: "host",
        label: "设备 / IP",
        sort: (d) => d.hostname ?? d.device_id,
        render: (d) => {
          const stackMembers = d.stack?.members ?? 0;
          const stackTag = stackMembers > 1 ? `${(d.stack?.type ?? "STK").toUpperCase()}×${stackMembers}` : null;
          return (
            <div className="fleet-host-cell">
              <div className="fleet-host-row">
                <button
                  type="button"
                  className="fleet-host-btn rowhead ellipsis"
                  onClick={(e) => {
                    e.stopPropagation();
                    openInspect(d.device_id);
                  }}
                  title={d.hostname ?? d.device_id}
                >
                  {d.hostname ?? d.device_id}
                </button>
                {stackTag && (
                  <span className="ov-stk" title={`堆叠成员 ${stackMembers}`}>
                    {stackTag}
                  </span>
                )}
                <Link
                  to={link(`/deck/device/${d.device_id}`)}
                  className="fleet-dossier-link"
                  onClick={(e) => e.stopPropagation()}
                  title="打开完整设备档案"
                >
                  档案
                </Link>
              </div>
              <div className="sub mono ellipsis">
                {d.management_ip ?? "—"} · {d.vendor ?? "—"} {d.model ?? ""} · {roleLabel(d.role)}
              </div>
            </div>
          );
        },
      },
      {
        key: "status",
        label: "状态",
        width: "96px",
        sort: (d) => statusRank(d.status),
        render: (d) => (
          <div className="fleet-st-cell">
            <StatusPill status={d.status} short />
            {(d.alarms?.outcome === "unevaluated" || d.clock_unreliable === true) && (
              <div className="fleet-st-flags">
                {d.alarms?.outcome === "unevaluated" && (
                  <span
                    tabIndex={0}
                    role="note"
                    className="fleet-ne-tag"
                    title="活跃告警未评估，不得当作正常"
                  >
                    N/E
                  </span>
                )}
                {d.clock_unreliable === true && (
                  <span
                    tabIndex={0}
                    role="note"
                    className="ov-clk-tag"
                    title="时钟不可靠（NTP 未对齐，不采信设备时间）"
                    data-tip="时钟不可靠（NTP 未对齐，不采信设备时间）"
                  >
                    时钟!
                  </span>
                )}
              </div>
            )}
          </div>
        ),
      },
      {
        key: "risk",
        label: "风险 / 分",
        width: "144px",
        sort: (d) => severityRank(d.risk_level) * 100 - d.risk_count,
        render: (d) => (
          <div className="fleet-risk-cell">
            {d.risk_count > 0 ? (
              <div className="fleet-risk-top" title={d.risk_codes.map(codeLabel).join("、")}>
                <Sev level={d.risk_level} />
                <span className="ellipsis">
                  ×{d.risk_count} {codeLabel(d.risk_codes[0])}
                </span>
              </div>
            ) : (
              <span className="muted mono">—</span>
            )}
            <span className={`sub num ${typeof d.device_score === "number" && d.device_score < 100 ? "warn" : ""}`}>
              {typeof d.device_score === "number" ? `${d.device_score} 分` : "—"}
            </span>
          </div>
        ),
      },
      {
        key: "cpu",
        label: "CPU / Δ",
        width: "98px",
        num: true,
        sort: (d) => d.cpu,
        render: (d) => (
          <div className="fleet-meter-cell">
            <span className="num" style={{ color: (d.cpu ?? 0) >= 80 ? loadTone(d.cpu) : undefined }}>
              {pct(d.cpu)}
            </span>
            <Meter value={d.cpu} tone={loadTone(d.cpu)} marks={[80, 90]} />
            <span className="sub num">{signed(d.cpu_delta, 1)}</span>
          </div>
        ),
      },
      {
        key: "mem",
        label: "MEM / Δ",
        width: "98px",
        num: true,
        sort: (d) => d.memory,
        render: (d) => (
          <div className="fleet-meter-cell">
            <span className="num" style={{ color: (d.memory ?? 0) >= 80 ? loadTone(d.memory) : undefined }}>
              {pct(d.memory, 1)}
            </span>
            <Meter value={d.memory} tone={loadTone(d.memory)} marks={[80, 90]} />
            <span className="sub num">{signed(d.memory_delta, 1)}</span>
          </div>
        ),
      },
      {
        key: "temp",
        label: "热裕度",
        width: "104px",
        num: true,
        sort: (d) =>
          typeof d.temperature?.headroom_ratio === "number"
            ? d.temperature.headroom_ratio
            : typeof d.temperature?.max_c === "number"
              ? d.temperature.max_c / 1000
              : null,
        render: (d) => {
          const t = d.temperature;
          if (t?.max_c === null || t?.max_c === undefined) return <span className="muted">—</span>;
          const tTone = tempTone(t);
          const tColor = tTone ? TEMP_TONE_VAR[tTone] : undefined;
          const ratioPct = typeof t.headroom_ratio === "number" ? Math.round(t.headroom_ratio * 100) : null;
          const hotTip = t.hottest
            ? `${t.hottest.sensor ?? "热敏点"} ${t.hottest.current_c ?? "—"}°/${t.hottest.upper_c ?? "—"}°`
            : undefined;
          return (
            <div className="fleet-meter-cell" title={hotTip}>
              <span className="num" style={{ color: tColor }}>
                {num(t.max_c)}°
                {ratioPct !== null ? ` · ${ratioPct}%` : " / —"}
              </span>
              {ratioPct !== null ? (
                <Meter value={ratioPct} tone={tColor ?? "var(--ink)"} marks={[75, 85]} />
              ) : (
                <span className="sub mono">上限未标</span>
              )}
            </div>
          );
        },
      },
      {
        key: "link",
        label: "链路 / 误码",
        width: "132px",
        sort: (d) => interfaceErrorSum(d.interfaces),
        render: (d) => {
          const errSum = interfaceErrorSum(d.interfaces);
          return (
            <div className="fleet-link-cell">
              <div className="fleet-link-top mono">
                <span className="num">
                  {d.interfaces?.up ?? "—"}/{d.interfaces?.total ?? "—"}
                </span>
                {errSum === null ? (
                  <span className="muted" title="未上报端口误码字段">
                    ERR —
                  </span>
                ) : errSum === 0 ? (
                  <span className="muted">ERR 0</span>
                ) : (
                  <span className="ov-err" title="物理端口原始误码合计（不定 P 级、不扣分）">
                    ERR {num(errSum)}
                  </span>
                )}
              </div>
              <PortStrip card={d} slots={24} />
            </div>
          );
        },
      },
      {
        key: "hw",
        label: "硬件 / NTP / 14d",
        width: "164px",
        sort: (d) => (d.alarms?.outcome === "unevaluated" ? -1 : d.alarms?.active_count),
        render: (d, cells14) => {
          const psuSup = d.power?.supplying;
          const psuPre = d.power?.present;
          const ntpChar = d.ntp_synchronized === true ? "✓" : d.ntp_synchronized === false ? "✕" : "—";
          const cfgChar = d.backup.status === "changed" ? "Δ" : d.backup.collected ? "✓" : "—";
          return (
            <div className="fleet-hw-cell">
              <div className="fleet-hw mono ellipsis">
                <span title={`供电 ${psuSup ?? "—"}/在位 ${psuPre ?? "—"}/槽位 ${d.power?.count ?? "—"}`}>
                  供{psuSup ?? "—"}/{psuPre ?? "—"}
                </span>
                <span>
                  风{d.fans?.present ?? "—"}/{d.fans?.count ?? "—"}
                </span>
                <span className={d.ntp_synchronized === false ? "warn" : undefined}>N{ntpChar}</span>
                <span className={d.backup.status === "changed" ? "signal" : undefined}>C{cfgChar}</span>
              </div>
              <div className="fleet-14d" aria-label="14 日状态趋势">
                {cells14.length > 0 ? (
                  cells14.map((c) => {
                    const st = asStatus(c.status);
                    return (
                      <i
                        key={c.date}
                        className="fleet-14d-cell"
                        data-s={st}
                        title={`${c.date} · ${STATUS_LABEL[st]} · ${
                          typeof c.device_score === "number" ? `设备分 ${c.device_score}` : "分数未评估"
                        }`}
                      />
                    );
                  })
                ) : (
                  <span className="muted mono" style={{ fontSize: 10 }}>
                    —
                  </span>
                )}
              </div>
            </div>
          );
        },
      },
    ],
    [link, openInspect],
  );

  const sortedRows = useMemo(() => {
    const col = columns.find((c) => c.key === sort.key);
    if (!col?.sort) return rows;
    const get = col.sort;
    return [...rows].sort((a, b) => {
      const va = get(a);
      const vb = get(b);
      if (va === vb) return a.device_id.localeCompare(b.device_id);
      if (va === null || va === undefined) return 1;
      if (vb === null || vb === undefined) return -1;
      return (va < vb ? -1 : 1) * sort.dir;
    });
  }, [rows, columns, sort]);

  const orderedIds = useMemo(() => sortedRows.map((d) => d.device_id), [sortedRows]);
  const hasFilters = Boolean(q || vendor !== "all" || role !== "all" || status !== "all" || abn);

  return (
    <Shell crumbs={[{ label: "设备群" }]}>
      {fleet.error ? (
        <ErrorNote error={fleet.error} onRetry={fleet.retry} />
      ) : !fleet.data ? (
        <Loader />
      ) : (
        <div className="page">
          <PageHead
            code={`01 / FLEET · ${date}`}
            title="设备群"
            sub={<span className="mono">{`${sortedRows.length} / ${devices.length} DEVICES · CLICK ROW → INSPECT`}</span>}
          >
            <Seg<View>
              options={[
                { key: "table", label: "表格" },
                { key: "tiles", label: "卡片" },
              ]}
              value={view}
              onChange={(v) => setFilterParam("view", v)}
            />
          </PageHead>

          <div className="filters">
            <input
              className="field fleet-search"
              placeholder="搜索主机名 / IP / 型号 / 版本 / 风险代码"
              value={q}
              onChange={(e) => setFilterParam("q", e.target.value)}
            />
            <select
              className="field"
              value={vendor}
              onChange={(e) => setFilterParam("vendor", e.target.value, "all")}
              aria-label="厂商"
            >
              <option value="all">全部厂商</option>
              {vendors.map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </select>
            <select
              className="field"
              value={role}
              onChange={(e) => setFilterParam("role", e.target.value, "all")}
              aria-label="角色"
            >
              <option value="all">全部角色</option>
              {roles.map((r) => (
                <option key={r} value={r}>
                  {roleLabel(r)}
                </option>
              ))}
            </select>
            <button
              type="button"
              className={`btn fleet-abn${abn ? " ink" : ""}`}
              aria-pressed={abn}
              onClick={() => setFilterParam("abn", abn ? "" : "1")}
            >
              仅看异常
            </button>
            <div className="status-filter">
              <button type="button" className={status === "all" ? "on" : ""} onClick={() => setFilterParam("status", "all", "all")}>
                全部 <b className="num">{devices.length}</b>
              </button>
              {STATUS_ORDER.filter((s) => devices.some((d) => asStatus(d.status) === s)).map((s) => (
                <button
                  type="button"
                  key={s}
                  className={status === s ? "on" : ""}
                  data-s={s}
                  onClick={() => setFilterParam("status", status === s ? "all" : s, "all")}
                >
                  <i className="sq" />
                  {STATUS_LABEL[s]} <b className="num">{devices.filter((d) => asStatus(d.status) === s).length}</b>
                </button>
              ))}
            </div>
            {hasFilters && (
              <button type="button" className="btn" onClick={resetFilters}>
                清除筛选
              </button>
            )}
          </div>

          {view === "table" ? (
            <section className="panel">
              <div className="tbl-wrap">
                <table className="tbl fleet-tbl">
                  <colgroup>
                    {columns.map((c) => (
                      <col key={c.key} style={c.width ? { width: c.width } : undefined} />
                    ))}
                  </colgroup>
                  <thead>
                    <tr>
                      {columns.map((c) => (
                        <th
                          key={c.key}
                          className={`${c.sort ? "sortable" : ""} ${c.num ? "num" : ""}`}
                          onClick={() => {
                            if (!c.sort) return;
                            setSort((prev) =>
                              prev.key === c.key ? { key: c.key, dir: prev.dir === 1 ? -1 : 1 } : { key: c.key, dir: c.num ? -1 : 1 },
                            );
                          }}
                        >
                          {c.label}
                          {sort.key === c.key && <span className="arrow">{sort.dir === 1 ? "↑" : "↓"}</span>}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {sortedRows.map((d) => (
                      <tr
                        key={d.device_id}
                        className="click"
                        data-selected={d.device_id === inspectId || undefined}
                        onClick={() => openInspect(d.device_id)}
                      >
                        {columns.map((c) => (
                          <td key={c.key} className={c.num ? "num" : ""}>
                            {c.render(d, matrixByDevice.get(d.device_id) ?? [])}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {sortedRows.length === 0 && <Empty title="没有匹配的设备" />}
            </section>
          ) : sortedRows.length === 0 ? (
            <Empty title="没有匹配的设备" />
          ) : (
            <div className="fleet-cards">
              {sortedRows.map((d) => (
                <FleetMobileCard
                  key={d.device_id}
                  card={d}
                  cells14={matrixByDevice.get(d.device_id) ?? []}
                  selected={d.device_id === inspectId}
                  onInspect={openInspect}
                  link={link}
                />
              ))}
            </div>
          )}

          <DeviceDrawer
            deviceId={inspectId}
            orderedIds={orderedIds}
            cards={devices}
            onSelect={openInspect}
            onClose={closeInspect}
          />
        </div>
      )}
    </Shell>
  );
}

function FleetMobileCard({
  card,
  cells14,
  selected,
  onInspect,
  link,
}: {
  card: DeviceCard;
  cells14: MatrixCell[];
  selected: boolean;
  onInspect: (id: string) => void;
  link: (p: string) => string;
}) {
  const s = asStatus(card.status);
  const errSum = interfaceErrorSum(card.interfaces);
  const stackMembers = card.stack?.members ?? 0;
  const stackTag = stackMembers > 1 ? `${(card.stack?.type ?? "STK").toUpperCase()}×${stackMembers}` : null;
  const t = card.temperature;
  const tTone = tempTone(t);
  const tColor = tTone ? TEMP_TONE_VAR[tTone] : undefined;

  return (
    <article className="ov-card fleet-card" data-s={s} data-selected={selected || undefined}>
      <div className="ov-card-hd">
        <span className="ov-no">{devNo(card.device_id)}</span>
        <StatusPill status={card.status} short />
        <span className="ov-hd-meta">
          {stackTag && <span className="ov-stk">{stackTag}</span>}
          {card.risk_level && <Sev level={card.risk_level} />}
        </span>
      </div>
      <div className="ov-name">
        <div className="ov-name-row">
          <button
            type="button"
            className="ov-card-link ov-card-trigger ellipsis"
            onClick={() => onInspect(card.device_id)}
            title={card.hostname ?? card.device_id}
          >
            {card.hostname ?? card.device_id}
          </button>
          <Link to={link(`/deck/device/${card.device_id}`)} className="ov-dossier-link" title="打开完整设备档案">
            档案
          </Link>
        </div>
        <span className="ellipsis">
          {card.management_ip ?? "—"} · {card.vendor ?? "—"} {card.model ?? ""} · {roleLabel(card.role)}
        </span>
      </div>
      <div className="ov-metrics">
        <div>
          <span className="label">CPU</span>
          <b className="num" style={{ color: (card.cpu ?? 0) >= 80 ? loadTone(card.cpu) : undefined }}>
            {pct(card.cpu)}
          </b>
        </div>
        <div>
          <span className="label">MEM</span>
          <b className="num" style={{ color: (card.memory ?? 0) >= 80 ? loadTone(card.memory) : undefined }}>
            {pct(card.memory)}
          </b>
        </div>
        <div>
          <span className="label">TMP</span>
          <b className="num" style={{ color: tColor }}>
            {t?.max_c !== null && t?.max_c !== undefined ? `${num(t.max_c)}°` : "—"}
          </b>
        </div>
        <div>
          <span className="label">分</span>
          <b className="num">{typeof card.device_score === "number" ? card.device_score : "—"}</b>
        </div>
      </div>
      {cells14.length > 0 && (
        <div className="fleet-14d" aria-label="14 日状态趋势">
          {cells14.map((c) => (
            <i key={c.date} className="fleet-14d-cell" data-s={asStatus(c.status)} title={`${c.date} · ${STATUS_LABEL[asStatus(c.status)]}`} />
          ))}
        </div>
      )}
      <div className="ov-ft">
        <span className="ov-ft-if">
          <span>IF {card.interfaces ? `${card.interfaces.up ?? "—"}/${card.interfaces.total ?? "—"}` : "—"}</span>
          {errSum === null ? (
            <span className="muted">ERR —</span>
          ) : errSum === 0 ? (
            <span className="muted">ERR 0</span>
          ) : (
            <span className="ov-err">ERR {num(errSum)}</span>
          )}
        </span>
        <span className="mono">供 {card.power?.supplying ?? "—"}/{card.power?.present ?? "—"}</span>
        <span>
          {card.alarms?.outcome === "unevaluated" && (
            <span className="fleet-ne-tag" tabIndex={0} role="note">
              N/E
            </span>
          )}
          {card.clock_unreliable === true && (
            <span className="ov-clk-tag" tabIndex={0} role="note" data-tip="时钟不可靠">
              时钟!
            </span>
          )}
          {card.alarms?.outcome !== "unevaluated" && !card.clock_unreliable && (card.ntp_synchronized === false ? "NTP ✕" : "NTP ✓")}
        </span>
      </div>
    </article>
  );
}
