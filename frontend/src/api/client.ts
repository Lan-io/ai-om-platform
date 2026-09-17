export class ApiError extends Error {
  readonly status: number;
  readonly code: string | null;

  constructor(message: string, status: number, code: string | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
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
    throw new ApiError(`HTTP ${response.status}`, response.status, code);
  }
  return (await response.json()) as T;
}

export function apiQuery(date: string | null, extra?: Record<string, string>): string {
  const params = new URLSearchParams();
  if (date) {
    params.set("date", date);
  }
  if (extra) {
    for (const [key, value] of Object.entries(extra)) {
      params.set(key, value);
    }
  }
  const text = params.toString();
  return text === "" ? "" : `?${text}`;
}
