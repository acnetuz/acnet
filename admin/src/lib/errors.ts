import { ApiError } from "@/api/client";
import type { Key, T } from "@/i18n";
import { dictionaries } from "@/i18n";

export function errorMessage(t: T, error: unknown): string {
  if (error instanceof ApiError) {
    const key = `error.${error.code}`;
    if (key in dictionaries.en) return t(key as Key);
  }
  return t("error.generic");
}
