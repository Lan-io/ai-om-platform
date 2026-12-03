import { useCallback, useEffect, useMemo, useState, type MouseEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { api, useResource } from "../api/client";
import type { FleetPayload, TimelinePayload } from "../api/types";
import { YexunMark } from "../components/YexunMark";
import { YexunWordmark } from "../components/YexunWordmark";
import { useDeck } from "../state";
import { DeliveryScene } from "./DeliveryScene";
import { FleetScene } from "./FleetScene";
import { OverviewScene } from "./OverviewScene";
import { RisksScene } from "./RisksScene";
import { TrendScene } from "./TrendScene";
import { WALL_SCENES, buildShortNameMap, formatHM, parseSceneId } from "./model";
import "./wall.css";

interface StagePlacement {
  scale: number;
  left: number;
  top: number;
}

function computePlacement(): StagePlacement {
  if (typeof window === "undefined") {
    return { scale: 1, left: 0, top: 0 };
  }
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const scale = Math.min(vw / 1920, vh / 1080);
  const left = Math.floor((vw - 1920 * scale) / 2);
  const top = Math.floor((vh - 1080 * scale) / 2);
  return { scale, left, top };
}

export default function Wall() {
  const {
    date,
    dataset,
    days,
    daysLoading,
    daysError,
    retryDays,
    hasValidDateParam,
    dateReady,
    dayRow,
  } = useDeck();

  const [searchParams, setSearchParams] = useSearchParams();
  const sceneId = parseSceneId(searchParams.get("scene"));
  const sceneIndex = WALL_SCENES.findIndex((s) => s.id === sceneId);
  const activeScene = WALL_SCENES[sceneIndex] ?? WALL_SCENES[0];
  const locked = searchParams.get("lock") === "1";

  const [helpOpen, setHelpOpen] = useState(false);
  const [placement, setPlacement] = useState<StagePlacement>(computePlacement);

  const fleet = useResource<FleetPayload>(dateReady ? api.fleet(date) : null);
  const timeline = useResource<TimelinePayload>(dateReady ? api.timeline(date, 14) : null);

  useEffect(() => {
    const update = () => setPlacement(computePlacement());
    window.addEventListener("resize", update);
    const vv = window.visualViewport;
    vv?.addEventListener("resize", update);
    return () => {
      window.removeEventListener("resize", update);
      vv?.removeEventListener("resize", update);
    };
  }, []);

  const goTo = useCallback(
    (index: number) => {
      if (locked) return;
      const target = WALL_SCENES[(index + WALL_SCENES.length) % WALL_SCENES.length];
      const next = new URLSearchParams(searchParams);
      next.set("scene", target.id);
      setSearchParams(next, { replace: true });
    },
    [locked, searchParams, setSearchParams],
  );

  // Error priority & targeted retry:
  // 1) daysError blocks only when URL has no valid ?date=
  // 2) fleet.error
  // 3) timeline.error on trend scene
  const blockingDaysError = !hasValidDateParam ? daysError : null;
  const activeError =
    blockingDaysError ??
    fleet.error ??
    (sceneId === "trend" ? timeline.error : null);

  const retryActiveError = useCallback(() => {
    if (blockingDaysError) {
      retryDays();
    } else if (fleet.error) {
      fleet.retry();
    } else if (sceneId === "trend" && timeline.error) {
      timeline.retry();
    }
  }, [blockingDaysError, retryDays, fleet, sceneId, timeline]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const k = e.key;
      const lower = k.toLowerCase();

      if (lower === "h" || k === "?") {
        e.preventDefault();
        setHelpOpen((prev) => !prev);
        return;
      }
      if (k === "Escape") {
        setHelpOpen(false);
        return;
      }
      if (lower === "f") {
        e.preventDefault();
        try {
          if (document.fullscreenElement) {
            document.exitFullscreen().catch(() => {});
          } else {
            document.documentElement.requestFullscreen?.().catch(() => {});
          }
        } catch {
          // silent per spec
        }
        return;
      }
      if (lower === "r" && activeError) {
        e.preventDefault();
        retryActiveError();
        return;
      }
      if (locked) return;

      if (k === "ArrowRight" || k === "PageDown" || k === " ") {
        if (e.repeat) return;
        e.preventDefault();
        goTo(sceneIndex + 1);
      } else if (k === "ArrowLeft" || k === "PageUp") {
        if (e.repeat) return;
        e.preventDefault();
        goTo(sceneIndex - 1);
      } else if (/^[1-5]$/.test(k)) {
        if (e.repeat) return;
        goTo(Number(k) - 1);
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [locked, sceneIndex, goTo, activeError, retryActiveError]);

  const onViewportClick = useCallback(
    (e: MouseEvent<HTMLDivElement>) => {
      const target = e.target as HTMLElement | null;
      if (helpOpen) {
        if (!target?.closest(".wall-help")) {
          setHelpOpen(false);
        }
        return;
      }
      if (locked) return;
      if (target?.closest(".wall-foot, .wall-help, button")) return;
      const vw = window.innerWidth;
      if (vw <= 0) return;
      const ratio = e.clientX / vw;
      if (ratio > 2 / 3) goTo(sceneIndex + 1);
      else if (ratio < 1 / 3) goTo(sceneIndex - 1);
    },
    [helpOpen, locked, goTo, sceneIndex],
  );

  const shortNames = useMemo(
    () => buildShortNameMap(fleet.data?.devices ?? []),
    [fleet.data?.devices],
  );

  const latestAnalysisDay = useMemo(
    () => days.find((d) => d.has_analysis)?.date ?? null,
    [days],
  );

  const isLoading =
    (!hasValidDateParam && daysLoading) ||
    (!activeError && (!dateReady || (fleet.loading && !fleet.data))) ||
    (!activeError && sceneId === "trend" && timeline.loading && !timeline.data);

  const generatedHM = formatHM(fleet.data?.analysis?.generated_at);

  let body = null;
  if (activeError) {
    body = (
      <div className="wall-state">
        <div className="wall-state-error">
          <span>数据读取失败：{activeError.message}</span>
          <span>
            按 <kbd className="wall-kbd">R</kbd> 重试
          </span>
        </div>
      </div>
    );
  } else if (!isLoading && fleet.data) {
    if (!fleet.data.analysis) {
      body = (
        <div className="wall-state">
          <div className="wall-state-title">该日还没有拂晓简报</div>
          {latestAnalysisDay ? (
            <div className="wall-state-sub">
              最近有拂晓简报的日期：<span className="wall-data">{latestAnalysisDay}</span>
            </div>
          ) : null}
        </div>
      );
    } else if (sceneId === "overview") {
      body = <OverviewScene fleet={fleet.data} dayRow={dayRow} shortNames={shortNames} />;
    } else if (sceneId === "fleet") {
      body = <FleetScene fleet={fleet.data} shortNames={shortNames} locked={locked} />;
    } else if (sceneId === "risks") {
      body = <RisksScene fleet={fleet.data} shortNames={shortNames} />;
    } else if (sceneId === "trend" && timeline.data) {
      body = <TrendScene timeline={timeline.data} fleet={fleet.data} date={date} />;
    } else if (sceneId === "delivery") {
      body = <DeliveryScene fleet={fleet.data} dayRow={dayRow} />;
    }
  }

  return (
    <div className="wall-viewport" onClick={onViewportClick}>
      <div
        className={`wall-stage${locked ? " is-locked" : ""}`}
        style={{
          left: `${placement.left}px`,
          top: `${placement.top}px`,
          transform: `scale(${placement.scale})`,
        }}
      >
        <div className="wall-frame">
          <header className="wall-top">
            <YexunMark size={44} />
            <YexunWordmark height={30} />
            <span className="wall-top-sep" aria-hidden="true" />
            <span className="wall-top-scene">{activeScene.name}</span>
            <div className="wall-top-meta">
              {dataset.mode === "demo" ? (
                <span className="wall-demo-badge">演示数据 · 已脱敏</span>
              ) : null}
              <span>
                巡检日<strong className="wall-data">{hasValidDateParam || dateReady ? date : "—"}</strong>
              </span>
              <span>
                拂晓简报<strong className="wall-data">{generatedHM}</strong>
              </span>
            </div>
          </header>

          <main className="wall-main">{body}</main>

          {!locked ? (
            <footer className="wall-foot">
              {WALL_SCENES.map((s, idx) => (
                <button
                  key={s.id}
                  type="button"
                  className={`wall-seg${s.id === sceneId ? " is-on" : ""}`}
                  onClick={(ev) => {
                    ev.stopPropagation();
                    goTo(idx);
                  }}
                >
                  <span className="wall-seg-bar" aria-hidden="true" />
                  <span>{s.name}</span>
                </button>
              ))}
              <span className="wall-hint">
                <span>
                  <kbd className="wall-kbd">←</kbd>
                  <kbd className="wall-kbd">→</kbd> 翻页
                </span>
                <span>
                  <kbd className="wall-kbd">1</kbd>–<kbd className="wall-kbd">5</kbd> 跳屏
                </span>
                <span>
                  <kbd className="wall-kbd">F</kbd> 全屏
                </span>
                <span>
                  <kbd className="wall-kbd">H</kbd> 说明
                </span>
              </span>
            </footer>
          ) : null}
        </div>

        {helpOpen ? (
          <div className="wall-help" role="dialog" aria-label="展示模式操作说明">
            <h2>展示模式怎么用</h2>
            <ul>
              <li>
                <kbd className="wall-kbd">→</kbd> <kbd className="wall-kbd">PgDn</kbd>{" "}
                <kbd className="wall-kbd">空格</kbd> 下一屏，<kbd className="wall-kbd">←</kbd>{" "}
                <kbd className="wall-kbd">PgUp</kbd> 上一屏。翻页笔可直接用，也可点击画面左右两侧翻页。
              </li>
              <li>
                <kbd className="wall-kbd">1</kbd>–<kbd className="wall-kbd">5</kbd> 直接跳到某一屏，
                <kbd className="wall-kbd">F</kbd> 切换全屏，<kbd className="wall-kbd">H</kbd> /{" "}
                <kbd className="wall-kbd">Esc</kbd> 关闭说明。
              </li>
              <li>
                画面按 1920×1080 等比缩放并预留四周 60px 安全区，无滚动条、不裁切。
              </li>
              <li>
                多屏投放：每块屏开一个窗口，加参数锁定一屏，例如{" "}
                <code>/wall?scene=fleet&amp;lock=1</code>。锁定后隐藏页脚且不响应翻页。
              </li>
              <li>不自动轮播，讲到哪一屏由讲的人决定。</li>
            </ul>
          </div>
        ) : null}
      </div>
    </div>
  );
}
