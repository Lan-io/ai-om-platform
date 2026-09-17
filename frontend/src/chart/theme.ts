import * as echarts from "echarts/core";

function readToken(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

/** Register a local ECharts theme from CSS tokens. P5T6/T7 will draw charts; this ticket does not. */
export function registerCockpitTheme(): void {
  echarts.registerTheme("cockpit", {
    backgroundColor: readToken("--color-bg"),
    textStyle: {
      color: readToken("--color-text"),
      fontFamily: readToken("--font-sans"),
    },
    color: [readToken("--color-accent")],
  });
}
