import { ReactNode, createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { api, useResource } from "./api/client";
import type { Dataset, DayRow, DaysPayload } from "./api/types";

export type Theme = "light" | "dark";

interface Deck {
  date: string;
  latest: string | null;
  dataset: Dataset;
  days: DayRow[];
  daysLoading: boolean;
  dayRow: DayRow | undefined;
  setDate: (date: string) => void;
  link: (path: string, date?: string) => string;
  theme: Theme;
  toggleTheme: () => void;
  paletteOpen: boolean;
  setPaletteOpen: (open: boolean) => void;
}

const DeckContext = createContext<Deck | null>(null);

function localToday(): string {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

function readTheme(): Theme {
  try {
    const saved = window.localStorage.getItem("aion-theme");
    if (saved === "dark" || saved === "light") return saved;
  } catch {
    /* storage may be blocked */
  }
  return "light";
}

export function DeckProvider({ children }: { children: ReactNode }) {
  const days = useResource<DaysPayload>(api.days());
  const [params] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const [theme, setTheme] = useState<Theme>(readTheme);
  const [paletteOpen, setPaletteOpen] = useState(false);

  const param = params.get("date");
  const latest = days.data?.latest ?? null;
  const date = param && /^\d{4}-\d{2}-\d{2}$/.test(param) ? param : latest ?? localToday();

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      window.localStorage.setItem("aion-theme", theme);
    } catch {
      /* ignore */
    }
  }, [theme]);

  const setDate = useCallback(
    (next: string) => navigate({ pathname: location.pathname, search: `?date=${next}` }),
    [navigate, location.pathname],
  );

  const link = useCallback((path: string, d?: string) => `${path}?date=${d ?? date}`, [date]);

  const value = useMemo<Deck>(
    () => ({
      date,
      latest,
      dataset: days.data?.dataset ?? { mode: "local", sanitized: false },
      days: days.data?.days ?? [],
      daysLoading: days.loading,
      dayRow: days.data?.days.find((d) => d.date === date),
      setDate,
      link,
      theme,
      toggleTheme: () => setTheme((t) => (t === "light" ? "dark" : "light")),
      paletteOpen,
      setPaletteOpen,
    }),
    [date, latest, days.data, days.loading, setDate, link, theme, paletteOpen],
  );

  return <DeckContext.Provider value={value}>{children}</DeckContext.Provider>;
}

export function useDeck(): Deck {
  const ctx = useContext(DeckContext);
  if (!ctx) throw new Error("useDeck outside DeckProvider");
  return ctx;
}
