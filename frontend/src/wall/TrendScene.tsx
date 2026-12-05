import type { FleetPayload, TimelinePayload } from "../api/types";
import { STATUS_COLOR } from "../lib/fleet";
import { buildTrendModel } from "./model";

export function TrendScene({
  timeline,
  fleet,
  date,
}: {
  timeline: TimelinePayload;
  fleet: FleetPayload;
  date: string;
}) {
  const model = buildTrendModel(timeline, fleet, date);
  const pts = model.points;
  const n = pts.length;

  const L = 110;
  const R = 1740;
  const T = 30;
  const B = 380;
  const bT = 442;
  const bB = 532;
  const bw = n > 20 ? 28 : 46;

  const xOf = (i: number) => (n <= 1 ? (L + R) / 2 : L + ((R - L) * i) / (n - 1));
  const yOf = (rate: number) => B - ((B - T) * (rate - model.yMin)) / Math.max(1, 100 - model.yMin);

  // Build disconnected SVG segments where has_analysis is false or healthy_rate is null (no interpolation).
  const segments: { d: string; areaD: string }[] = [];
  let curSeg: [number, number][] = [];
  const flushSeg = () => {
    if (curSeg.length >= 2) {
      const d = `M${curSeg.map((p) => `${p[0]} ${p[1]}`).join(" L")}`;
      const areaD = `M${curSeg[0][0]} ${B} ${curSeg.map((p) => `L${p[0]} ${p[1]}`).join(" ")} L${curSeg[curSeg.length - 1][0]} ${B}Z`;
      segments.push({ d, areaD });
    }
    curSeg = [];
  };
  pts.forEach((p, i) => {
    if (p.hasAnalysis && p.healthyRate !== null) {
      curSeg.push([xOf(i), yOf(p.healthyRate)]);
    } else {
      flushSeg();
    }
  });
  flushSeg();

  const stepPx = n > 1 ? (R - L) / (n - 1) : R - L;
  const skipAlt = stepPx < 96;
  const showLabelAt = (i: number) => !skipAlt || i % 2 === 0 || i === n - 1;
  let currentIdx = -1;
  for (let i = pts.length - 1; i >= 0; i -= 1) {
    if (pts[i].isCurrent && pts[i].healthyRate !== null) {
      currentIdx = i;
      break;
    }
  }
  let prevValidRate: number | null = null;
  for (let i = currentIdx - 1; i >= 0; i -= 1) {
    if (pts[i].hasAnalysis && pts[i].healthyRate !== null) {
      prevValidRate = pts[i].healthyRate;
      break;
    }
  }
  const curRate = currentIdx >= 0 ? pts[currentIdx].healthyRate : null;
  const curY = curRate !== null ? yOf(curRate) : 0;
  const placeBelow =
    curRate !== null &&
    prevValidRate !== null &&
    prevValidRate > curRate &&
    curY < B - 44;

  return (
    <div className="wall-trend">
      <div className="wall-trend-head">
        <div>
          <div className="wall-trend-lab">今日健康率</div>
          <div className="wall-trend-big">
            {model.todayRate === null ? "—" : `${model.todayRate}%`}
          </div>
        </div>
        <div className="wall-trend-side">
          <span className="wall-trend-lab">14 天平均</span>
          <strong>{model.avgRate === null ? "—" : `${model.avgRate}%`}</strong>
        </div>
        <div className="wall-trend-side">
          <span className="wall-trend-lab">14 天最低</span>
          <strong>{model.minRate === null ? "—" : `${model.minRate}%`}</strong>
        </div>
        <div className="wall-trend-side">
          <span className="wall-trend-lab">P0 天数</span>
          <strong>{model.p0Days}</strong>
        </div>
      </div>

      <svg
        className="wall-chart"
        viewBox="0 0 1800 590"
        role="img"
        aria-label="最近 14 天健康设备率与需处理设备数"
      >
        <defs>
          <linearGradient id="wall-trend-area" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor={STATUS_COLOR.healthy} stopOpacity="0.24" />
            <stop offset="1" stopColor={STATUS_COLOR.healthy} stopOpacity="0" />
          </linearGradient>
        </defs>

        {model.yTicks.map((v) => (
          <g key={v}>
            <line
              x1={L}
              x2={R}
              y1={yOf(v)}
              y2={yOf(v)}
              stroke="#21252d"
              strokeWidth="1.5"
            />
            <text
              x={L - 18}
              y={yOf(v) + 8}
              textAnchor="end"
              fontSize="24"
              fill="#92918a"
              fontFamily="Yexun Mono, monospace"
            >
              {v}%
            </text>
          </g>
        ))}

        {segments.map((seg, idx) => (
          <g key={idx}>
            <path d={seg.areaD} fill="url(#wall-trend-area)" />
            <path
              d={seg.d}
              fill="none"
              stroke={STATUS_COLOR.healthy}
              strokeWidth="4"
              strokeLinejoin="round"
            />
          </g>
        ))}

        {pts.map((p, i) => {
          if (!p.hasAnalysis || p.healthyRate === null) {
            return null;
          }
          const cx = xOf(i);
          const cy = yOf(p.healthyRate);
          const isCur = i === currentIdx;
          return (
            <circle
              key={`pt-${p.date}`}
              cx={cx}
              cy={cy}
              r={isCur ? 10 : 6}
              fill={STATUS_COLOR.healthy}
              stroke={STATUS_COLOR.healthy}
              strokeWidth="2"
            />
          );
        })}

        {currentIdx >= 0 && curRate !== null ? (
          <text
            x={xOf(currentIdx) - 14}
            y={placeBelow ? curY + 32 : Math.max(28, curY - 20)}
            textAnchor="end"
            fontSize="26"
            fill="#f2f1ec"
            fontFamily="Yexun Mono, monospace"
          >
            {curRate}%
          </text>
        ) : null}

        <text x={L} y={420} fontSize="24" fill="#92918a">
          需处理设备（有 P0–P2 的台数）
        </text>

        <line x1={L - 30} x2={R + 30} y1={bB} y2={bB} stroke="#313744" strokeWidth="2" />

        {pts.map((p, i) => {
          const cx = xOf(i);
          const hgt =
            p.needAction === null
              ? 0
              : Math.round((p.needAction / model.maxNeedAction) * (bB - bT));
          return (
            <g key={`bar-${p.date}`}>
              {p.needAction !== null ? (
                <>
                  <rect
                    x={cx - bw / 2}
                    y={bB - Math.max(hgt, p.needAction > 0 ? 6 : 0)}
                    width={bw}
                    height={Math.max(hgt, p.needAction > 0 ? 6 : 0)}
                    rx="4"
                    fill={p.barColor}
                  />
                  <text
                    x={cx}
                    y={bB - Math.max(hgt, p.needAction > 0 ? 6 : 0) - 10}
                    textAnchor="middle"
                    fontSize="24"
                    fill={p.isCurrent ? "#f2f1ec" : "#92918a"}
                    fontFamily="Yexun Mono, monospace"
                  >
                    {p.needAction}
                  </text>
                </>
              ) : !skipAlt ? (
                <text
                  x={cx}
                  y={bB - 12}
                  textAnchor="middle"
                  fontSize="24"
                  fill="#92918a"
                >
                  {p.hasAnalysis ? "无数据" : "无简报"}
                </text>
              ) : (
                <circle
                  cx={cx}
                  cy={bB - 18}
                  r={5}
                  fill="#08090c"
                  stroke="#686d78"
                  strokeWidth="2"
                />
              )}

              {showLabelAt(i) ? (
                <text
                  x={cx}
                  y={576}
                  textAnchor="middle"
                  fontSize="24"
                  fill={p.isCurrent ? "#f2f1ec" : "#92918a"}
                  fontFamily="Yexun Mono, monospace"
                >
                  {p.shortDate}
                </text>
              ) : null}
            </g>
          );
        })}
      </svg>
    </div>
  );
}
