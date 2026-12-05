import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { api, useResource } from "../api/client";
import type { BackupsPayload } from "../api/types";
import { BackupCalendar } from "../components/BackupCalendar";
import { DatePicker } from "../components/DatePicker";
import { Shell } from "../components/Shell";
import { Empty, ErrorNote, Kpi, Loader, PageHead, SecHead } from "../components/ui";
import { parseMonthParam } from "../lib/backups";
import { useDeck } from "../state";

function Legend() {
  return (
    <div className="legend bk-legend">
      <span><i className="bk-sq s-changed" aria-hidden><svg className="bk-dia" viewBox="0 0 10 10" width="8" height="8"><path d="M5 0.8 9.2 5 5 9.2 0.8 5Z" /></svg></i>有变更</span>
      <span><i className="bk-sq s-changed weak" aria-hidden />有变更（按字节）</span>
      <span><i className="bk-legend-band" aria-hidden><i className="bk-sq s-unchanged" data-band="0" /><i className="bk-sq s-unchanged" data-band="1" /></i>与上次相同（版本带）</span>
      <span><i className="bk-sq s-first" aria-hidden />有备份</span>
      <span><i className="bk-sq s-missing" aria-hidden />缺当日</span>
      <span><i className="bk-sq s-none" aria-hidden />未采集</span>
    </div>
  );
}

export default function Backups() {
  const deck = useDeck();
  const [params, setParams] = useSearchParams();
  const month = parseMonthParam(params.get("month")) ?? deck.date.slice(0, 7);
  const changedOnly = params.get("changed") === "1";
  const setParam = useCallback(
    (key: string, value: string | null) => {
      const next = new URLSearchParams(params);
      if (value === null) next.delete(key);
      else next.set(key, value);
      setParams(next, { replace: true });
    },
    [params, setParams],
  );

  const res = useResource<BackupsPayload>(api.backups(month));
  // LAN-172: useResource keeps the previous payload while the next month loads;
  // do not draw last month's grid under this month's header.
  const data = res.data && res.data.month === month ? res.data : null;
  const demo = (data?.dataset.mode ?? deck.dataset.mode) === "demo";
  const devices = useMemo(
    () => (data ? (changedOnly ? data.devices.filter((d) => d.month_changes > 0) : data.devices) : []),
    [data, changedOnly],
  );

  return (
    <Shell crumbs={[{ label: "配置备份" }]}>
      <div className="page bk-page">
        <PageHead
          code={`05 / BACKUPS · ${month}${data ? ` · ${data.days_in_month} DAYS` : ""}`}
          title="配置备份"
          sub={
            <span className="mono">
              {demo ? "DEMO · 只显示状态，不提供下载" : "CLICK A SQUARE → DOWNLOAD THAT DAY'S .CFG"}
            </span>
          }
        >
          <div className="bk-controls">
            <DatePicker
              mode="month"
              value={month}
              onChange={(next) => setParam("month", next)}
              days={deck.days}
              latest={deck.latest}
              loading={deck.daysLoading}
              ariaLabel={`选择月份 ${month}`}
            />
            <button
              type="button"
              className={`btn bk-toggle${changedOnly ? " on" : ""}`}
              aria-pressed={changedOnly}
              onClick={() => setParam("changed", changedOnly ? null : "1")}
            >
              <i className="bk-toggle-box" aria-hidden />
              只看本月有变更的设备
            </button>
          </div>
        </PageHead>

        {res.error ? (
          <ErrorNote error={res.error} onRetry={res.retry} />
        ) : !data ? (
          <Loader text="读取配置备份" />
        ) : (
          <>
            <div className="kpis">
              <Kpi label="设备" value={data.summary.device_total} unit="台" sub="当前设备清单" />
              <Kpi label="本月有变更设备" value={data.summary.changed_devices} unit="台" sub={`共 ${data.summary.changed_events} 次变更`} />
              <Kpi label="缺当日备份" value={data.summary.missing_events} unit="设备日" sub="采集了但没有备份" />
              <Kpi label="下载" value={demo ? "关闭" : "可用"} sub={demo ? "演示环境不提供配置下载" : "经门禁，原样返回 .cfg"} />
            </div>
            <SecHead idx="01" title="设备 × 日期 配置月历" en="BACKUP CALENDAR">
              <Legend />
            </SecHead>
            {devices.length === 0 ? (
              <Empty
                title={changedOnly ? "本月没有配置变更的设备" : "设备清单为空"}
                hint={changedOnly ? "关闭「只看本月有变更的设备」查看全部设备。" : undefined}
              />
            ) : (
              <section className="panel">
                <div className="panel-bd bk-panel">
                  <BackupCalendar month={data.month} today={data.today} dates={data.dates} devices={devices} demo={demo} />
                </div>
              </section>
            )}
          </>
        )}
      </div>
    </Shell>
  );
}
