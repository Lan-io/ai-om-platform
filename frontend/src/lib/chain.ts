import type { DayRow, FleetPayload } from "../api/types";
import { timeOf } from "./format";

/** One stage of the nightly Task Scheduler chain (docs: PROGRESS.md §3). */
export interface ChainStage {
  key: "basic" | "standard" | "report" | "registry";
  at: string;
  en: string;
  name: string;
  done: boolean;
  /** HH:MM the stage actually started, when the day's files say so. */
  actual?: string;
  /** "22/22" style success ratio for the collection stages. */
  ratio?: string;
  note?: string;
}

/** Stage states read only from files already on disk for that day. */
export function nightlyChain(fleet: FleetPayload | null | undefined, dayRow: DayRow | undefined): ChainStage[] {
  const runs = fleet?.runs;
  const a = fleet?.analysis;
  const withheld = dayRow?.withheld_exports?.includes("registration.xlsx") ?? false;
  const hm = (v: string | undefined | null) => {
    const t = timeOf(v ?? undefined);
    return t && t !== "—" ? t.slice(0, 5) : undefined;
  };
  const ratio = (r: FleetPayload["runs"]["basic"]) => (r ? `${r.succeeded_count ?? 0}/${r.eligible_count ?? 0}` : undefined);
  return [
    { key: "basic", at: "02:30", en: "BASIC", name: "基础巡检", done: Boolean(runs?.basic), actual: hm(runs?.basic?.started_at), ratio: ratio(runs?.basic ?? null) },
    { key: "standard", at: "03:30", en: "STANDARD", name: "标准巡检", done: Boolean(runs?.standard), actual: hm(runs?.standard?.started_at), ratio: ratio(runs?.standard ?? null) },
    { key: "report", at: "04:00", en: "REPORT", name: "拂晓简报", done: Boolean(a), actual: hm(a?.generated_at) },
    {
      key: "registry",
      at: "04:15",
      en: "REGISTRY",
      name: "登记表",
      done: Boolean(dayRow?.has_registration_xlsx) || withheld,
      note: withheld ? "演示不发布" : undefined,
    },
  ];
}
