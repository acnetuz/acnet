import botconfig from "../../../config/botconfig.json";
import uz from "./uz.json";
import ru from "./ru.json";
import en from "./en.json";
import kaa from "./kaa.json";
import tg from "./tg.json";
import kk from "./kk.json";
import ky from "./ky.json";

export type Lang = (typeof botconfig.languages)[number];
export type Messages = Record<string, string>;

export const languages = botconfig.languages as Lang[];
export const defaultLang = botconfig.default_language as Lang;

export const messages: Record<Lang, Messages> = { uz, ru, en, kaa, tg, kk, ky };

/** Values from botconfig that may be interpolated into copy as {name}. */
export const brandVars: Record<string, string> = {
  brand: botconfig.brand.name,
  bot: `@${botconfig.brand.bot_username}`,
  support: botconfig.brand.support_email,
  domain: botconfig.brand.root_domain,
  mx: botconfig.brand.mx_host,
  noreply: `no-reply@${botconfig.brand.root_domain}`,
};

export function t(lang: Lang, key: string, vars: Record<string, string> = {}): string {
  const raw = messages[lang][key] ?? messages[defaultLang][key];
  if (raw === undefined) throw new Error(`Missing i18n key: ${key}`);
  return raw.replace(/\{(\w+)\}/g, (match, name: string) => vars[name] ?? brandVars[name] ?? match);
}

/** Path of a page in a given language. Default language has no prefix. */
export function localePath(lang: Lang, page = ""): string {
  const clean = page.replace(/^\/+|\/+$/g, "");
  const prefix = lang === defaultLang ? "" : `/${lang}`;
  return `${prefix}/${clean}`.replace(/\/+$/, "") || "/";
}

export function isLang(value: string): value is Lang {
  return (languages as string[]).includes(value);
}

/** Endonyms for the language switcher. */
export const languageNames: Record<Lang, string> = {
  uz: "O‘zbekcha",
  ru: "Русский",
  en: "English",
  kaa: "Qaraqalpaqsha",
  tg: "Тоҷикӣ",
  kk: "Қазақша",
  ky: "Кыргызча",
};
