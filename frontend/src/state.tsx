import { ReactNode, createContext, useCallback, useContext, useMemo, useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { api, useResource } from "./api/client";
import type { Dataset, DayRow, DaysPayload } from "./api/types";

interface Deck {
  date: string;
  latest: string | null;
  dataset: Dataset;
  days: DayRow[];
  daysLoading: boolean;
  dayRow: DayRow | undefined;
  setDate: (date: string) => void;
  link: (path: string, date?: string) => string;
  paletteOpen: boolean;
  setPaletteOpen: (open: boolean) => void;
}

const DeckContext = createContext<Deck | null>(null);

function localToday(): string {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export function DeckProvider({ children }: { children: ReactNode }) {
  const days = useResource<DaysPayload>(api.days());
  const [params] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const [paletteOpen, setPaletteOpen] = useState(false);

  const param = params.get("date");
  const latest = days.data?.latest ?? null;
  const date = param && /^\d{4}-\d{2}-\d{2}$/.test(param) ? param : latest ?? localToday();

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
      paletteOpen,
      setPaletteOpen,
    }),
    [date, latest, days.data, days.loading, setDate, link, paletteOpen],
  );

  return <DeckContext.Provider value={value}>{children}</DeckContext.Provider>;
}

export function useDeck(): Deck {
  const ctx = useContext(DeckContext);
  if (!ctx) throw new Error("useDeck outside DeckProvider");
  return ctx;
}
