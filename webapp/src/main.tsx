import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "./index.css";
import { createApiClient, type ApiClient } from "@/api/client";
import type { Me, PublicConfig } from "@/api/types";
import { ErrorState } from "@/components/kit/error-state";
import { Button } from "@/components/kit/tactile-button";
import { applyBrand, loadPublicConfig } from "./config";
import { App } from "./app";
import { createTranslator, resolveLanguage, type Translator } from "./i18n";
import { createMockApi, publicConfigFromBotconfig, scenarioFromSearch } from "./mock";
import { errorMessage } from "./screens/common";
import { initTelegramShell, readTelegramContext } from "./telegram";

const MOCK = import.meta.env.VITE_MOCK === "1";
const API_BASE: string = import.meta.env.VITE_API_BASE ?? "/api/v1";

const telegram = readTelegramContext();
const inTelegram = window.Telegram?.WebApp !== undefined;
const dark = inTelegram ? telegram.colorScheme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
document.documentElement.classList.toggle("dark", dark);
initTelegramShell();

type Session = { api: ApiClient; config: PublicConfig; me: Me };
type State = { status: "loading" } | { status: "error"; error: unknown } | { status: "ready"; session: Session };

async function connect(): Promise<Session> {
  if (MOCK) {
    const config = publicConfigFromBotconfig();
    applyBrand(config);
    const api = createMockApi({ config, scenario: scenarioFromSearch(window.location.search) });
    return { api, config, me: await api.getMe() };
  }
  const api = createApiClient({ baseUrl: API_BASE, getInitData: () => readTelegramContext().initData });
  const config = await loadPublicConfig({ baseUrl: API_BASE });
  applyBrand(config);
  return { api, config, me: await api.getMe() };
}

function Root() {
  const [state, setState] = useState<State>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const t: Translator = createTranslator(resolveLanguage({ telegramCode: telegram.telegramLanguage }));

  useEffect(() => {
    let alive = true;
    setState({ status: "loading" });
    connect().then(
      (session) => {
        if (alive) setState({ status: "ready", session });
      },
      (error: unknown) => {
        if (alive) setState({ status: "error", error });
      },
    );
    return () => {
      alive = false;
    };
  }, [attempt]);

  useEffect(() => {
    if (state.status === "ready") document.documentElement.lang = state.session.me.locale;
  }, [state]);

  if (state.status === "loading") {
    return <div className="flex min-h-dvh items-center justify-center text-sm text-muted-foreground">{t("common.loading")}</div>;
  }

  if (state.status === "error") {
    return (
      <div className="flex min-h-dvh items-center justify-center p-5">
        <ErrorState
          title={t("errors.generic")}
          description={errorMessage(t, state.error)}
          action={<Button variant="secondary" onClick={() => setAttempt((n) => n + 1)}>{t("common.retry")}</Button>}
        />
      </div>
    );
  }

  const { session } = state;
  return (
    <App
      api={session.api}
      config={session.config}
      me={session.me}
      telegramCode={telegram.telegramLanguage}
      onMeChange={(me) => setState((prev) => (prev.status === "ready" ? { status: "ready", session: { ...prev.session, me } } : prev))}
    />
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);
