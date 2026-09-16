(function () {
  var el = document.getElementById("day-data");
  if (!el || typeof echarts === "undefined") {
    return;
  }
  var data;
  try {
    data = JSON.parse(el.textContent || "{}");
  } catch (err) {
    return;
  }

  var COLOR = {
    P0: "#FF4D6D",
    P1: "#E8944A",
    P2: "#E6C15A",
    P3: "#2EE6D6",
    none: "#3DDC97",
    text: "rgba(255,255,255,0.88)",
    muted: "rgba(255,255,255,0.55)",
    divider: "#1E2A33",
    accent: "#2EE6D6",
    secondary: "#E8944A",
  };

  var FONT = "Alibaba PuHuiTi";

  function textStyle(extra) {
    var base = { color: COLOR.text, fontFamily: FONT, fontSize: 12 };
    if (extra) {
      Object.keys(extra).forEach(function (key) {
        base[key] = extra[key];
      });
    }
    return base;
  }

  function emptyOption(message) {
    return {
      animation: false,
      backgroundColor: "transparent",
      graphic: [
        {
          type: "text",
          left: "center",
          top: "middle",
          style: {
            text: message || "暂无数据",
            fill: COLOR.muted,
            font: "500 14px " + FONT,
          },
        },
      ],
    };
  }

  function init(id, option) {
    var node = document.getElementById(id);
    if (!node) {
      return;
    }
    var chart = echarts.init(node, null, { renderer: "canvas" });
    chart.setOption(option);
    window.addEventListener("resize", function () {
      chart.resize();
    });
  }

  var ring = data.ring || {};
  var inspected = Number(data.inspected_count || 0);
  var ringItems = [
    { name: "无风险", value: Number(ring.none || 0), itemStyle: { color: COLOR.none } },
    { name: "P3", value: Number(ring.P3 || 0), itemStyle: { color: COLOR.P3 } },
    { name: "P2", value: Number(ring.P2 || 0), itemStyle: { color: COLOR.P2 } },
    { name: "P1", value: Number(ring.P1 || 0), itemStyle: { color: COLOR.P1 } },
    { name: "P0", value: Number(ring.P0 || 0), itemStyle: { color: COLOR.P0 } },
  ];
  if (inspected <= 0) {
    init("chart-ring", emptyOption("暂无数据"));
  } else {
    init("chart-ring", {
      animation: false,
      backgroundColor: "transparent",
      legend: {
        bottom: 0,
        textStyle: textStyle({ color: COLOR.muted }),
        data: ["无风险", "P3", "P2", "P1", "P0"],
      },
      tooltip: { trigger: "item" },
      series: [
        {
          name: "今日健康环",
          type: "pie",
          radius: ["46%", "68%"],
          avoidLabelOverlap: true,
          label: {
            color: COLOR.text,
            fontFamily: FONT,
            formatter: "{b} {c}",
          },
          data: ringItems,
        },
      ],
    });
  }

  var trend = data.trend || {};
  var dates = trend.dates || [];
  var abnormal = trend.abnormal || [];
  var p0p1 = trend.p0_p1 || [];
  init("chart-trend", {
    animation: false,
    backgroundColor: "transparent",
    legend: {
      top: 0,
      textStyle: textStyle({ color: COLOR.muted }),
      data: ["异常设备", "P0+P1"],
    },
    tooltip: { trigger: "axis" },
    grid: { left: 40, right: 16, top: 36, bottom: 32 },
    xAxis: {
      type: "category",
      data: dates,
      axisLine: { lineStyle: { color: COLOR.divider } },
      axisLabel: textStyle({ color: COLOR.muted, fontSize: 11 }),
    },
    yAxis: {
      type: "value",
      minInterval: 1,
      min: 0,
      axisLine: { show: false },
      splitLine: { lineStyle: { color: COLOR.divider } },
      axisLabel: textStyle({ color: COLOR.muted }),
    },
    series: [
      {
        name: "异常设备",
        type: "line",
        data: abnormal,
        showSymbol: dates.length <= 14,
        itemStyle: { color: COLOR.accent },
        lineStyle: { color: COLOR.accent, width: 2 },
      },
      {
        name: "P0+P1",
        type: "line",
        data: p0p1,
        showSymbol: dates.length <= 14,
        itemStyle: { color: COLOR.secondary },
        lineStyle: { color: COLOR.secondary, width: 2 },
      },
    ],
  });

  var levels = data.levels || {};
  init("chart-levels", {
    animation: false,
    backgroundColor: "transparent",
    legend: {
      top: 0,
      textStyle: textStyle({ color: COLOR.muted }),
      data: ["台数"],
    },
    tooltip: { trigger: "axis" },
    grid: { left: 40, right: 16, top: 36, bottom: 28 },
    xAxis: {
      type: "category",
      data: ["P0", "P1", "P2", "P3"],
      axisLine: { lineStyle: { color: COLOR.divider } },
      axisLabel: textStyle({ color: COLOR.muted }),
    },
    yAxis: {
      type: "value",
      minInterval: 1,
      min: 0,
      axisLine: { show: false },
      splitLine: { lineStyle: { color: COLOR.divider } },
      axisLabel: textStyle({ color: COLOR.muted }),
    },
    series: [
      {
        name: "台数",
        type: "bar",
        barWidth: 28,
        data: [
          { value: Number(levels.P0 || 0), itemStyle: { color: COLOR.P0 } },
          { value: Number(levels.P1 || 0), itemStyle: { color: COLOR.P1 } },
          { value: Number(levels.P2 || 0), itemStyle: { color: COLOR.P2 } },
          { value: Number(levels.P3 || 0), itemStyle: { color: COLOR.P3 } },
        ],
      },
    ],
  });
})();
