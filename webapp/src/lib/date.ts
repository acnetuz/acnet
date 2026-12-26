import type { LangCode } from "@/api/types";

const english = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short" });
// Browsers lack month names for several of our languages ("2026 M12 20"), so the rest use digits.
const numeric = new Intl.DateTimeFormat("ru-RU", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export function formatDateTime(iso: string, locale: LangCode): string {
  return (locale === "en" ? english : numeric).format(new Date(iso));
}
