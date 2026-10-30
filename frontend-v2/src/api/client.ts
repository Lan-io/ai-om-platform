import { useEffect, useState } from "react";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

// Read-only API on 127.0.0.1; responses for a past date never change, so a session
// cache keeps navigation instant. Today's data is refreshed by reload.
const cache = new Map<string, Promise<unknown>>();

export function fetchJson<T>(url: string): Promise<T> {
  const hit = cache.get(url);
  if (hit) return hit as Promise<T>;
  const request = fetch(url, { headers: { Accept: "application/json" } }).then(async (res) => {
    const body = await res.json().catch(() => null);
    if (!res.ok) {
      cache.delete(url);
      const code = body && typeof body.error === "string" ? body.error : "http_error";
      const message = body && typeof body.message === "string" ? body.message : res.statusText;
      throw new ApiError(res.status, code, message);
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
}

export function useResource<T>(url: string | null): Resource<T> {
  const [state, setState] = useState<Resource<T>>({ data: null, error: null, loading: !!url });
  useEffect(() => {
    if (!url) {
      setState({ data: null, error: null, loading: false });
      return;
    }
    let alive = true;
    setState((prev) => ({ data: prev.data, error: null, loading: true }));
    fetchJson<T>(url).then(
      (data) => alive && setState({ data, error: null, loading: false }),
      (error: Error) => alive && setState({ data: null, error, loading: false }),
    );
    return () => {
      alive = false;
    };
  }, [url]);
  return state;
}

export const api = {
  days: () => "/api/v2/days",
  fleet: (date: string) => `/api/v2/fleet?date=${encodeURIComponent(date)}`,
  timeline: (date: string, days: number) =>
    `/api/v2/timeline?date=${encodeURIComponent(date)}&days=${days}`,
  device: (id: string, date: string) =>
    `/api/v2/device/${encodeURIComponent(id)}?date=${encodeURIComponent(date)}`,
  deviceTrend: (id: string, date: string, days: number) =>
    `/api/v2/device/${encodeURIComponent(id)}/trend?date=${encodeURIComponent(date)}&days=${days}`,
  export: (name: string, date: string) => `/export/${name}?date=${encodeURIComponent(date)}`,
};
