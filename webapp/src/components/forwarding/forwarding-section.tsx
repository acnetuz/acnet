import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiError, type ApiClient } from "@/api/client";
import type { Forwarding } from "@/api/types";
import { BadgeStatus } from "@/components/kit/badge-status";
import { FormField } from "@/components/kit/form-field";
import { Button } from "@/components/kit/tactile-button";
import type { Translator } from "@/i18n";
import { cardClass, errorMessage, inputClass } from "@/screens/common";

const RESEND_COOLDOWN = 60;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const ERROR_CODES: readonly string[] = [
  "invalid_email",
  "own_domain",
  "rate_limited",
  "invalid_code",
  "code_expired",
  "mail_failed",
  "mailbox_required",
];

function forwardingError(t: Translator, error: unknown): string {
  if (error instanceof ApiError && ERROR_CODES.includes(error.code)) return t(`forwarding.errors.${error.code}`);
  return errorMessage(t, error);
}

/** Forward incoming letters to one personal address, confirmed by an emailed code. */
export function ForwardingSection({ api, t, rootDomain }: { api: ApiClient; t: Translator; rootDomain: string }) {
  // undefined = still loading
  const [forwarding, setForwarding] = useState<Forwarding | null | undefined>(undefined);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [cooldown, setCooldown] = useState(0);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoadError(null);
    try {
      setForwarding(await api.getForwarding());
    } catch (e) {
      setLoadError(forwardingError(t, e));
    }
  }, [api, t]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = setTimeout(() => setCooldown((s) => s - 1), 1000);
    return () => clearTimeout(timer);
  }, [cooldown]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(forwardingError(t, e));
    } finally {
      setBusy(false);
    }
  }

  function add(event: FormEvent) {
    event.preventDefault();
    const value = email.trim();
    if (!EMAIL.test(value)) {
      setError(t("forwarding.errors.invalid_email"));
      return;
    }
    void run(async () => {
      setForwarding(await api.setForwarding(value));
      setCode("");
      setCooldown(RESEND_COOLDOWN);
    });
  }

  function confirmCode(event: FormEvent) {
    event.preventDefault();
    if (!/^\d{6}$/.test(code)) {
      setError(t("forwarding.codeFormat"));
      return;
    }
    void run(async () => {
      setForwarding(await api.verifyForwarding(code));
      setCode("");
    });
  }

  function resend() {
    void run(async () => {
      setForwarding(await api.resendForwarding());
      setCode("");
      setCooldown(RESEND_COOLDOWN);
    });
  }

  function remove() {
    if (forwarding?.status === "verified" && !window.confirm(t("forwarding.confirmRemove", { email: forwarding.email }))) return;
    void run(async () => {
      await api.deleteForwarding();
      setForwarding(null);
      setEmail("");
      setCode("");
      setCooldown(0);
    });
  }

  const errorLine = error ? <p role="alert" className="text-sm text-danger">{error}</p> : null;

  return (
    <section aria-labelledby="forwarding-title" className={`${cardClass} flex flex-col gap-3`}>
      <header className="flex flex-col gap-1">
        <h2 id="forwarding-title" className="text-base font-semibold">{t("forwarding.title")}</h2>
        <p className="text-sm text-muted-foreground">{t("forwarding.description")}</p>
      </header>

      {loadError ? (
        <div className="flex flex-col items-start gap-2">
          <p role="alert" className="text-sm text-danger">{loadError}</p>
          <Button variant="secondary" onClick={() => void load()}>{t("common.retry")}</Button>
        </div>
      ) : forwarding === undefined ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : forwarding === null ? (
        <form onSubmit={add} noValidate className="flex flex-col gap-3">
          <FormField label={t("forwarding.email")}>
            <input type="email" autoComplete="email" autoCapitalize="none" className={inputClass} value={email} onChange={(e) => setEmail(e.target.value)} />
          </FormField>
          {errorLine}
          <Button type="submit" className="w-full" disabled={busy}>{t("forwarding.send")}</Button>
        </form>
      ) : (
        <>
          <div className="flex items-start justify-between gap-2">
            <p className="min-w-0 text-sm font-medium [overflow-wrap:anywhere]">{forwarding.email}</p>
            <BadgeStatus status={forwarding.status} label={t(`forwarding.status.${forwarding.status}`)} />
          </div>
          {forwarding.status === "pending" ? (
            <form onSubmit={confirmCode} noValidate className="flex flex-col gap-3">
              <FormField label={t("forwarding.code")} hint={t("forwarding.codeSent", { from: `no-reply@${rootDomain}` })}>
                <input
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={6}
                  className={`${inputClass} tracking-[0.3em] tabular-nums`}
                  value={code}
                  onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
                />
              </FormField>
              {errorLine}
              <Button type="submit" className="w-full" disabled={busy}>{t("forwarding.confirm")}</Button>
              <Button variant="secondary" className="w-full" disabled={busy || cooldown > 0} onClick={resend}>
                {cooldown > 0 ? t("forwarding.resendIn", { seconds: cooldown }) : t("forwarding.resend")}
              </Button>
            </form>
          ) : (
            errorLine
          )}
          <Button variant="ghost" className="w-full text-danger" disabled={busy} onClick={remove}>
            {t("forwarding.remove")}
          </Button>
        </>
      )}
    </section>
  );
}
