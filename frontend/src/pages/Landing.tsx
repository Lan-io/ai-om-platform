import { useEffect, useMemo, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api, useResource } from "../api/client";
import type { FleetPayload, TimelinePayload } from "../api/types";
import { useTip } from "../components/charts/hooks";
import { Rack, groupByRole } from "../components/Fleetviz";
import { BrandMark, CountUp, DatasetBadge } from "../components/ui";
import { AionCore } from "../components/AionCore";
import { nightlyChain } from "../lib/chain";
import { fleetTotals } from "../lib/fleet";
import { bytes, duration, num, timeOf, weekday } from "../lib/format";
import { DAY_RISK_LABEL, dayRiskTone } from "../lib/status";
import { useDeck } from "../state";

export default function Landing() {
  const { date, latest, link, theme, toggleTheme, days, dataset } = useDeck();
  const demo = dataset.mode === "demo";
  const fleet = useResource<FleetPayload>(latest || date ? api.fleet(latest ?? date) : null);
  const navigate = useNavigate();
  const location = useLocation();
  const [arriving, setArriving] = useState(() => Boolean((location.state as { fromGate?: boolean } | null)?.fromGate));
  const [now, setNow] = useState(() => new Date());

  // The gate's shutter lifts away; a timer guarantees it never stays over the page.
  useEffect(() => {
    if (!arriving) return;
    const t = window.setTimeout(() => setArriving(false), 900);
    return () => window.clearTimeout(t);
  }, [arriving]);

  useEffect(() => {
    const t = window.setInterval(() => setNow(new Date()), 1000);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Enter" && !(e.target as HTMLElement)?.closest("a,button,input,select")) navigate(link("/deck", latest ?? date));
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.clearInterval(t);
      window.removeEventListener("keydown", onKey);
    };
  }, [navigate, link, latest, date]);

  const data = fleet.data;
  const a = data?.analysis;
  const cards = data?.devices ?? [];
  const ordered = useMemo(() => groupByRole(cards).flatMap((g) => g.cards), [cards]);
  const vendors = useMemo(() => {
    const m = new Map<string, number>();
    cards.forEach((c) => m.set(c.vendor ?? "—", (m.get(c.vendor ?? "—") ?? 0) + 1));
    return [...m.entries()];
  }, [cards]);
  const dayCount = days.filter((d) => d.has_analysis).length;
  const tone = dayRiskTone(a?.risk_level);
  const shown = latest ?? date;
  const runs = data?.runs;
  const dayRow = days.find((d) => d.date === shown);
  const totals = useMemo(() => (data ? fleetTotals(data) : null), [data]);

  return (
    <div className="landing">
      <div className="landing-grid" aria-hidden />
      {arriving && <div className="arrive-shutter" aria-hidden onAnimationEnd={() => setArriving(false)} />}
      <header className="l-top">
        <Link to="/" className="row l-brand" style={{ gap: 12 }} title="返回入口">
          <BrandMark />
          <span className="brand-word">AION</span>
          <span className="label">AI-OM PLATFORM</span>
        </Link>
        {demo ? (
          <div className="row l-sys l-sys-demo">
            <DatasetBadge />
          </div>
        ) : (
          <div className="row l-sys">
            <span className="led blink" data-s={a ? "healthy" : "not_run"} />
            <span className="label">{a ? "SYSTEM · NOMINAL · READ-ONLY" : "WAITING FOR INDEX"}</span>
          </div>
        )}
        <div className="row" style={{ gap: 14 }}>
          <span className="label l-local">LOCAL</span>
          <span className="num l-local">{now.toLocaleTimeString("zh-CN", { hour12: false })}</span>
          <button className="btn icon" onClick={toggleTheme} title="切换主题">
            {theme === "light" ? "◐" : "◑"}
          </button>
        </div>
      </header>
      <div className="ruler l-ruler" />

      <main className="l-hero">
        <section className="l-copy">
          <div className="l-kicker">
            <span className="mono">[ NETWORK OPERATIONS COCKPIT ]</span>
            <span className="l-kicker-line" />
            <span className="mono muted">{shown}</span>
          </div>
          <h1 className="l-title">
            <span className="l-title-main">
              网络运维驾驶舱<i className="l-cursor" aria-hidden />
            </span>
          </h1>
          <p className="l-en mono">
            {["MULTI-VENDOR", "READ-ONLY", "OFFLINE", "NO MODEL AT RUNTIME"].map((t, i, all) => (
              <span key={t}>
                {t}
                {i < all.length - 1 && <i aria-hidden>/</i>}
              </span>
            ))}
          </p>
          <div className="l-cta">
            <Link to={link("/deck", shown)} className="l-enter">
              <span className="l-enter-idx mono">→ 00</span>
              <span className="l-enter-text">进入驾驶舱</span>
              <span className="l-enter-arrow">↗</span>
            </Link>
            <Link to={link("/deck/risks", shown)} className="btn" style={{ height: 52, padding: "0 18px" }}>
              直达风险台账
            </Link>
            <span className="label l-hint">
              <i className="kbd">Enter</i>&nbsp;进入
            </span>
          </div>

          <Pulse date={shown} />

          <ol className="l-pipe" aria-label="每日流水线">
            {nightlyChain(data, dayRow).map((s) => (
              <PipeStep key={s.key} at={s.at} k={s.en} name={s.name} done={s.done} actual={s.actual} note={s.note} />
            ))}
          </ol>

          <div className="l-readouts">
            <Readout
              idx="01"
              label="健康设备率 HEALTHY"
              value={<CountUp value={a?.healthy_rate} />}
              unit={typeof a?.healthy_devices === "number" ? `% · ${a.healthy_devices}/${a.inspected_count ?? "—"} 台` : "%"}
              tone={tone}
            />
            <Readout idx="02" label="风险等级 LEVEL" value={a?.risk_level ?? "—"} unit={a?.risk_level ? DAY_RISK_LABEL[a.risk_level] ?? "" : ""} tone={tone} />
            <Readout idx="03" label="巡检设备 INSPECTED" value={<CountUp value={a?.inspected_count ?? data?.day.counts.inspected} />} unit={`/${a?.inventory_total ?? cards.length}`} />
            <Readout idx="04" label="风险条目 RISKS" value={<CountUp value={a?.risks?.length} />} unit={`· ${a?.counts?.risk_devices ?? "—"} 台`} tone={a?.risks?.length ? "high" : undefined} />
          </div>
        </section>

        <section className="l-rack">
          <div className="l-rack-hd">
            <span className="label">RACK ELEVATION</span>
            <span className="label">FLEET · {cards.length}U</span>
          </div>
          {fleet.loading && !data ? (
            <div className="rack skeleton" style={{ height: 520 }} />
          ) : cards.length ? (
            <Rack cards={ordered} title={`${shown} · ${weekday(shown)}`} />
          ) : (
            <div className="empty" style={{ height: 420 }}>
              <span className="label">NO DATA</span>
              <span>尚无巡检落盘数据</span>
            </div>
          )}
        </section>
      </main>

      <section className="l-how" aria-label="平台如何工作">
        <Link to={link("/deck/arch", shown)} className="l-core" aria-label="查看系统架构">
          <AionCore />
          <span className="l-core-cap">
            <span className="mono l-how-idx">[ SYSTEM MAP ]</span>
            <b>系统架构</b>
            <span className="mono l-core-go">ENTER ↗</span>
          </span>
        </Link>
        <ol className="l-how-flow">
          <HowStep idx="01" en="COLLECT" title="只读采集" value={totals?.cmdTotal} unit="条命令" line={`${totals?.devices ?? "—"} DEV · ${vendors.length} VENDORS · ${totals ? bytes(totals.rawBytes) : "—"}`} />
          <HowStep idx="02" en="PARSE" title="结构化解析" value={totals?.ifTotal} unit="个接口" line={`${totals?.sensors ?? "—"} TEMP · ${totals?.psuCount ?? "—"} PSU · ${totals?.fanCount ?? "—"} FAN`} />
          <HowStep
            idx="03"
            en="ANALYZE"
            title="规则研判"
            value={a?.risks?.length}
            unit="条风险"
            tone={a?.risks?.length ? "warn" : undefined}
            line={a ? `${typeof a.healthy_rate === "number" ? `${a.healthy_rate}%` : "—"} HEALTHY · LEVEL ${DAY_RISK_LABEL[a.risk_level ?? ""] ?? a.risk_level ?? "—"}` : "NO REPORT"}
          />
          <HowStep idx="04" en="PRESENT" title="呈现与追溯" value={dayCount} unit="天可回溯" line="REPORT · REGISTRY · COCKPIT" />
        </ol>
      </section>

      <footer className="l-spec">
        <SpecCell k="BASIC 窗口" v={runs?.basic ? `${timeOf(runs.basic.started_at)} → ${timeOf(runs.basic.finished_at)}` : "—"} s={runs?.basic ? `${runs.basic.succeeded_count}/${runs.basic.eligible_count} 成功 · ${duration(runs.basic.duration_s)}` : "未运行"} />
        <SpecCell k="STANDARD 窗口" v={runs?.standard ? `${timeOf(runs.standard.started_at)} → ${timeOf(runs.standard.finished_at)}` : "—"} s={runs?.standard ? `${runs.standard.succeeded_count}/${runs.standard.eligible_count} 成功 · ${duration(runs.standard.duration_s)}` : "未运行"} />
        <SpecCell k="日报生成" v={timeOf(a?.generated_at)} s={a ? "analysis.json · html · xlsx" : "未生成"} />
        <SpecCell k="厂商" v={vendors.map(([v, n]) => `${v} ${n}`).join(" · ") || "—"} s="Huawei · H3C · DPtech" />
        <SpecCell k="历史" v={`${num(dayCount)} 天`} s="可回溯的日报天数" />
        <SpecCell k="运行时" v="Python stdlib" s="127.0.0.1 · 只读 · 不采集" />
      </footer>
    </div>
  );
}

function Readout({ idx, label, value, unit, tone }: { idx: string; label: string; value: React.ReactNode; unit?: string; tone?: string }) {
  return (
    <div className="readout" data-tone={tone}>
      <span className="mono r-idx">{idx}</span>
      <span className="label">{label}</span>
      <span className="r-v num">
        {value}
        {unit && <small>{unit}</small>}
      </span>
      <span className="r-ticks" />
    </div>
  );
}

function HowStep({
  idx,
  en,
  title,
  value,
  unit,
  line,
  tone,
}: {
  idx: string;
  en: string;
  title: string;
  value: number | null | undefined;
  unit: string;
  line: string;
  tone?: "warn";
}) {
  return (
    <li className="how-step" data-tone={tone}>
      <div className="how-top">
        <span className="mono how-idx">{idx}</span>
        <span className="mono how-en">{en}</span>
      </div>
      <h3>{title}</h3>
      <div className="how-v">
        <b className="num">
          <CountUp value={value} />
        </b>
        <span>{unit}</span>
      </div>
      <p className="mono">{line}</p>
    </li>
  );
}

function PipeStep({ at, k, name, done, actual, note }: { at: string; k: string; name: string; done: boolean; actual?: string; note?: string }) {
  return (
    <li className="pipe-step" data-done={done || undefined}>
      <span className="pipe-node" aria-hidden />
      <span className="mono pipe-at">{actual && actual !== "—" ? actual.slice(0, 5) : at}</span>
      <span className="pipe-name">{name}</span>
      <span className="mono pipe-k">
        {k} · {done ? "DONE" : "PENDING"}
        {note && <span className="pipe-note"> · {note}</span>}
      </span>
    </li>
  );
}

function SpecCell({ k, v, s }: { k: string; v: string; s: string }) {
  return (
    <div className="spec">
      <span className="label">{k}</span>
      <span className="num spec-v">{v}</span>
      <span className="spec-s">{s}</span>
    </div>
  );
}

const TONE_VAR: Record<string, string> = {
  critical: "var(--st-critical)",
  high: "var(--st-warning)",
  medium: "var(--st-medium)",
  low: "var(--st-healthy)",
};

/** 30 days of healthy-device rate as a bar strip; a bar opens that day in the cockpit. */
function Pulse({ date }: { date: string }) {
  const { link } = useDeck();
  const timeline = useResource<TimelinePayload>(api.timeline(date, 30));
  const tip = useTip();
  const series = timeline.data?.series ?? [];
  const rated = series.filter((s) => typeof s.healthy_rate === "number");
  const avg = rated.length ? Math.round(rated.reduce((a, s) => a + (s.healthy_rate ?? 0), 0) / rated.length) : null;
  return (
    <div className="l-pulse">
      <div className="l-pulse-hd">
        <span className="label">30D · 健康设备率</span>
        <span className="label">
          AVG <b className="num">{avg ?? "—"}%</b>
        </span>
      </div>
      <div className="l-pulse-bars">
        {(series.length ? series : Array.from({ length: 30 }, (_, i) => ({ date: `${i}`, has_analysis: false }) as never)).map(
          (s: TimelinePayload["series"][number], i: number) => {
            const r = typeof s.healthy_rate === "number" ? s.healthy_rate : null;
            const tone = TONE_VAR[dayRiskTone(s.risk_level)] ?? "var(--ink-3)";
            const body = <i style={{ height: r === null ? "6%" : `${Math.max(8, r)}%`, background: r === null ? "var(--line-2)" : tone, animationDelay: `${i * 22}ms` }} />;
            return s.has_analysis ? (
              <Link
                key={s.date}
                to={link("/deck", s.date)}
                data-cur={s.date === date || undefined}
                onMouseMove={(e) =>
                  tip.show(
                    e,
                    <div>
                      <div className="label">{s.date} {weekday(s.date)}</div>
                      <div className="row"><span>健康设备率</span><b>{r === null ? "—" : `${r}%`}</b></div>
                      <div className="row"><span>风险等级</span><b>{DAY_RISK_LABEL[s.risk_level ?? ""] ?? s.risk_level ?? "—"}</b></div>
                    </div>,
                  )
                }
                onMouseLeave={tip.hide}
              >
                {body}
              </Link>
            ) : (
              <span key={s.date}>{body}</span>
            );
          },
        )}
      </div>
      {tip.node}
    </div>
  );
}
