import { useState, type FormEvent } from "react";
import type { LangCode, Me, Name } from "@/api/types";
import { ForwardingSection } from "@/components/forwarding/forwarding-section";
import { Button } from "@/components/kit/tactile-button";
import { cardClass, errorMessage, headingClass, inputClass, type ScreenProps } from "./common";

export type ProfileProps = ScreenProps & { onMeChange: (me: Me) => void };

const LANGUAGE_NAMES: Record<LangCode, string> = {
  uz: "O‘zbekcha",
  ru: "Русский",
  en: "English",
  kaa: "Qaraqalpaqsha",
  tg: "Тоҷикӣ",
  kk: "Қазақша",
  ky: "Кыргызча",
};

const SECTION_LINKS = [
  { href: "#/institution", labelKey: "institution.title" },
  { href: "#/outbox", labelKey: "nav.outbound" },
  { href: "#/domains", labelKey: "nav.domains" },
  { href: "#/legal/tos", labelKey: "legal.tos" },
  { href: "#/legal/privacy", labelKey: "legal.privacy" },
] as const;

function sameName(a: Name | undefined, b: Name | undefined): boolean {
  return a?.first === b?.first && a?.last === b?.last;
}

export default function Profile({ api, t, config, me, onMeChange }: ProfileProps) {
  const original = me.original_name;
  const [first, setFirst] = useState(me.display_name?.first ?? original?.first ?? "");
  const [last, setLast] = useState(me.display_name?.last ?? original?.last ?? "");
  const [nameError, setNameError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [busy, setBusy] = useState(false);

  async function saveName(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!first.trim() || !last.trim()) {
      setNameError(t("errors.validation"));
      return;
    }
    setBusy(true);
    setNameError(null);
    try {
      const updated = await api.patchMe({ display_name: { first: first.trim(), last: last.trim() } });
      setPending(!sameName(updated.display_name, original));
      onMeChange(updated);
    } catch (error) {
      setNameError(errorMessage(t, error));
    } finally {
      setBusy(false);
    }
  }

  async function changeLanguage(locale: LangCode) {
    try {
      onMeChange(await api.patchMe({ locale }));
    } catch (error) {
      setNameError(errorMessage(t, error));
    }
  }

  const providerTitle = me.provider ? config.providers[me.provider].title : "";

  return (
    <section className="flex flex-col gap-4 px-4 pb-10 pt-6">
      <h1 className={headingClass}>{t("profile.title")}</h1>

      <div className={`${cardClass} flex flex-col gap-1`}>
        <span className="text-xs text-muted-foreground">{t("profile.originalName")}</span>
        <p data-original-name className="text-base font-medium">
          {original ? `${original.first} ${original.last}` : ""}
        </p>
        <span className="text-xs text-muted-foreground">{providerTitle}</span>
      </div>

      <form onSubmit={saveName} className={`${cardClass} flex flex-col gap-4`}>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="profile-first" className="text-sm font-medium">
            {t("profile.firstName")}
          </label>
          <input id="profile-first" className={inputClass} value={first} onChange={(e) => setFirst(e.target.value)} />
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="profile-last" className="text-sm font-medium">
            {t("profile.lastName")}
          </label>
          <input id="profile-last" className={inputClass} value={last} onChange={(e) => setLast(e.target.value)} />
        </div>
        <p className="text-xs text-muted-foreground">{t("profile.displayNameHint")}</p>
        {nameError ? (
          <p role="alert" className="text-sm text-danger">
            {nameError}
          </p>
        ) : null}
        {pending ? <p className="text-sm text-muted-foreground">{t("profile.pendingApproval")}</p> : null}
        <Button type="submit" className="w-full" disabled={busy}>
          {t("profile.saveDisplayName")}
        </Button>
      </form>

      <ForwardingSection api={api} t={t} rootDomain={config.brand.root_domain} />

      <div className={`${cardClass} flex flex-col gap-1.5`}>
        <label htmlFor="profile-language" className="text-sm font-medium">
          {t("profile.language")}
        </label>
        <select
          id="profile-language"
          className={inputClass}
          value={me.locale}
          onChange={(e) => void changeLanguage(e.target.value as LangCode)}
        >
          {config.languages.map((code) => (
            <option key={code} value={code}>
              {LANGUAGE_NAMES[code]}
            </option>
          ))}
        </select>
      </div>

      <nav aria-label={t("profile.title")} className={`${cardClass} flex flex-col divide-y divide-border !p-0`}>
        {SECTION_LINKS.map((link) => (
          <a key={link.href} href={link.href} className="px-4 py-3 text-sm font-medium">
            {t(link.labelKey)}
          </a>
        ))}
        <a href="#/onboarding" className="px-4 py-3 text-sm font-medium">
          {t("profile.reverify")}
        </a>
      </nav>
    </section>
  );
}
