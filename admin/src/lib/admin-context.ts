import { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { AdminApi } from "@/api/client";
import type { Lang, T } from "@/i18n";

export type AdminContextValue = {
  api: AdminApi;
  t: T;
  lang: Lang;
  /** Refetches the pending counts after a decision. */
  refreshSummary: () => void;
  /** Announces a completed action. */
  notify: (message: string) => void;
};

export const AdminContext = createContext<AdminContextValue | null>(null);

export function useAdmin(): AdminContextValue {
  const value = useContext(AdminContext);
  if (!value) throw new Error("AdminContext is missing");
  return value;
}

export type Resource<T> = { data?: T; error?: unknown; loading: boolean; reload: () => void };

/** Loads `load()` whenever `key` changes; keeps the previous data while reloading and drops stale responses. */
export function useResource<T>(key: string, load: () => Promise<T>): Resource<T> {
  const [state, setState] = useState<{ data?: T; error?: unknown; loading: boolean }>({ loading: true });
  const [attempt, setAttempt] = useState(0);
  const reload = useCallback(() => setAttempt((n) => n + 1), []);

  useEffect(() => {
    let alive = true;
    setState((prev) => ({ data: prev.data, loading: true }));
    load().then(
      (data) => alive && setState({ data, loading: false }),
      (error: unknown) => alive && setState({ error, loading: false }),
    );
    return () => {
      alive = false;
    };
    // `load` is intentionally not a dependency: `key` identifies the request.
  }, [key, attempt]);

  return { ...state, reload };
}
