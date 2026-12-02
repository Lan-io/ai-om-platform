import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { YexunMark } from "../components/YexunMark";
import { YexunWordmark } from "../components/YexunWordmark";
import { DatasetBadge } from "../components/ui";
import { useDeck } from "../state";

const LEAVE_MS = 520;

/**
 * Entry gate. Deliberately shows no fleet data: a single drawn object,
 * the wordmark and one way in. Pressing Enter or the button plays a
 * shutter and opens the system home (/home).
 */
export default function Gate() {
  const navigate = useNavigate();
  const { dataset } = useDeck();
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
          <YexunMark size={26} />
          <YexunWordmark height={17} />
        </div>
        <div className="gate-top-r">
          {dataset.mode === "demo" ? <DatasetBadge /> : <span className="gate-tag mono">READ-ONLY</span>}
        </div>
      </header>

      <main className="gate-main">
        <div className="gate-kicker mono">
          <span>[</span>
          <span className="gate-kicker-sig">■</span>
          <span>00 / ENTRY</span>
          <span>]</span>
        </div>

        <div className="gate-emblem" aria-hidden>
          <YexunMark size={112} />
        </div>

        <h1 className="gate-word">
          <YexunWordmark height={72} />
        </h1>
        <p className="gate-sub">
          <span>网络巡检驾驶舱</span>
          <span className="gate-sub-sep" />
          <span className="mono">NIGHTWATCH</span>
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
        <span>NIGHTWATCH · 网络巡检驾驶舱</span>
      </footer>

      <div className="gate-shutter" aria-hidden>
        <span className="gate-shutter-line" />
        <span className="gate-shutter-label mono">OPENING · NIGHTWATCH</span>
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
