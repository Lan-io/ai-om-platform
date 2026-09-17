import { ApiError, apiQuery } from "../api/client";

export const EXPORT_DAILY_HTML_PATH = "/export/daily_inspection.html";
export const EXPORT_REGISTRATION_XLSX_PATH = "/export/registration.xlsx";

export const EXPORT_FILES = [
  EXPORT_DAILY_HTML_PATH,
  EXPORT_REGISTRATION_XLSX_PATH,
] as const;

export type ExportKind = "daily_inspection.html" | "registration.xlsx";

export const EXPORT_LABELS: Record<ExportKind, string> = {
  "daily_inspection.html": "日报 HTML",
  "registration.xlsx": "登记表 xlsx",
};

export const EXPORT_MISSING_COPY = "该日无此归档";

export function exportPath(kind: ExportKind): string {
  if (kind === "daily_inspection.html") {
    return EXPORT_DAILY_HTML_PATH;
  }
  return EXPORT_REGISTRATION_XLSX_PATH;
}

export function exportHref(kind: ExportKind, date: string | null): string {
  return `${exportPath(kind)}${apiQuery(date)}`;
}

export async function downloadArchive(
  kind: ExportKind,
  date: string | null,
): Promise<"ok" | "missing" | "error"> {
  const href = exportHref(kind, date);
  try {
    const response = await fetch(href);
    if (!response.ok) {
      let code: string | null = null;
      try {
        const body = (await response.json()) as { error?: unknown };
        if (typeof body.error === "string") {
          code = body.error;
        }
      } catch {
        code = null;
      }
      if (code === "export_missing" || response.status === 404) {
        return "missing";
      }
      return "error";
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = kind;
    link.click();
    URL.revokeObjectURL(url);
    return "ok";
  } catch (err) {
    if (err instanceof ApiError && (err.code === "export_missing" || err.status === 404)) {
      return "missing";
    }
    return "error";
  }
}
