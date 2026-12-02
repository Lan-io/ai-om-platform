import type { CSSProperties } from "react";
import { YexunWordmark } from "./YexunWordmark";

export type MarkVariant = "auto" | "standard" | "small";
export type MarkTone = "dark" | "light";

/**
 * 夜巡 crescent-and-patrol-light mark (64-unit grid, docs/designs/yexun-brand.md).
 * Below 40px switches automatically to the thicker small-size geometry.
 */
export function YexunMark({
  size = 32,
  variant = "auto",
  tone = "dark",
  className = "yexun-mark",
  label,
}: {
  size?: number;
  variant?: MarkVariant;
  tone?: MarkTone;
  className?: string;
  label?: string;
}) {
  const small = variant === "small" || (variant === "auto" && size < 40);
  const moon = tone === "light" ? "#15161a" : "#f2f1ec";
  const patrol = tone === "light" ? "#d24c16" : "#ff6a2b";
  return (
    <svg
      className={className}
      viewBox="0 0 64 64"
      width={size}
      height={size}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
    >
      {small ? (
        <>
          <path d="M30.62 10.04A22 22 0 1 0 53.13 38.14A18 18 0 0 1 30.62 10.04Z" fill={moon} />
          <circle cx="49.18" cy="18.26" r="5.5" fill={patrol} />
        </>
      ) : (
        <>
          <path d="M26.65 10.66A22 22 0 1 0 51.66 41.88A20 20 0 1 1 26.65 10.66Z" fill={moon} />
          <circle cx="49.17" cy="18.25" r="4" fill={patrol} />
        </>
      )}
    </svg>
  );
}

/** 拂晓简报 sub-mark for daily report surfaces (docs/designs/assets/fuxiao-mark.svg). */
export function FuxiaoMark({
  size = 24,
  tone = "dark",
  className = "fuxiao-mark",
  label,
}: {
  size?: number;
  tone?: MarkTone;
  className?: string;
  label?: string;
}) {
  const sun = tone === "light" ? "#15161a" : "#f2f1ec";
  const horizon = tone === "light" ? "#d24c16" : "#ff6a2b";
  const rays = tone === "light" ? "#6b6a64" : "#92918a";
  return (
    <svg
      className={className}
      viewBox="0 0 64 64"
      width={size}
      height={size}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
    >
      <path d="M14 41A18 18 0 0 1 50 41Z" fill={sun} />
      <rect x="6" y="44" width="52" height="4" rx="2" fill={horizon} />
      <path d="M18 53H46M25 59H39" stroke={rays} strokeWidth="2.5" strokeLinecap="round" />
    </svg>
  );
}

/**
 * Horizontal brand lockup: Mark + Wordmark (SVG path) + vertical rule + "网络巡检驾驶舱 / NIGHTWATCH".
 * Mark-to-wordmark gap equals 2× patrol-light diameter per docs/designs/yexun-brand.md.
 */
export function YexunLockup({
  compact = false,
  markSize,
  className = "",
}: {
  compact?: boolean;
  markSize?: number;
  className?: string;
}) {
  const size = markSize ?? (compact ? 28 : 44);
  const small = size < 40;
  const patrolDiameter = size * ((small ? 11 : 8) / 64);
  const markGap = Math.max(8, Math.round(patrolDiameter * 2));
  const wordHeight = compact ? 15 : 22;

  return (
    <span
      className={`yexun-lockup${compact ? " compact" : ""}${className ? ` ${className}` : ""}`}
      style={{ "--mark-gap": `${markGap}px` } as CSSProperties}
    >
      <YexunMark size={size} />
      <YexunWordmark height={wordHeight} className="yexun-lockup-word" />
      <span className="yexun-lockup-sep" aria-hidden />
      <span className="yexun-lockup-sub">
        <span>网络巡检驾驶舱</span>
        <span aria-hidden>NIGHTWATCH</span>
      </span>
    </span>
  );
}
