import { LANGUAGES, type Lang } from "@/i18n";

const NAMES: Record<Lang, string> = { en: "English", ru: "Русский", uz: "O‘zbekcha" };

export function LanguageSelect({ label, value, onChange }: { label: string; value: Lang; onChange: (lang: Lang) => void }) {
  return (
    <select
      aria-label={label}
      value={value}
      onChange={(e) => onChange(e.target.value as Lang)}
      className="h-9 rounded-md border border-input bg-background px-2 text-sm"
    >
      {LANGUAGES.map((lang) => (
        <option key={lang} value={lang}>
          {NAMES[lang]}
        </option>
      ))}
    </select>
  );
}
