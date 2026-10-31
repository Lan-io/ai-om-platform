import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { BrandMark, DatasetBadge } from "../components/ui";
import { useDeck } from "../state";

const LEAVE_MS = 520;

/**
 * Entry gate. Deliberately shows no fleet data: a single drawn object,
 * the wordmark and one way in. Pressing Enter or the button plays a
 * shutter and opens the system home (/home).
 */
export default function Gate() {
  const navigate = useNavigate();
  const { theme, toggleTheme, dataset } = useDeck();
  const [leaving, setLeaving] = useState(false);

  const enter = useCallback(() => {
    if (leaving) return;
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (reduce) {
      navigate("/home");
      return;
    }
    setLeaving(true);
    window.setTimeout(() => navigate("/home", { state: { fromGate: true } }), LEAVE_MS);
  }, [leaving, navigate]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Enter" || e.repeat) return;
      if ((e.target as HTMLElement)?.closest("button:not(.gate-enter),a,input,select")) return;
      e.preventDefault();
      enter();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [enter]);

  return (
    <div className={`gate${leaving ? " is-leaving" : ""}`}>
      <div className="gate-grid" aria-hidden />
      <Crop pos="tl" code="A1" />
      <Crop pos="tr" code="A2" />
      <Crop pos="bl" code="B1" />
      <Crop pos="br" code="B2" />

      <header className="gate-top">
        <div className="gate-brand">
          <BrandMark />
          <span className="brand-word">AION</span>
        </div>
        <div className="gate-top-r">
          {dataset.mode === "demo" ? <DatasetBadge /> : <span className="gate-tag mono">READ-ONLY</span>}
          <button className="gate-theme" onClick={toggleTheme} title="切换主题" aria-label="切换主题">
            {theme === "light" ? "◐" : "◑"}
          </button>
        </div>
      </header>

      <main className="gate-main">
        <div className="gate-kicker mono">
          <span>[</span>
          <span className="gate-kicker-sig">■</span>
          <span>00 / ENTRY</span>
          <span>]</span>
        </div>

        <Emblem />

        <h1 className="gate-word" aria-label="AION">
          {"AION".split("").map((ch, i) => (
            <span key={i} style={{ animationDelay: `${120 + i * 70}ms` }}>
              {ch}
            </span>
          ))}
        </h1>
        <p className="gate-sub">
          <span>网络运维驾驶舱</span>
          <span className="gate-sub-sep" />
          <span className="mono">NETWORK OPERATIONS COCKPIT</span>
        </p>

        <div className="gate-cta">
          <button className="gate-enter" onClick={enter}>
            <span className="gate-enter-sq" aria-hidden />
            <span className="gate-enter-text">进入系统</span>
            <span className="gate-enter-key mono" aria-hidden>
              ENTER ↵
            </span>
            <span className="gate-enter-arrow" aria-hidden>
              →
            </span>
          </button>
        </div>
      </main>

      <footer className="gate-foot mono">
        <span>READ-ONLY&nbsp;&nbsp;/&nbsp;&nbsp;OFFLINE&nbsp;&nbsp;/&nbsp;&nbsp;LOCAL</span>
        <span className="gate-foot-ruler" aria-hidden />
        <span>AI-OM PLATFORM · REV 2026.10</span>
      </footer>

      <div className="gate-shutter" aria-hidden>
        <span className="gate-shutter-line" />
        <span className="gate-shutter-label mono">OPENING · AION</span>
      </div>
    </div>
  );
}

function Crop({ pos, code }: { pos: "tl" | "tr" | "bl" | "br"; code: string }) {
  return (
    <span className={`gate-crop ${pos}`} aria-hidden>
      <i />
      <b className="mono">{code}</b>
    </span>
  );
}

/** The brand glyph drawn as a technical plate: ring of ticks, crosshair, dimensions, scan. */
function Emblem() {
  const ticks = Array.from({ length: 120 }, (_, i) => i);
  return (
    <div className="gate-emblem" aria-hidden>
      <svg viewBox="0 0 360 360" className="gate-emblem-svg">
        {/* crosshair */}
        <line x1="0" y1="180" x2="360" y2="180" className="g-hair" />
        <line x1="180" y1="0" x2="180" y2="360" className="g-hair" />

        {/* rotating tick ring */}
        <g className="g-ring">
          <circle cx="180" cy="180" r="150" className="g-circle" />
          {ticks.map((i) => {
            const major = i % 10 === 0;
            const a = (i / ticks.length) * Math.PI * 2;
            const r1 = 150;
            const r2 = major ? 138 : 144;
            return (
              <line
                key={i}
                x1={180 + Math.cos(a) * r1}
                y1={180 + Math.sin(a) * r1}
                x2={180 + Math.cos(a) * r2}
                y2={180 + Math.sin(a) * r2}
                className={major ? "g-tick major" : "g-tick"}
              />
            );
          })}
          <rect x="176" y="22" width="8" height="8" className="g-index" />
        </g>
        <circle cx="180" cy="180" r="118" className="g-circle dashed" />

        {/* glyph: frame + leads + core */}
        <rect x="120" y="120" width="120" height="120" className="g-frame" />
        <path d="M180 76V120M180 240V284M76 180H120M240 180H284" className="g-lead" />
        <circle cx="180" cy="76" r="3" className="g-pin" />
        <circle cx="180" cy="284" r="3" className="g-pin" />
        <circle cx="76" cy="180" r="3" className="g-pin" />
        <circle cx="284" cy="180" r="3" className="g-pin" />
        <rect x="156" y="156" width="48" height="48" className="g-core" />

        {/* scan line inside the frame */}
        <clipPath id="gate-clip">
          <rect x="121" y="121" width="118" height="118" />
        </clipPath>
        <g clipPath="url(#gate-clip)">
          <rect x="121" y="121" width="118" height="2" className="g-scan" />
        </g>

        {/* dimensions */}
        <g className="g-dim">
          <line x1="120" y1="104" x2="172" y2="104" />
          <line x1="188" y1="104" x2="240" y2="104" />
          <line x1="120" y1="98" x2="120" y2="110" />
          <line x1="240" y1="98" x2="240" y2="110" />
          <text x="146" y="98" textAnchor="middle">
            120.00
          </text>
          <line x1="204" y1="156" x2="222" y2="138" />
          <line x1="222" y1="138" x2="234" y2="138" />
          <text x="226" y="133">
            48
          </text>
          <text x="30" y="36">
            PLATE 00
          </text>
          <text x="330" y="36" textAnchor="end">
            1 : 1
          </text>
          <text x="30" y="334">
            ∅ 300
          </text>
          <text x="330" y="334" textAnchor="end">
            R.O.
          </text>
        </g>
      </svg>
    </div>
  );
}
