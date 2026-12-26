import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ArrowLeft, ArrowLeftRight, Mail, PenLine, User, type LucideIcon } from "lucide-react";
import type { ApiClient } from "@/api/client";
import type { Me, PublicConfig } from "@/api/types";
import { createTranslator, resolveLanguage, type Translator } from "@/i18n";
import Compose from "@/screens/Compose";
import Domains from "@/screens/Domains";
import Institution from "@/screens/Institution";
import Legal, { type LegalDoc } from "@/screens/Legal";
import Mailboxes from "@/screens/Mailboxes";
import Onboarding, { emptyDraft, type SignUpDraft } from "@/screens/Onboarding";
import Outbox from "@/screens/Outbox";
import Profile from "@/screens/Profile";
import Transfers from "@/screens/Transfers";
import type { ScreenProps } from "@/screens/common";

const BRAND_ICON = "/brand/icon.svg";

type TabName = "mailboxes" | "compose" | "transfers" | "profile";
type SecondaryName = "institution" | "outbox" | "domains" | "onboarding";

export type Route = { name: TabName | SecondaryName } | { name: "legal"; doc: LegalDoc };

const TABS: { name: TabName; label: string; icon: LucideIcon }[] = [
  { name: "mailboxes", label: "nav.mailboxes", icon: Mail },
  { name: "compose", label: "nav.compose", icon: PenLine },
  { name: "transfers", label: "nav.transfers", icon: ArrowLeftRight },
  { name: "profile", label: "nav.profile", icon: User },
];

const SECONDARY: readonly string[] = ["institution", "outbox", "domains", "onboarding"];
const TAB_NAMES: readonly string[] = TABS.map((tab) => tab.name);

// Unverified users see only onboarding and the legal documents; everything else needs verification.
export function resolveRoute(hash: string, verified: boolean): Route {
  const [section = "", arg = ""] = hash.replace(/^#?\/?/, "").split("/");
  if (section === "legal" && (arg === "tos" || arg === "privacy")) return { name: "legal", doc: arg };
  if (!verified) return { name: "onboarding" };
  if (section === "") return { name: "mailboxes" };
  if (TAB_NAMES.includes(section) || SECONDARY.includes(section)) return { name: section as TabName | SecondaryName };
  return { name: "mailboxes" };
}

function useHash(): string {
  const [hash, setHash] = useState(() => window.location.hash);
  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return hash;
}

function renderRoute(route: Route, props: ScreenProps, onMeChange: (me: Me) => void, draft: { current: SignUpDraft }): ReactNode {
  switch (route.name) {
    case "mailboxes":
      return <Mailboxes {...props} />;
    case "compose":
      return <Compose {...props} />;
    case "transfers":
      return <Transfers {...props} />;
    case "profile":
      return <Profile {...props} onMeChange={onMeChange} />;
    case "institution":
      return <Institution {...props} />;
    case "outbox":
      return <Outbox {...props} />;
    case "domains":
      return <Domains {...props} />;
    case "onboarding":
      return <Onboarding {...props} onMeChange={onMeChange} draft={draft} />;
    case "legal":
      return <Legal {...props} doc={route.doc} />;
  }
}

function TabBar({ t, active }: { t: Translator; active: TabName }) {
  return (
    <nav className="fixed inset-x-0 bottom-0 mx-auto flex max-w-md border-t border-border bg-background pb-[env(safe-area-inset-bottom)]">
      {TABS.map((tab) => {
        const Icon = tab.icon;
        const isActive = tab.name === active;
        return (
          <a
            key={tab.name}
            href={`#/${tab.name === "mailboxes" ? "" : tab.name}`}
            aria-current={isActive ? "page" : undefined}
            className={`flex flex-1 flex-col items-center gap-0.5 py-2 text-xs ${isActive ? "text-brand-text" : "text-muted-foreground"}`}
          >
            <Icon className="size-5" aria-hidden="true" />
            {t(tab.label)}
          </a>
        );
      })}
    </nav>
  );
}

export type AppProps = {
  api: ApiClient;
  config: PublicConfig;
  me: Me;
  telegramCode: string | null;
  onMeChange: (me: Me) => void;
};

export function App({ api, config, me, telegramCode, onMeChange }: AppProps) {
  const hash = useHash();
  const draft = useRef<SignUpDraft>(emptyDraft());
  const t = useMemo(() => createTranslator(resolveLanguage({ userLocale: me.locale, telegramCode })), [me.locale, telegramCode]);
  const route = resolveRoute(hash, me.verified);
  const props: ScreenProps = { api, t, config, me };
  const tab = TABS.find((item) => item.name === route.name);

  return (
    <div className="mx-auto flex min-h-dvh max-w-md flex-col bg-background text-foreground">
      {route.name === "onboarding" && !me.verified ? null : (
        <header className="flex h-14 items-center gap-3 px-4">
          {["institution", "outbox", "domains", "onboarding"].includes(route.name) ? (
            <a href="#/profile" className="flex items-center gap-2 text-sm text-muted-foreground">
              <ArrowLeft className="size-4" aria-hidden="true" />
              {t("common.back")}
            </a>
          ) : (
            <img src={BRAND_ICON} alt={config.brand.name} width={72} height={32} className="h-8 w-18" />
          )}
        </header>
      )}
      <main className="flex flex-1 flex-col pb-24">{renderRoute(route, props, onMeChange, draft)}</main>
      {tab ? <TabBar t={t} active={tab.name} /> : null}
    </div>
  );
}
