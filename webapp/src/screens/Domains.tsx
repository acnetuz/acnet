import { useEffect, useState, type FormEvent } from "react";
import type { CustomDomain } from "@/api/types";
import { validateCustomDomain } from "@/lib/domain";
import { cardClass, errorMessage, headingClass, inputClass, type ScreenProps } from "./common";
import { Button } from "@/components/kit/tactile-button";
import { BadgeStatus } from "@/components/kit/badge-status";

type Scope = "institution" | "personal";

export default function Domains({ api, t, config }: ScreenProps) {
  const [domains, setDomains] = useState<CustomDomain[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [domain, setDomain] = useState("");
  const [scope, setScope] = useState<Scope>("institution");
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const mx = config.brand.mx_host;
  const root = config.brand.root_domain;

  useEffect(() => {
    api
      .getDomains()
      .then(setDomains)
      .catch((error: unknown) => setLoadError(errorMessage(t, error)));
  }, [api, t]);

  function replaceDomain(updated: CustomDomain) {
    setDomains((list) => list?.map((d) => (d.id === updated.id ? updated : d)) ?? null);
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    setNotice(null);
    setActionError(null);
    const check = validateCustomDomain(domain, root);
    if (!check.ok) {
      setFieldError(t(`domains.invalid.${check.reason}`, check.reason === "brand_domain" ? { root } : undefined));
      return;
    }
    setFieldError(null);
    setAdding(true);
    try {
      const created = await api.addDomain({ domain: check.domain, scope });
      setDomains((list) => [...(list ?? []), created]);
      setDomain("");
    } catch (error) {
      setActionError(errorMessage(t, error));
    } finally {
      setAdding(false);
    }
  }

  async function check(item: CustomDomain) {
    setNotice(null);
    setActionError(null);
    setBusyId(item.id);
    try {
      const updated = await api.checkDomain(item.id);
      replaceDomain(updated);
      setNotice(t(updated.status === "pending_dns" ? "domains.checkPending" : "domains.checkDone"));
    } catch (error) {
      setActionError(errorMessage(t, error));
    } finally {
      setBusyId(null);
    }
  }

  async function copy(value: string) {
    setNotice(null);
    try {
      await navigator.clipboard.writeText(value);
      setNotice(t("domains.copyDone"));
    } catch (error) {
      setActionError(errorMessage(t, error));
    }
  }

  return (
    <section className="flex flex-col gap-4 p-4">
      <header>
        <h1 className={headingClass}>{t("domains.title")}</h1>
        <p className="text-sm opacity-70">{t("domains.description")}</p>
      </header>

      <form className={`${cardClass} flex flex-col gap-3`} onSubmit={add} noValidate>
        <h2 className="font-semibold">{t("domains.add")}</h2>
        <div className="flex flex-col gap-1">
          <label htmlFor="domain-name" className="text-sm font-medium">{t("domains.domain")}</label>
          <input
            id="domain-name"
            className={inputClass}
            placeholder={t("domains.domainPlaceholder")}
            value={domain}
            autoCapitalize="none"
            autoComplete="off"
            onChange={(e) => setDomain(e.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="domain-scope" className="text-sm font-medium">{t("domains.scope")}</label>
          <select id="domain-scope" className={inputClass} value={scope} onChange={(e) => setScope(e.target.value as Scope)}>
            <option value="institution">{t("domains.scope.institution")}</option>
            <option value="personal">{t("domains.scope.personal")}</option>
          </select>
          <span className="text-xs opacity-70">{t("domains.scopeHint")}</span>
        </div>
        {fieldError && <p role="alert" className="text-sm text-danger">{fieldError}</p>}
        <Button type="submit" disabled={adding}>
          {t("domains.add")}
        </Button>
      </form>

      {notice && <p role="status" className="text-sm">{notice}</p>}
      {actionError && <p role="alert" className="text-sm text-danger">{actionError}</p>}
      {loadError && <p role="alert" className="text-sm text-danger">{loadError}</p>}
      {domains && domains.length === 0 && <p className="text-sm opacity-70">{t("domains.empty")}</p>}

      <ul className="flex flex-col gap-4">
        {domains?.map((d) => {
          const txtName = d.records.find((r) => r.type === "TXT")?.name ?? "";
          return (
            <li key={d.id} className={`${cardClass} flex flex-col gap-3`}>
              <div className="flex items-start justify-between gap-2">
                <span className="break-all font-medium">{d.domain}</span>
                <BadgeStatus status={d.status} label={t(`domains.status.${d.status}`)} />
              </div>
              <span className="text-xs opacity-70">{t(`domains.scope.${d.scope}`)}</span>

              {d.records.length > 0 && (
                <div className="flex flex-col gap-2">
                  <h3 className="text-sm font-semibold">{t("domains.records")}</h3>
                  {d.records.map((r, i) => (
                    <div key={`${r.type}-${i}`} className="flex flex-col gap-1 rounded-xl border border-border p-2 text-xs">
                      <span>
                        <span className="font-medium">{t("domains.recordType")}: </span>
                        {r.type}
                      </span>
                      <span className="break-all">
                        <span className="font-medium">{t("domains.recordName")}: </span>
                        {r.name}
                      </span>
                      <span className="flex items-center justify-between gap-2">
                        <span className="break-all">
                          <span className="font-medium">{t("domains.recordValue")}: </span>
                          <span>{r.value}</span>
                        </span>
                        <button type="button" className="shrink-0 underline" onClick={() => void copy(r.value)}>
                          {t("common.copy")}
                        </button>
                      </span>
                    </div>
                  ))}
                </div>
              )}

              {d.status === "pending_dns" && (
                <>
                  <div className="flex flex-col gap-1">
                    <h3 className="text-sm font-semibold">{t("domains.steps.title")}</h3>
                  <ol className="flex list-decimal flex-col gap-1 pl-5 text-sm">
                    <li>{t("domains.steps.one", { domain: d.domain })}</li>
                    <li>{t("domains.steps.two", { domain: d.domain, mx })}</li>
                    <li>{t("domains.steps.three", { name: txtName })}</li>
                    <li>{t("domains.steps.four")}</li>
                    <li>{t("domains.steps.five")}</li>
                  </ol>
                  </div>
                  <Button
                    type="button"
                    disabled={busyId === d.id}
                    onClick={() => void check(d)}
                  >
                    {busyId === d.id ? t("common.checking") : t("common.check")}
                  </Button>
                </>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
