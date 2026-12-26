import en from "./en.json";
import ru from "./ru.json";
import uz from "./uz.json";

export const LANGUAGES = ["en", "ru", "uz"] as const;
export type Lang = (typeof LANGUAGES)[number];
export type Key = keyof typeof en;
export type T = (key: Key, vars?: Record<string, string | number>) => string;

export const dictionaries: Record<Lang, Record<Key, string>> = { en, ru, uz };

const STORAGE_KEY = "acnet-admin-lang";
const isLang = (value: unknown): value is Lang => LANGUAGES.includes(value as Lang);

export function initialLang(): Lang {
  const stored = localStorage.getItem(STORAGE_KEY);
  if (isLang(stored)) return stored;
  const browser = navigator.language.slice(0, 2);
  return isLang(browser) ? browser : "uz";
}

export function storeLang(lang: Lang) {
  localStorage.setItem(STORAGE_KEY, lang);
}

export function createT(lang: Lang): T {
  return (key, vars) => {
    const text = dictionaries[lang][key];
    return vars ? text.replace(/\{(\w+)\}/g, (match, name: string) => String(vars[name] ?? match)) : text;
  };
}
