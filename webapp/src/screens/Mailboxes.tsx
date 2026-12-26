import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Plus } from "lucide-react";
import { ApiError, type MailboxCreateBody } from "@/api/client";
import type { Mailbox } from "@/api/types";
import { addressPreview, validateLocalPart } from "@/lib/domain";
import { cardClass, errorMessage, headingClass, inputClass, type ScreenProps } from "./common";
import { ChoiceCard } from "@/components/kit/choice-card";
import { Button } from "@/components/kit/tactile-button";
import { BadgeStatus } from "@/components/kit/badge-status";

export default function Mailboxes({ api, t, config, me }: ScreenProps) {
  const [mailboxes, setMailboxes] = useState<Mailbox[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [kind, setKind] = useState<"personal" | "custom">("personal");
  const [localPart, setLocalPart] = useState("");
  const [message, setMessage] = useState("");
  const [conflict, setConflict] = useState(false);
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const domain = me.institution?.domain;
  const customCount = mailboxes?.filter((m) => m.kind === "custom").length ?? 0;
  const limitReached = customCount >= config.limits.custom_mailboxes_per_user;
  const preview = domain ? addressPreview(localPart, domain) : null;
  const aliasOf = mailboxes?.find((m) => m.status === "active" && m.kind === "personal") ?? mailboxes?.find((m) => m.status === "active");

  const load = useCallback(async () => {
    try {
      setMailboxes(await api.getMailboxes());
      setLoadError(null);
    } catch (error) {
      setLoadError(errorMessage(t, error));
    }
  }, [api, t]);

  useEffect(() => {
    void load();
  }, [load]);

  function resetForm() {
    setLocalPart("");
    setMessage("");
    setConflict(false);
    setFieldError(null);
    setSubmitError(null);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setNotice(null);
    setFieldError(null);
    setSubmitError(null);

    let body: MailboxCreateBody;
    if (kind === "personal") {
      body = { kind: "personal" };
    } else {
      const check = validateLocalPart(localPart);
      if (!check.ok) {
        setFieldError(t(`mailboxes.invalid.${check.reason}`));
        return;
      }
      body = conflict && message.trim()
        ? { kind: "custom", local_part: check.localPart, message: message.trim() }
        : { kind: "custom", local_part: check.localPart };
    }

    setBusy(true);
    try {
      const result = await api.createMailbox(body);
      if (result.transfer) {
        setNotice(t("mailboxes.transferRequested"));
        setCreating(false);
      } else {
        setNotice(t("mailboxes.created"));
        setCreating(false);
      }
      resetForm();
      await load();
    } catch (error) {
      if (error instanceof ApiError && error.status === 409 && error.code !== "transfer_pending" && kind === "custom") {
        setConflict(true);
        setSubmitError(t("mailboxes.conflict"));
      } else {
        setSubmitError(errorMessage(t, error));
      }
    } finally {
      setBusy(false);
    }
  }

  async function remove(mailbox: Mailbox) {
    if (!window.confirm(t("mailboxes.confirmDelete", { address: mailbox.address }))) return;
    try {
      await api.deleteMailbox(mailbox.id);
      await load();
    } catch (error) {
      setLoadError(errorMessage(t, error));
    }
  }

  const submitLabel = conflict ? t("mailboxes.submitTransfer") : t("mailboxes.submit");
  const customDisabled = kind === "custom" && limitReached && !conflict;

  return (
    <section className="flex flex-col gap-4 p-4">
      <header className="flex items-center justify-between gap-3">
        <div className="min-w-0">
          <h1 className={headingClass}>{t("mailboxes.title")}</h1>
          <p className="text-sm opacity-70">{t("mailboxes.description")}</p>
        </div>
        <Button className="whitespace-nowrap"
          onClick={() => {
            setCreating((v) => !v);
            setNotice(null);
          }}
        >
          <Plus className="size-4" aria-hidden="true" />
          {t("mailboxes.new")}
        </Button>
      </header>

      {aliasOf && (
        <p className="text-sm text-muted-foreground [overflow-wrap:anywhere]">
          {t("mailboxes.aliasNote", { address: aliasOf.address, example: `${aliasOf.local_part}+news@${aliasOf.domain}` })}
        </p>
      )}

      {notice && <p role="status" className="text-sm">{notice}</p>}
      {loadError && <p role="alert" className="text-sm text-danger">{loadError}</p>}

      {creating && (
        <form className={`${cardClass} flex flex-col gap-3`} onSubmit={submit} noValidate>
          <h2 className="font-semibold">{t("mailboxes.createTitle")}</h2>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-medium">{t("mailboxes.kind")}</legend>
            {(["personal", "custom"] as const).map((k) => (
              <ChoiceCard
                key={k}
                name="mailbox-kind"
                value={k}
                checked={kind === k}
                onChange={() => {
                  setKind(k);
                  resetForm();
                }}
                title={t(`mailboxes.kind.${k}`)}
                hint={t(`mailboxes.kind.${k}Hint`)}
              />
            ))}
          </fieldset>

          {kind === "custom" && (
            <div className="flex flex-col gap-1">
              <label htmlFor="mailbox-local-part" className="text-sm font-medium">
                {t("mailboxes.localPart")}
              </label>
              <input
                id="mailbox-local-part"
                className={inputClass}
                value={localPart}
                autoComplete="off"
                autoCapitalize="none"
                onChange={(e) => setLocalPart(e.target.value)}
              />
              <span className="text-xs opacity-70">{t("mailboxes.localPartHint")}</span>
              <span className="text-sm">
                {preview ? t("mailboxes.addressPreview", { address: preview }) : t("mailboxes.addressPreviewEmpty")}
              </span>
              {limitReached && <span className="text-sm text-danger">{t("mailboxes.limit", { max: config.limits.custom_mailboxes_per_user })}</span>}
            </div>
          )}

          {conflict && (
            <div className="flex flex-col gap-1">
              <label htmlFor="mailbox-transfer-message" className="text-sm font-medium">
                {t("mailboxes.message")}
              </label>
              <textarea
                id="mailbox-transfer-message"
                className={inputClass}
                rows={3}
                value={message}
                placeholder={t("mailboxes.messagePlaceholder")}
                onChange={(e) => setMessage(e.target.value)}
              />
            </div>
          )}

          {fieldError && <p role="alert" className="text-sm text-danger">{fieldError}</p>}
          {submitError && <p role="alert" className="text-sm text-danger">{submitError}</p>}

          <Button
            type="submit"
            disabled={busy || customDisabled}
          >
            {submitLabel}
          </Button>
        </form>
      )}

      {mailboxes && mailboxes.length === 0 && <p className="text-sm opacity-70">{t("mailboxes.empty")}</p>}

      <ul className="flex flex-col gap-3">
        {mailboxes?.map((m) => (
          <li key={m.id} className={`${cardClass} flex flex-col gap-2`}>
            <div className="flex items-start justify-between gap-2">
              <span className="min-w-0 font-medium">
                <span className="sr-only">{m.address}</span>
                <span aria-hidden="true" className="block font-semibold [overflow-wrap:anywhere]">
                  {m.local_part}
                </span>
                <span aria-hidden="true" className="block text-sm text-muted-foreground">
                  @{m.domain}
                </span>
              </span>
              <BadgeStatus status={m.status} label={t(`mailboxes.status.${m.status}`)} />
            </div>
            <button
              type="button"
              className="self-start text-sm text-danger underline"
              onClick={() => void remove(m)}
            >
              {t("mailboxes.delete")}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
