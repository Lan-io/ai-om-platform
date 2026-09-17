import * as echarts from "echarts/core";

export function readToken(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

/** Register a local ECharts theme from CSS tokens. Charts read colors from tokens.css. */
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
