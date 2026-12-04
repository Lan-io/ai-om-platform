# Design System: 夜巡 Network Operations Cockpit (Calibrated Obsidian)

> [!NOTE]
> This document defines the ratified **Calibrated Obsidian** design system for `LAN-162` (`夜巡`, revised 2026-12-02) under `Operate` mode (`Noto Serif SC` subset + `IBM Plex Mono` + system CJK sans, dark-only WCAG AA palette, `56px` / `216px` telemetry rail, and `NO MODEL AT RUNTIME` Phase 6 honesty). Brand rules: `docs/designs/yexun-brand.md`. Presentation mode: `docs/designs/yexun-wall.md`. Structured tokens are synced in `.impeccable/design.json`.

## Ratified Token Snapshot (YAML)

```yaml
name: 夜巡 Network Operations Cockpit (Calibrated Obsidian)
description: Precision offline network operations cockpit; Operate mode; ratified in TASK-B0.
colors:
  obsidian-sunk: "#040507"
  obsidian-bg: "#08090c"
  obsidian-rail: "#0c0e13"
  obsidian-panel: "#101217"
  obsidian-panel-2: "#161920"
  ink-primary: "#f2f1ec"
  ink-secondary: "#c5c3ba"
  ink-muted: "#92918a"
  ink-decorative: "#4b4f59"
  border-hairline: "#21252d"
  border-mid: "#313744"
  border-strong: "#4b5366"
  signal-orange: "#ff6a2b"
  dawn: "#f6c28b"
  # LAN-171 stage-1 proposal (gate page time phases); final once the owner picks a direction
  ambient-night: "#131a2c"
  ambient-dawn: "#4a2616"
  ambient-day: "#1a2430"
  skyline-day: "#8a9bab"
  status-critical: "#ff453a"
  status-failed: "#e64d8c"
  status-warning: "#ff6a2b"
  status-medium: "#f0b429"
  status-parse: "#a389f4"
  status-info: "#5494f7"
  status-healthy: "#2d8a61"
  status-notrun: "#686d78"
  status-nodata: "#313640"
typography:
  wordmark:
    fontFamily: "Noto Serif SC, Songti SC, SimSun, serif"
    note: "Shipped as SVG paths for 夜巡 / 拂晓简报; the font subset covers display titles only"
    fontWeight: 900
    letterSpacing: "0.14em"
  display:
    fontFamily: "Noto Serif SC, Songti SC, SimSun, serif"
    fontSize: "clamp(1.75rem, 1.4rem + 1vw, 2.25rem)"
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: "0.04em"
  headline:
    fontFamily: "Microsoft YaHei UI, Microsoft YaHei, PingFang SC, Hiragino Sans GB, system-ui, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 700
    lineHeight: 1.3
  title:
    fontFamily: "Microsoft YaHei UI, Microsoft YaHei, PingFang SC, system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 600
    lineHeight: 1.4
  body:
    fontFamily: "Microsoft YaHei UI, Microsoft YaHei, PingFang SC, Hiragino Sans GB, system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "IBM Plex Mono, Cascadia Mono, Consolas, monospace"
    fontSize: "0.6875rem"
    fontWeight: 400
    lineHeight: 1.2
    letterSpacing: "0.08em"
  num:
    fontFamily: "IBM Plex Mono, Cascadia Mono, Consolas, monospace"
    fontSize: "1.75rem"
    fontWeight: 500
    lineHeight: 1.05
    letterSpacing: "-0.02em"
rounded:
  none: "0px"
  xs: "2px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "14px"
  lg: "18px"
  xl: "22px"
```

## Overview

### Creative North Star: "Calibrated Obsidian Telemetry Console"

`夜巡` pairs a deep calibrated obsidian canvas (`#08090c`) and silent low-chroma healthy states (`#2d8a61`) with crisp `1px` tungsten borders (`#21252d`), WCAG AA verified ink hierarchy (`--ink-3: #92918a` >= `5.5:1`), a collapsible `56px` / `216px` telemetry rail, and the 夜巡 crescent-and-patrol-light mark. It operates strictly in **Operate mode**: offline, read-only (`GET`-only `127.0.0.1:8766`), zero external assets, and `NO MODEL AT RUNTIME`.

Key characteristics:

- **Pure Dark Control-Room Consolidation**: Single `:root` dark palette (`color-scheme: dark`) with Forced Colors Mode (`@media (forced-colors: active)`) fallbacks.
- **Two-Font Offline Stack**: Strictly capped at **2 SIL OFL local families** (`Noto Serif SC` 600/900 subset for display titles + `IBM Plex Mono` 400/500 for numerics) plus system CJK sans for body text, eliminating `Geist`, `Geist Mono`, `AionDisplay`, `Oxanium`, `Atkinson Hyperlegible` and `B612 Mono`.
- **Anti-Clip Slim Rail (`56px` / `216px`)**: Collapsible rail reclaims `176px` horizontal viewport on `1440×900` laptops (`1384px` main area) and expands via non-reflow overlay on hover/focus or pinned toggle (`216px`).
- **Fluid Document Flow (Zero CSS `zoom`)**: Removes wide-screen CSS `zoom` and replaces nested scroll boxes with natural document flow supporting `Ctrl+F` and Windows DPI scaling.

## Colors

### Primary & Signal

- **Signal Orange / 巡灯** (`#ff6a2b`): The one accent. Means "look here": the patrol light in the mark, active navigation, the single focal element per screen, and `P1` warning states. Never decorative.
- **Dawn / 晓光** (`#f6c28b`): Only for 拂晓简报 surfaces and the last `/wall` scene. Not used in the daily workbench.

### Ambient Time Phases (LAN-171 proposal, gate page only)

Large, low-opacity radial light behind the gate page content; never used for text, borders, or data. Text stays on near-black. Phases and usage: `docs/designs/yexun-login.md`.

- **Ambient Night** (`#131a2c`): cold indigo sky behind the mark (night and patrol phases).
- **Ambient Dawn** (`#4a2616`): warm horizon glow in the dawn phase; paired with Dawn `#f6c28b` hairlines.
- **Ambient Day** (`#1a2430`): cold, pale sky in the day phase.
- **Skyline Day** (`#8a9bab`): day-phase horizon hairline, used at ≤ 20% opacity only.

### Neutral

- **Obsidian Sunk** (`#040507`): Recessed meter wells, rail chain dock, and status tracks.
- **Obsidian Void** (`#08090c`): Primary viewport canvas background.
- **Obsidian Rail** (`#0c0e13`): Slim navigation rail and command surface.
- **Obsidian Panel** (`#101217`): Container cards, sticky topbar, and primary table surfaces.
- **Obsidian Raised** (`#161920`): Sticky table headers, active hover states, and secondary inset surfaces.
- **Ink Primary** (`#f2f1ec`): Warm off-white primary readings and headlines (`>16:1`).
- **Ink Secondary** (`#c5c3ba`): Body text, secondary metadata, and hardware states (`~10.2:1`).
- **Ink Muted** (`#92918a`): Monospace labels, table headers, and micro-units (`>5.5:1`, WCAG AA compliant).
- **Hairline / Strong Borders** (`#21252d` / `#313744` / `#4b5366`): Crisp structural framing without ambient clutter.

### Semantic Status Roles

- **Critical / P0** (`#ff453a`): Blocking faults and critical severity badges (`#08090c` dark ink on solid badge, `5.84:1`).
- **Collection Failed** (`#e64d8c`): SSH or collection-stage failure distinct from device health faults (`#08090c` dark ink on solid badge, `5.50:1`).
- **Warning / P1** (`#ff6a2b`): Hardware/environmental faults (`#08090c` dark ink on solid orange badge, `6.97:1`).
- **Medium / P2** (`#f0b429`): Resource or link degradations (`#08090c` dark ink on solid amber badge, `10.68:1`).
- **Parse Warning / Unevaluated** (`#a389f4`): Unsupported or failed parser outputs (never conflated with healthy; `#08090c` dark ink on solid badge, `7.06:1`).
- **Info / P3** (`#5494f7`): Advisory notices such as `ntp_unsync` (`#08090c` dark ink on solid badge, `6.60:1`).
- **Silent Healthy** (`#2d8a61`): Low-glare nominal state so faults immediately dominate visual salience (`#08090c` dark ink on solid badge, `4.66:1` — smallest AA margin, do not darken `#2d8a61`).
- **Not Run / No Data / Neutral Fallback** (`#686d78` / `#313640` / `--ink-4` `#4b4f59`): Unexecuted devices, missing collection dates, or `.sev` without `data-s`; low-luminance neutral solid badges keep `#f2f1ec` light ink (`not_run` `4.59:1`, `no_data`/`none` `10.72:1`, `--ink-4` `7.25:1`).

## Typography

- **Wordmark & Display (`--font-display`)**: Local SIL OFL `Noto Serif SC` (`600`, `900`), subset to about 3,500 common characters plus fixed UI strings. The 夜巡 / 拂晓简报 wordmarks ship as SVG paths.
- **UI & Body (`--font-sans`)**: System CJK sans, `"Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Hiragino Sans GB", system-ui, sans-serif`. Not bundled.
- **Monospace & Telemetry Numerics (`--font-mono` / `--font-num`)**: Local SIL OFL `IBM Plex Mono` (`400`, `500`), Latin subset, paired with universal `font-variant-numeric: tabular-nums`.

## Layout & Signature Elements

- **Shell Architecture**: `56px` default slim rail (`--rail-w: 56px`, expands to `216px` overlay on hover/focus or pinned grid toggle), `48px` sticky top utility bar, `2px` solid divider strip (replacing decorative gradient `.ruler`), and mobile bottom tab dock (`<= 900px`).
- **夜巡 `BrandMark`**: Crescent (C1 r22 cut by C2 r20) with a `#ff6a2b` patrol light (r4) on the C1 orbit; a thicker small variant below 40px and for `favicon.svg`. Geometry and SVG paths: `docs/designs/yexun-brand.md`. Replaces the Option B1 `AxionCore`.
- **Presentation Stage (`/wall` only)**: Fixed 1920×1080 stage scaled with `transform: scale()` and letterboxed; 60px safe area; 24px minimum type; no ellipsis. Rules: `docs/designs/yexun-wall.md`.

## Do's and Don'ts

### Do

- **Do** compile every font, SVG mark, and style locally into `frontend/dist/` with `assetsInlineLimit: 0` under `CSP: default-src 'self'`.
- **Do** enforce `font-variant-numeric: tabular-nums` and `min-width: 0` / `ellipsis` on all device hostnames, IPs, scores, and deltas.
- **Do** pair every semantic color with explicit `P0`–`P3` / status text and Forced Colors Mode (`@media (forced-colors: active)`) boundaries.
- **Do** preserve `NO MODEL AT RUNTIME` accuracy in Phase 6 UI and keep `ErrorNote` actionable with an explicit Retry action.

### Don't

- **Don't** apply CSS `zoom`, `Geist`/`Geist Mono`, decorative CSS grid-line backgrounds on non-canvas containers, or left-edge stripe accents flagged by `impeccable detect`.
- **Don't** fabricate `P0`–`P3` risk grades or score deductions on client-side telemetry (e.g., `error_in_sum`).
- **Don't** lock desktop pages in global `100dvh; overflow: hidden` scroll traps that break `Ctrl+F` or Windows DPI scaling. The only exception is the `/wall` presentation stage.
- **Don't** put `will-change: transform` on the `/wall` stage or its ancestors (it rasterizes at 1080 and blurs on 4K), and don't use bitmaps there.
- **Don't** bring back the archived LAN-162 tactical draft elements (`?hud=1` / `W` mode, tactical icons, radar or dial decorations).
