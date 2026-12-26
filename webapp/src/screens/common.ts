import { ApiError, type ApiClient } from "@/api/client";
import type { Me, PublicConfig } from "@/api/types";
import type { Translator } from "@/i18n";

/** Dependencies every authenticated screen receives from the app shell. */
export type ScreenProps = {
  api: ApiClient;
  t: Translator;
  config: PublicConfig;
  me: Me;
};

/** Maps an API or network failure to a localized message. */
export function errorMessage(t: Translator, error: unknown): string {
  if (error instanceof ApiError) {
    const key: Record<number, string> = {
      400: "errors.validation",
      401: "errors.unauthorized",
      403: "errors.forbidden",
      404: "errors.not_found",
      409: "errors.conflict",
      422: "errors.validation",
      429: "errors.rate_limited",
    };
    if (error.code === "transfer_pending" || error.code === "reserved_local_part") return t(`errors.${error.code}`);
    return t(key[error.status] ?? "errors.generic");
  }
  if (error instanceof TypeError) return t("errors.network");
  return t("errors.generic");
}

/** Flat card surface on theme tokens. */
export const cardClass = "rounded-xl border border-border bg-card p-4 text-foreground";

export const inputClass =
  "min-h-11 w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground outline-none focus-visible:border-brand-text focus-visible:ring-2 focus-visible:ring-ring aria-invalid:border-danger";

export const headingClass = "text-2xl font-semibold tracking-tight";
