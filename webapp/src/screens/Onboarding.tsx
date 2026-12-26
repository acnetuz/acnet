import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { ApiError } from "@/api/client";
import type { Me, ProviderId, ProviderInfo } from "@/api/types";
import { FormField } from "@/components/kit/form-field";
import { Button } from "@/components/kit/tactile-button";
import { PasswordInput } from "@/components/onboarding/password-input";
import { ProviderOptions } from "@/components/onboarding/provider-options";
import { VerifiedSummary } from "@/components/onboarding/verified-summary";
import type { Translator } from "@/i18n";
import { cardClass, errorMessage, headingClass, inputClass, type ScreenProps } from "./common";

/** Sign-up input, held by the app shell so it survives a visit to Terms or Privacy. Memory only. */
export type SignUpDraft = { provider: ProviderId | ""; login: string; password: string; university: string };
export const emptyDraft = (): SignUpDraft => ({ provider: "", login: "", password: "", university: "" });

export type OnboardingProps = ScreenProps & { onMeChange: (me: Me) => void; draft?: { current: SignUpDraft } };

// Placeholders for the consent sentence; split on them so the links stay real elements.
const TOS_MARK = "\u0001";
const PRIVACY_MARK = "\u0002";
const UNIVERSITY = /^[a-z0-9-]{1,40}$/;

type FieldErrors = { login?: string; password?: string; university?: string };

function verifyErrorMessage(t: Translator, error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "invalid_credentials") return t("errors.invalid_credentials");
    if (error.code === "provider_unavailable") return t("errors.provider_unavailable");
  }
  return errorMessage(t, error);
}

function consentLine(t: Translator): ReactNode[] {
  const sentence = t("onboarding.agree", { tos: TOS_MARK, privacy: PRIVACY_MARK });
  return sentence.split(/([\u0001\u0002])/).map((part, i) => {
    if (part === TOS_MARK) return <a key={i} href="#/legal/tos" className="underline">{t("legal.tos")}</a>;
    if (part === PRIVACY_MARK) return <a key={i} href="#/legal/privacy" className="underline">{t("legal.privacy")}</a>;
    return <span key={i}>{part}</span>;
  });
}

export default function Onboarding({ api, t, config, onMeChange, draft }: OnboardingProps) {
  const [initial] = useState(() => draft?.current ?? emptyDraft());
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [provider, setProvider] = useState<ProviderId | "">(initial.provider);
  const [login, setLogin] = useState(initial.login);
  const [password, setPassword] = useState(initial.password);
  const [university, setUniversity] = useState(initial.university);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [verified, setVerified] = useState<Me | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (draft) draft.current = { provider, login, password, university };
  }, [draft, provider, login, password, university]);

  const loadProviders = useCallback(async () => {
    setLoadError(null);
    try {
      const list = await api.getProviders();
      setProviders(list);
      setProvider((current) => current || (list[0]?.id ?? ""));
    } catch (error) {
      setLoadError(errorMessage(t, error));
    }
  }, [api, t]);

  useEffect(() => {
    void loadProviders();
  }, [loadProviders]);

  function choose(id: ProviderId) {
    setProvider(id);
    setFieldErrors({});
    setFormError(null);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!provider) return;
    const errors: FieldErrors = {};
    if (!login.trim()) errors.login = t("onboarding.required");
    if (!password) errors.password = t("onboarding.required");
    if (provider === "hemis" && !UNIVERSITY.test(university)) errors.university = t("onboarding.hemisInvalid");
    setFieldErrors(errors);
    setFormError(null);
    const invalid = (["university", "login", "password"] as const).find((field) => errors[field]);
    if (invalid) {
      (event.currentTarget.elements.namedItem(invalid) as HTMLInputElement).focus();
      return;
    }

    setBusy(true);
    try {
      const me = await api.verify({
        provider,
        login: login.trim(),
        password,
        ...(provider === "hemis" ? { hemis_university: university } : {}),
      });
      setPassword("");
      setVerified(me);
    } catch (error) {
      setFormError(verifyErrorMessage(t, error));
    } finally {
      setBusy(false);
    }
  }

  if (verified) {
    return (
      <VerifiedSummary
        t={t}
        me={verified}
        onContinue={() => {
          window.location.hash = "#/";
          onMeChange(verified);
        }}
      />
    );
  }

  return (
    <section className="flex flex-col gap-4 px-4 pb-10 pt-6">
      <header className="flex flex-col gap-2">
        <img src="/brand/icon.svg" alt={config.brand.name} width={144} height={64} className="mb-2 h-16 w-36" />
        <h1 className={headingClass}>{t("onboarding.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("onboarding.description")}</p>
      </header>

      {loadError ? (
        <div className="flex flex-col items-start gap-2">
          <p role="alert" className="text-sm text-danger">{loadError}</p>
          <Button variant="secondary" onClick={() => void loadProviders()}>{t("common.retry")}</Button>
        </div>
      ) : null}

      <form onSubmit={submit} noValidate className={`${cardClass} flex flex-col gap-4`}>
        <ProviderOptions t={t} providers={providers} value={provider} onChange={choose} />

        {provider === "hemis" ? (
          <FormField
            label={t("onboarding.hemisUniversity")}
            hint={
              UNIVERSITY.test(university)
                ? t("onboarding.hemisPreview", { host: `student.${university}.uz` })
                : t("onboarding.hemisUniversityHint")
            }
            error={fieldErrors.university}
          >
            <input
              name="university"
              className={inputClass}
              autoCapitalize="none"
              autoComplete="off"
              spellCheck={false}
              value={university}
              onChange={(event) => setUniversity(event.target.value.trim().toLowerCase())}
            />
          </FormField>
        ) : null}

        {provider ? (
          <>
            <FormField label={t(`onboarding.login.${provider}`)} hint={t(`onboarding.loginHint.${provider}`)} error={fieldErrors.login}>
              <input
                className={inputClass}
                name="login"
                autoComplete="username"
                autoCapitalize="none"
                spellCheck={false}
                value={login}
                onChange={(event) => setLogin(event.target.value)}
              />
            </FormField>

            <div className="space-y-1.5">
              <label htmlFor="onboarding-password" className="block text-sm font-medium">{t("onboarding.password")}</label>
              <PasswordInput
                id="onboarding-password"
                name="password"
                showLabel={t("onboarding.showPassword")}
                hideLabel={t("onboarding.hidePassword")}
                autoComplete="current-password"
                aria-invalid={fieldErrors.password ? true : undefined}
                aria-describedby={fieldErrors.password ? "onboarding-password-error" : undefined}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
              {fieldErrors.password ? (
                <p id="onboarding-password-error" className="text-sm text-danger">{fieldErrors.password}</p>
              ) : null}
            </div>
          </>
        ) : null}

        {formError ? (
          <p role="alert" className="rounded-lg bg-danger-muted p-3 text-sm text-danger">{formError}</p>
        ) : null}

        <Button type="submit" size="lg" className="w-full" disabled={busy || !provider}>
          {busy ? t("onboarding.verifying") : t("onboarding.submit")}
        </Button>
        <p className="text-xs text-muted-foreground">{t("onboarding.privacyNote")}</p>
      </form>

      <p className="text-xs text-muted-foreground">{consentLine(t)}</p>
    </section>
  );
}
