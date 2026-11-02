import { ReactNode, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

export function useSize<T extends HTMLElement>(): [React.RefObject<T>, { width: number; height: number }] {
  const ref = useRef<T>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      const box = entries[0]?.contentRect;
      if (box) setSize({ width: Math.round(box.width), height: Math.round(box.height) });
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, size];
}

export interface TipState {
  x: number;
  y: number;
  content: ReactNode;
}

export function useTip() {
  const [tip, setTip] = useState<TipState | null>(null);
  const show = useCallback((e: { clientX: number; clientY: number }, content: ReactNode) => {
    setTip({ x: e.clientX, y: e.clientY, content });
  }, []);
  const hide = useCallback(() => setTip(null), []);
  const node = tip ? <Tip {...tip} /> : null;
  return { show, hide, node };
}

/**
 * Cursor-following tooltip. Rendered into <body> through a portal: an ancestor with a
 * transform, filter or animation (e.g. `.page` rise, the blurred top bar) would
 * otherwise become the containing block of `position: fixed` and offset the tip.
 * Placement is written straight to the element before paint, so it never lags a frame.
 */
function Tip({ x, y, content }: TipState) {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const gap = 16;
    const w = el.offsetWidth;
    const h = el.offsetHeight;
    let left = x + gap;
    let top = y + gap;
    let side = "br";
    if (left + w > window.innerWidth - 8) {
      left = x - w - gap;
      side = "bl";
    }
    if (top + h > window.innerHeight - 8) {
      top = y - h - gap;
      side = side === "br" ? "tr" : "tl";
    }
    el.style.transform = `translate3d(${Math.max(8, Math.round(left))}px, ${Math.max(8, Math.round(top))}px, 0)`;
    el.dataset.side = side;
    el.dataset.ready = "1";
  }, [x, y, content]);
  return createPortal(
    <div ref={ref} className="tip tip-float" role="tooltip">
      <i className="tip-mark" aria-hidden />
      {content}
    </div>,
    document.body,
  );
}

export function niceMax(value: number, floor = 1): number {
  const v = Math.max(value, floor);
  const mag = Math.pow(10, Math.floor(Math.log10(v)));
  const n = v / mag;
  const step = n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10;
  return step * mag;
}
