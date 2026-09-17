import { apiQuery } from "../api/client";

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

export function isIsoDate(value: string | null | undefined): value is string {
  return typeof value === "string" && ISO_DATE.test(value);
}

/** Path plus current `?date=` only. Empty date means "today" (omit the query). */
export function withDate(path: string, date: string | null | undefined): string {
  const query = apiQuery(isIsoDate(date) ? date : null);
  return `${path}${query}`;
}

export function dashboardHref(date: string | null | undefined): string {
  return withDate("/", date);
}

export function dayHref(date: string | null | undefined): string {
  return withDate("/day", date);
}
