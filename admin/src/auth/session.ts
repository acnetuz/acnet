import { ApiError, type AdminApi } from "@/api/client";

export type Session =
  | { status: "authed"; telegramId: number }
  /** `linkFailed`: a login link was used and rejected (expired or already used). */
  | { status: "anonymous"; linkFailed?: boolean }
  | { status: "error"; error: unknown };

/** Reads `#token=` and removes it from the address bar and history before anything else can see it. */
export function takeToken(location: Location = window.location, history: History = window.history): string | null {
  if (!location.hash.startsWith("#token=")) return null;
  const token = new URLSearchParams(location.hash.slice(1)).get("token");
  history.replaceState(null, "", location.pathname + location.search);
  return token || null;
}

export async function startSession(api: AdminApi, token: string | null): Promise<Session> {
  try {
    const { telegram_id } = token ? await api.createSession(token) : await api.getSession();
    return { status: "authed", telegramId: telegram_id };
  } catch (error) {
    // Network failures and server errors are retryable; any 4xx means "not signed in".
    if (!(error instanceof ApiError) || error.status === 0 || error.status >= 500 || error.status === 429) {
      return { status: "error", error };
    }
    if (!token) return { status: "anonymous" };
    // A stale link does not invalidate a cookie that is still good.
    const existing = await startSession(api, null);
    return existing.status === "authed" ? existing : { status: "anonymous", linkFailed: true };
  }
}
