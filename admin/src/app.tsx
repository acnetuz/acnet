import { useEffect, useMemo, useState, type ReactNode } from "react";
import type { AdminApi } from "@/api/client";
import type { DomainStatus, InstitutionStatus, MailboxStatus, OutboundStatus, Summary, TransferStatus } from "@/api/types";
import { startSession, takeToken, type Session } from "@/auth/session";
import { ErrorState } from "@/components/kit/error-state";
import { Button } from "@/components/kit/tactile-button";
import { ResourceView } from "@/components/molecules/resource-view";
import { LanguageSelect } from "@/components/organisms/language-select";
import { Login } from "@/components/organisms/login";
import { Shell } from "@/components/organisms/shell";
import { createT, initialLang, storeLang, type Lang } from "@/i18n";
import { AdminContext, useResource, type Resource } from "@/lib/admin-context";
import { errorMessage } from "@/lib/errors";
import { parseRoute, type Route } from "@/lib/route";
import { Addresses } from "@/screens/addresses";
import { Domains } from "@/screens/domains";
import { OutboundMail } from "@/screens/outbound";
import { Overview } from "@/screens/overview";
import { Recipients } from "@/screens/recipients";
import { Schools } from "@/screens/schools";
import { Transfers } from "@/screens/transfers";
import { Users } from "@/screens/users";

export type AppProps = {
  api: AdminApi;
  /** Started once, outside React, so a single-use token is never exchanged twice. */
  initialSession: Promise<Session>;
  /** Registers the handler the API client calls when the cookie stops working. */
  onExpired: (handler: () => void) => void;
};

export function App({ api, initialSession, onExpired }: AppProps) {
  const [lang, setLang] = useState<Lang>(initialLang);
  const [session, setSession] = useState<Session | null>(null);
  const t = useMemo(() => createT(lang), [lang]);

  useEffect(() => {
    onExpired(() => setSession({ status: "anonymous" }));
    let alive = true;
    initialSession.then((value) => alive && setSession(value));
    // A fresh login link opened in this tab only changes the fragment.
    const onHash = () => {
      const token = takeToken();
      if (token) void startSession(api, token).then(setSession);
    };
    window.addEventListener("hashchange", onHash);
    return () => {
      alive = false;
      window.removeEventListener("hashchange", onHash);
    };
  }, [api, initialSession, onExpired]);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const language = (
    <LanguageSelect
      label={t("common.language")}
      value={lang}
      onChange={(next) => {
        storeLang(next);
        setLang(next);
      }}
    />
  );

  if (!session) {
    return <p role="status" className="flex min-h-dvh items-center justify-center text-sm text-muted-foreground">{t("common.loading")}</p>;
  }
  if (session.status === "anonymous") return <Login t={t} linkFailed={session.linkFailed} language={language} />;
  if (session.status === "error") {
    return (
      <main className="flex min-h-dvh items-center justify-center p-4">
        <ErrorState
          title={t("error.load")}
          description={errorMessage(t, session.error)}
          action={
            <Button
              variant="secondary"
              onClick={() => {
                setSession(null);
                void startSession(api, null).then(setSession);
              }}
            >
              {t("common.retry")}
            </Button>
          }
        />
      </main>
    );
  }

  return (
    <Console
      api={api}
      lang={lang}
      telegramId={session.telegramId}
      language={language}
      onLoggedOut={() => setSession({ status: "anonymous" })}
    />
  );
}

type ConsoleProps = {
  api: AdminApi;
  lang: Lang;
  telegramId: number;
  language: ReactNode;
  onLoggedOut: () => void;
};

function Console({ api, lang, telegramId, language, onLoggedOut }: ConsoleProps) {
  const [hash, setHash] = useState(window.location.hash);
  const [notice, setNotice] = useState("");
  const summary = useResource("summary", () => api.getSummary());
  const t = useMemo(() => createT(lang), [lang]);
  const route = parseRoute(hash);

  useEffect(() => {
    const onHash = () => {
      setHash(window.location.hash);
      setNotice("");
      summary.reload();
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, [summary.reload]);

  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(""), 4000);
    return () => clearTimeout(timer);
  }, [notice]);

  const context = useMemo(
    () => ({ api, t, lang, refreshSummary: summary.reload, notify: setNotice }),
    [api, t, lang, summary.reload],
  );

  async function logout() {
    try {
      await api.deleteSession();
      onLoggedOut();
    } catch (error) {
      // The cookie is still valid: saying "signed out" would be untrue.
      setNotice(errorMessage(t, error));
    }
  }

  return (
    <AdminContext value={context}>
      <Shell t={t} page={route.page} summary={summary.data} telegramId={telegramId} headerActions={language} onLogout={logout}>
        <Page key={hash} route={route} summary={summary} />
      </Shell>
      <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-4 z-50 flex justify-center px-4">
        {notice ? <p className="rounded-md bg-foreground px-4 py-2 text-sm text-background">{notice}</p> : null}
      </div>
    </AdminContext>
  );
}

function Page({ route, summary }: { route: Route; summary: Resource<Summary> }) {
  // Without `?status=`, queues open on what needs a decision; `?status=` is only set by overview links.
  const initial = <S extends string>(fallback: S | "") => (route.status ?? fallback) as S | "";

  switch (route.page) {
    case "schools":
      return <Schools initialStatus={initial<InstitutionStatus>("pending")} />;
    case "addresses":
      return <Addresses initialStatus={initial<MailboxStatus>("")} />;
    case "transfers":
      return <Transfers initialStatus={initial<TransferStatus>("pending")} />;
    case "outbound":
      return <OutboundMail initialStatus={initial<OutboundStatus>("pending")} />;
    case "domains":
      return <Domains initialStatus={initial<DomainStatus>("pending_admin")} />;
    case "users":
      return <Users />;
    case "recipients":
      return <Recipients />;
    case "overview":
      return (
        <ResourceView resource={summary}>
          {(data) => (
            <div className="space-y-5">
              <Overview summary={data} />
            </div>
          )}
        </ResourceView>
      );
  }
}
