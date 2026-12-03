import { ReactNode, createContext, useCallback, useContext, useMemo, useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { api, useResource } from "./api/client";
import type { Dataset, DayRow, DaysPayload } from "./api/types";
import { ErrorNote, Loader } from "./components/ui";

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

  const rawParam = params.get("date");
  const validParam = rawParam && /^\d{4}-\d{2}-\d{2}$/.test(rawParam) ? rawParam : null;
  const latest = days.data?.latest ?? null;
  const date = validParam ?? latest ?? localToday();

  const setDate = useCallback(
    (next: string) => {
      const nextParams = new URLSearchParams(location.search);
      nextParams.set("date", next);
      navigate({ pathname: location.pathname, search: `?${nextParams.toString()}` });
    },
    [navigate, location.pathname, location.search],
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

  let content = children;
  if (!validParam && days.loading) {
    content = (
      <div className="shell-boot">
        <Loader text="读取巡检日期索引" />
      </div>
    );
  } else if (!validParam && days.error && !days.data) {
    content = (
      <div className="shell-boot">
        <ErrorNote error={days.error} onRetry={days.retry} />
      </div>
    );
  }

  return <DeckContext.Provider value={value}>{content}</DeckContext.Provider>;
}

export function useDeck(): Deck {
  const ctx = useContext(DeckContext);
  if (!ctx) throw new Error("useDeck outside DeckProvider");
  return ctx;
}
