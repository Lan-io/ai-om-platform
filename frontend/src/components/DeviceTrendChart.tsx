import { useEffect, useRef } from "react";
import * as echarts from "echarts/core";
import { LineChart } from "echarts/charts";
import {
  GridComponent,
  LegendComponent,
  TooltipComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { readToken } from "../chart/theme";
import { CLOCK_UNTRUSTED_COPY } from "../device/format";
import type { TrendPoint } from "../device/history";

echarts.use([LineChart, GridComponent, TooltipComponent, LegendComponent, CanvasRenderer]);

type Props = {
  points: TrendPoint[];
  clockUntrusted: boolean;
};

export function DeviceTrendChart({ points, clockUntrusted }: Props) {
  const elRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = elRef.current;
    if (!el) {
      return;
    }
    const chart = echarts.init(el, "cockpit");
    const accent = readToken("--color-accent");
    const warn = readToken("--color-warn");
    const muted = readToken("--color-muted");
    const text = readToken("--color-text");
    const border = readToken("--color-border");
    const surface = readToken("--color-surface");

    chart.setOption({
      animation: false,
      backgroundColor: surface,
      textStyle: { color: text, fontFamily: readToken("--font-sans") },
      color: [accent, warn],
      grid: { left: 44, right: 16, top: 28, bottom: 28 },
      tooltip: { trigger: "axis" },
      legend: {
        data: ["CPU", "内存"],
        textStyle: { color: muted },
      },
      xAxis: {
        type: "category",
        data: points.map((point) => point.date),
        boundaryGap: false,
        axisLabel: {
          color: muted,
          formatter: (value: string) => {
            const parts = value.split("-");
            return parts.length === 3 ? `${parts[1]}-${parts[2]}` : value;
          },
        },
        axisLine: { lineStyle: { color: border } },
      },
      yAxis: {
        type: "value",
        min: 0,
        max: 100,
        axisLabel: { color: muted, formatter: "{value}%" },
        splitLine: { lineStyle: { color: border } },
        axisLine: { show: false },
      },
      series: [
        {
          name: "CPU",
          type: "line",
          connectNulls: false,
          showSymbol: true,
          symbolSize: 6,
          data: points.map((point) => point.cpu),
          lineStyle: { width: 2, color: accent },
          itemStyle: { color: accent },
        },
        {
          name: "内存",
          type: "line",
          connectNulls: false,
          showSymbol: true,
          symbolSize: 6,
          data: points.map((point) => point.mem),
          lineStyle: { width: 2, color: warn },
          itemStyle: { color: warn },
        },
      ],
    });

    const observer = new ResizeObserver(() => {
      chart.resize();
    });
    observer.observe(el);
    return () => {
      observer.disconnect();
      chart.dispose();
    };
  }, [points]);

  return (
    <section className="panel">
      <h2>近 14 日 CPU / 内存</h2>
      {clockUntrusted ? (
        <p className="overview-missing">{CLOCK_UNTRUSTED_COPY}</p>
      ) : null}
      <div ref={elRef} className="trend-chart" role="img" aria-label="CPU 与内存趋势" />
      <p className="muted-copy">缺值断开，不把空点画成 0。横轴为采集日。</p>
    </section>
  );
}
