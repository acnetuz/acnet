import type { ReactNode } from "react";
import { Button } from "@/components/kit/tactile-button";
import type { T } from "@/i18n";
import { Brand } from "./brand";

export function Login({ t, linkFailed, language }: { t: T; linkFailed?: boolean; language: ReactNode }) {
  return (
    <main className="flex min-h-dvh items-center justify-center bg-muted p-4">
      <div className="w-full max-w-sm space-y-5 rounded-lg border bg-background p-6">
        <div className="flex items-center justify-between gap-3">
          <Brand suffix={t("app.admin")} />
          {language}
        </div>
        <div className="space-y-2">
          <h1 className="text-xl font-semibold">{t("login.title")}</h1>
          {linkFailed ? (
            <p role="alert" className="rounded-md bg-danger-muted px-3 py-2 text-sm text-danger">
              {t("login.linkFailed")}
            </p>
          ) : null}
          <p className="text-sm text-muted-foreground">{t("login.body", { bot: __BOT_USERNAME__ })}</p>
        </div>
        <Button asChild className="w-full">
          <a href={__BOT_URL__} target="_blank" rel="noreferrer">
            {t("login.openBot")}
          </a>
        </Button>
      </div>
    </main>
  );
}
