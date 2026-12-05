import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

// Read-only API on 127.0.0.1. A session cache keeps navigation instant; the auto
// refresh below clears it so an open page (a /wall screen left on for days) picks up
// the next night's data without a reload.
const cache = new Map<string, Promise<unknown>>();

// LAN-172: periodic refresh. The data changes about once a night (registration at
// 04:15 rebuilds the index). While the page is visible, every REFRESH_MS the cache is
// dropped and every mounted resource refetches in place; a page that comes back into
// view after REFRESH_MS refreshes at once. A refresh never blanks the page or shows a
// loader, and a failed refresh keeps the last good data (a 401 still goes to the gate).
export const REFRESH_MS = 5 * 60 * 1000;
let refreshGeneration = 0;
const refreshListeners = new Set<() => void>();

export function refreshAll(): void {
  cache.clear();
  refreshGeneration += 1;
  for (const listener of refreshListeners) listener();
}

function subscribeRefresh(listener: () => void): () => void {
  refreshListeners.add(listener);
  return () => {
    refreshListeners.delete(listener);
  };
}

function getRefreshGeneration(): number {
  return refreshGeneration;
}

/** Mount once (DeckProvider). Ticks only while the document is visible. */
export function useAutoRefresh(intervalMs: number = REFRESH_MS): void {
  useEffect(() => {
    let last = Date.now();
    const tick = () => {
      if (document.visibilityState !== "visible") return;
      if (Date.now() - last < intervalMs) return;
      last = Date.now();
      refreshAll();
    };
    const timer = window.setInterval(tick, Math.min(intervalMs, 60_000));
    document.addEventListener("visibilitychange", tick);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [intervalMs]);
}

// Only set to true when /api/days returns the proxy gate header (lowercase check, no uppercase brand string in bundle).
let gateDetected = false;
const gateListeners = new Set<() => void>();

function markGateDetected(): void {
  if (gateDetected) return;
  gateDetected = true;
  for (const listener of gateListeners) listener();
}

function subscribeGate(listener: () => void): () => void {
  gateListeners.add(listener);
  return () => {
    gateListeners.delete(listener);
  };
}

function getGateSnapshot(): boolean {
  return gateDetected;
}

export function useGateActive(): boolean {
  return useSyncExternalStore(subscribeGate, getGateSnapshot, getGateSnapshot);
}

export function fetchJson<T>(url: string): Promise<T> {
  const hit = cache.get(url);
  if (hit) return hit as Promise<T>;
  const request = fetch(url, { headers: { Accept: "application/json" } }).then(async (res) => {
    const body = await res.json().catch(() => null);
    if (!res.ok) {
      cache.delete(url);
      const code = body && typeof body.error === "string" ? body.error : "http_error";
      // Behind the access gate (aiom / cloud demo), nginx answers 401 {"error":"unauthorized"}
      // once the 8-hour session expires or the code is changed. Go back to the gate page
      // instead of showing a data error. The local cockpit API never returns 401.
      if (res.status === 401 && code === "unauthorized") {
        window.location.assign(`${import.meta.env.BASE_URL}_gate/`);
      }
      const message = body && typeof body.message === "string" ? body.message : res.statusText;
      throw new ApiError(res.status, code, message);
    }
    if (url === api.days() && res.headers.get("x-aion-gate")?.trim() === "1") {
      markGateDetected();
    }
    return body as T;
  });
  request.catch(() => cache.delete(url));
  cache.set(url, request);
  return request;
}

export interface Resource<T> {
  data: T | null;
  error: ApiError | Error | null;
  loading: boolean;
  retry: () => void;
}

export function useResource<T>(url: string | null): Resource<T> {
  const [nonce, setNonce] = useState(0);
  const generation = useSyncExternalStore(subscribeRefresh, getRefreshGeneration, getRefreshGeneration);
  // The url and refresh generation of the last successful load.
  const loadedRef = useRef<{ url: string | null; generation: number }>({ url: null, generation: -1 });
  const [state, setState] = useState<{ data: T | null; error: ApiError | Error | null; loading: boolean }>({
    data: null,
    error: null,
    loading: !!url,
  });

  const retry = useCallback(() => {
    if (url) cache.delete(url);
    setNonce((n) => n + 1);
  }, [url]);

  useEffect(() => {
    if (!url) {
      setState({ data: null, error: null, loading: false });
      return;
    }
    let alive = true;
    // Same url already shown, only the refresh generation moved: refetch silently.
    const silent = loadedRef.current.url === url && loadedRef.current.generation !== generation;
    if (!silent) setState((prev) => ({ data: prev.data, error: null, loading: true }));
    fetchJson<T>(url).then(
      (data) => {
        if (!alive) return;
        loadedRef.current = { url, generation };
        setState({ data, error: null, loading: false });
      },
      (error: Error) => {
        if (!alive || silent) return;
        setState({ data: null, error, loading: false });
      },
    );
    return () => {
      alive = false;
    };
  }, [url, nonce, generation]);

  return { ...state, retry };
}

// Deploy prefix. "/" on the collector; a sub-path build (AION_BASE=/aion/) puts the
// app, its API calls and exports under that path behind a reverse proxy.
export const BASE = import.meta.env.BASE_URL.endsWith("/") ? import.meta.env.BASE_URL : `${import.meta.env.BASE_URL}/`;
export const ROUTER_BASENAME = BASE === "/" ? undefined : BASE.replace(/\/$/, "");

export const api = {
  days: () => `${BASE}api/days`,
  fleet: (date: string) => `${BASE}api/fleet?date=${encodeURIComponent(date)}`,
  timeline: (date: string, days: number) =>
    `${BASE}api/timeline?date=${encodeURIComponent(date)}&days=${days}`,
  device: (id: string, date: string) =>
    `${BASE}api/device/${encodeURIComponent(id)}?date=${encodeURIComponent(date)}`,
  deviceTrend: (id: string, date: string, days: number) =>
    `${BASE}api/device/${encodeURIComponent(id)}/trend?date=${encodeURIComponent(date)}&days=${days}`,
  export: (name: string, date: string) => `${BASE}export/${name}?date=${encodeURIComponent(date)}`,
  backups: (month: string) => `${BASE}api/backups?month=${encodeURIComponent(month)}`,
  backupFile: (date: string, id: string) =>
    `${BASE}export/backup/${encodeURIComponent(date)}/${encodeURIComponent(id)}.cfg`,
};
