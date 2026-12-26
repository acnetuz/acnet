import { useEffect, useState, type FormEvent } from "react";
import type { Mailbox } from "@/api/types";
import { cardClass, errorMessage, headingClass, inputClass, type ScreenProps } from "./common";
import { Button } from "@/components/kit/tactile-button";

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const MB = 1024 * 1024;

export default function Compose({ api, t, config }: ScreenProps) {
  const [mailboxes, setMailboxes] = useState<Mailbox[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [mailboxId, setMailboxId] = useState("");
  const [to, setTo] = useState("");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const active = mailboxes?.filter((m) => m.status === "active") ?? [];
  const maxFiles = config.limits.outbound_max_files;
  const maxBytes = config.limits.outbound_max_bytes;

  useEffect(() => {
    api
      .getMailboxes()
      .then((list) => {
        setMailboxes(list);
        const first = list.find((m) => m.status === "active");
        if (first) setMailboxId(first.id);
      })
      .catch((error: unknown) => setLoadError(errorMessage(t, error)));
  }, [api, t]);

  function addFiles(list: FileList | null) {
    if (!list) return;
    const next = [...files, ...Array.from(list)];
    setNotice(null);
    setSubmitError(null);
    if (next.length > maxFiles) {
      setFieldError(t("compose.tooManyFiles", { max: maxFiles }));
      return;
    }
    const total = next.reduce((sum, f) => sum + f.size, 0);
    if (total > maxBytes) {
      setFieldError(t("compose.fileTooLarge", { size: Math.round(maxBytes / MB) }));
      return;
    }
    setFieldError(null);
    setFiles(next);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setNotice(null);
    setSubmitError(null);
    if (!EMAIL.test(to.trim())) {
      setFieldError(t("compose.invalidTo"));
      return;
    }
    setFieldError(null);

    setBusy(true);
    try {
      await api.sendOutbound({ mailbox_id: mailboxId, to: to.trim(), subject, body, files });
      setNotice(t("compose.sent"));
      setTo("");
      setSubject("");
      setBody("");
      setFiles([]);
    } catch (error) {
      setSubmitError(errorMessage(t, error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="flex flex-col gap-4 p-4">
      <header>
        <h1 className={headingClass}>{t("compose.title")}</h1>
        <p className="text-sm opacity-70">{t("compose.description")}</p>
      </header>

      {loadError && <p role="alert" className="text-sm text-danger">{loadError}</p>}

      {mailboxes && active.length === 0 ? (
        <p className="text-sm opacity-70">{t("compose.noMailbox")}</p>
      ) : (
        <form className={`${cardClass} flex flex-col gap-3`} onSubmit={submit} noValidate>
          <div className="flex flex-col gap-1">
            <label htmlFor="compose-from" className="text-sm font-medium">{t("compose.from")}</label>
            <select
              id="compose-from"
              className={inputClass}
              value={mailboxId}
              onChange={(e) => setMailboxId(e.target.value)}
            >
              {active.map((m) => (
                <option key={m.id} value={m.id}>{m.address}</option>
              ))}
            </select>
          </div>

          <div className="flex flex-col gap-1">
            <label htmlFor="compose-to" className="text-sm font-medium">{t("compose.to")}</label>
            <input id="compose-to" type="email" className={inputClass} value={to} onChange={(e) => setTo(e.target.value)} />
            <span className="text-xs opacity-70">{t("compose.toHint")}</span>
          </div>

          <div className="flex flex-col gap-1">
            <label htmlFor="compose-subject" className="text-sm font-medium">{t("compose.subject")}</label>
            <input id="compose-subject" className={inputClass} value={subject} onChange={(e) => setSubject(e.target.value)} />
          </div>

          <div className="flex flex-col gap-1">
            <label htmlFor="compose-body" className="text-sm font-medium">{t("compose.body")}</label>
            <textarea id="compose-body" rows={6} className={inputClass} value={body} onChange={(e) => setBody(e.target.value)} />
          </div>

          <div className="flex flex-col gap-2">
            <span className="text-sm font-medium">{t("compose.files")}</span>
            <label
              className="inline-flex min-h-10 w-fit cursor-pointer items-center rounded-lg border border-border bg-background px-4 text-sm font-medium focus-within:ring-2 focus-within:ring-ring"
            >
              {t("compose.addFiles")}
              <input
                type="file"
                multiple
                className="sr-only"
                onChange={(e) => {
                  addFiles(e.target.files);
                  e.target.value = "";
                }}
              />
            </label>
            <span className="text-xs opacity-70">{t("compose.limits", { count: maxFiles, size: Math.round(maxBytes / MB) })}</span>
            <ul className="flex flex-col gap-1 text-sm">
              {files.map((f, i) => (
                <li key={`${f.name}-${i}`} className="flex items-center justify-between gap-2">
                  <span className="truncate">{f.name}</span>
                  <button
                    type="button"
                    aria-label={t("compose.removeFile", { name: f.name })}
                    className="shrink-0 px-2"
                    onClick={() => setFiles(files.filter((_, j) => j !== i))}
                  >
                    ×
                  </button>
                </li>
              ))}
            </ul>
          </div>

          {fieldError && <p role="alert" className="text-sm text-danger">{fieldError}</p>}
          {submitError && <p role="alert" className="text-sm text-danger">{submitError}</p>}
          {notice && <p role="status" className="text-sm">{notice}</p>}

          <Button type="submit" disabled={busy || !mailboxId}>
            {busy ? t("compose.uploading") : t("compose.submit")}
          </Button>
        </form>
      )}
    </section>
  );
}
