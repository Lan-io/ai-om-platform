import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { apiQuery, getJson } from "../api/client";
import type { HistoryPayload, OverviewPayload } from "../api/types";
import { isIsoDate } from "./date";

const HISTORY_DAYS = "14";

export type MatrixFilters = {
  sites: string[];
  roles: string[];
};

type CockpitValue = {
  date: string | null;
  overview: OverviewPayload | null;
  history: HistoryPayload | null;
  loading: boolean;
  error: string | null;
  filters: MatrixFilters;
  toggleSite: (site: string) => void;
  toggleRole: (role: string) => void;
  jumpToDate: (iso: string) => void;
};

const CockpitContext = createContext<CockpitValue | null>(null);

function toggleValue(list: string[], value: string): string[] {
  return list.includes(value) ? list.filter((item) => item !== value) : [...list, value];
}

export function CockpitProvider({ children }: { children: ReactNode }) {
  const [params] = useSearchParams();
  const date = params.get("date");
  const location = useLocation();
  const navigate = useNavigate();
  const [overview, setOverview] = useState<OverviewPayload | null>(null);
  const [history, setHistory] = useState<HistoryPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filters, setFilters] = useState<MatrixFilters>({ sites: [], roles: [] });

  const overviewPath = useMemo(() => `/api/overview${apiQuery(date)}`, [date]);
  const historyPath = useMemo(
    () => `/api/history${apiQuery(date, { days: HISTORY_DAYS })}`,
    [date],
  );

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    async function load() {
      try {
        const [nextOverview, nextHistory] = await Promise.all([
          getJson<OverviewPayload>(overviewPath),
          getJson<HistoryPayload>(historyPath),
        ]);
        if (!cancelled) {
          setOverview(nextOverview);
          setHistory(nextHistory);
          setLoading(false);
        }
      } catch (err) {
        const detail = err instanceof Error ? err.message : "load failed";
        if (!cancelled) {
          setOverview(null);
          setHistory(null);
          setError(detail);
          setLoading(false);
        }
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [overviewPath, historyPath]);

  const toggleSite = useCallback((site: string) => {
    setFilters((prev) => ({ ...prev, sites: toggleValue(prev.sites, site) }));
  }, []);

  const toggleRole = useCallback((role: string) => {
    setFilters((prev) => ({ ...prev, roles: toggleValue(prev.roles, role) }));
  }, []);

  const jumpToDate = useCallback(
    (iso: string) => {
      if (!isIsoDate(iso)) {
        return;
      }
      const nextParams = new URLSearchParams(params);
      nextParams.set("date", iso);
      const query = nextParams.toString();
      navigate(`${location.pathname}${query ? `?${query}` : ""}`);
    },
    [location.pathname, navigate, params],
  );

  const value = useMemo(
    () => ({
      date,
      overview,
      history,
      loading,
      error,
      filters,
      toggleSite,
      toggleRole,
      jumpToDate,
    }),
    [
      date,
      overview,
      history,
      loading,
      error,
      filters,
      toggleSite,
      toggleRole,
      jumpToDate,
    ],
  );

  return <CockpitContext.Provider value={value}>{children}</CockpitContext.Provider>;
}

export function useCockpit(): CockpitValue {
  const value = useContext(CockpitContext);
  if (!value) {
    throw new Error("useCockpit requires CockpitProvider");
  }
  return value;
}
