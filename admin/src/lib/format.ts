// Browsers lack Uzbek month names ("2026 M12 20"), so Uzbek gets the numeric 20.12.2026 form.
const numeric = { day: "2-digit", month: "2-digit", year: "numeric" } as const;

export function formatDate(iso: string, lang: string): string {
  const date = new Date(iso);
  return lang === "uz"
    ? date.toLocaleString("ru-RU", { ...numeric, hour: "2-digit", minute: "2-digit" })
    : date.toLocaleString(lang, { dateStyle: "medium", timeStyle: "short" });
}

export function formatDay(iso: string, lang: string): string {
  const date = new Date(iso);
  return lang === "uz" ? date.toLocaleDateString("ru-RU", numeric) : date.toLocaleDateString(lang, { dateStyle: "medium" });
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export const userName = (user: { name: string; telegram_id: number }) => user.name || `ID ${user.telegram_id}`;

export const isTelegramId = (value: string) => /^[1-9]\d{0,14}$/.test(value);
