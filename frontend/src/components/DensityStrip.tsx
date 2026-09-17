import {
  collectCoverage,
  countBySite,
  countClockUnreliable,
  countParseWarning,
  countResourceOverThreshold,
  CPU_DISPLAY_THRESHOLD,
  MEMORY_DISPLAY_THRESHOLD,
} from "../dashboard/density";
import { isMissingDay, NULL_COUNT_DISPLAY } from "../dashboard/format";
import type { DayPayload, HistoryPayload, OverviewPayload } from "../api/types";
import { BackupSummary } from "./BackupSummary";
import { useCockpit } from "../nav/cockpit";

type Props = {
  overview: OverviewPayload;
  history: HistoryPayload;
  day: DayPayload | null;
};

function countOrDash(ready: boolean, count: number): string {
  if (!ready) {
    return NULL_COUNT_DISPLAY;
  }
  return `${count} 台`;
}

export function DensityStrip({ overview, history, day }: Props) {
  const { filters, toggleSite } = useCockpit();
  const missing = isMissingDay(overview.day_status, overview.data_present);
  const dayReady = !missing && day !== null;
  const coverage = collectCoverage(history);
  const devices = dayReady ? day.devices : [];
  const clockText = countOrDash(dayReady, countClockUnreliable(devices));
  const parseText = countOrDash(dayReady, countParseWarning(devices));
  const overText = countOrDash(dayReady, countResourceOverThreshold(devices));
  const sites = countBySite(history.devices);

  return (
    <div className="density-strip" aria-label="态势摘要">
      <section className="density-mod">
        <h3>采集完整度</h3>
        <p>
          {coverage.have}/{coverage.total}
        </p>
      </section>
      <section className="density-mod">
        <h3>时钟不可信</h3>
        <p>{clockText}</p>
      </section>
      <section className="density-mod">
        <h3>解析提示</h3>
        <p>{parseText}</p>
      </section>
      <section className="density-mod">
        <h3>备份</h3>
        {!dayReady || !day?.has_analysis ? (
          <p>{NULL_COUNT_DISPLAY}</p>
        ) : (
          <BackupSummary day={day} />
        )}
      </section>
      <section className="density-mod">
        <h3>站点分布</h3>
        {sites.length === 0 ? (
          <p>{NULL_COUNT_DISPLAY}</p>
        ) : (
          <p className="density-sites">
            {sites.map((item) => (
              <button
                key={item.site}
                type="button"
                className={
                  filters.sites.includes(item.site) ? "density-site active" : "density-site"
                }
                onClick={() => toggleSite(item.site)}
              >
                {item.site} {item.count}
              </button>
            ))}
          </p>
        )}
      </section>
      <section className="density-mod">
        <h3>
          CPU ≥ {CPU_DISPLAY_THRESHOLD} / 内存 ≥ {MEMORY_DISPLAY_THRESHOLD}
        </h3>
        <p>{overText}</p>
      </section>
    </div>
  );
}
