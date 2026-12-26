import { useState } from "react";
import { ApiError } from "@/api/client";
import type { Outbound } from "@/api/types";
import { Button } from "@/components/kit/tactile-button";
import { StatusBadge } from "@/components/molecules/status-badge";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useAdmin } from "@/lib/admin-context";
import { errorMessage } from "@/lib/errors";
import { formatDate, formatSize, userName } from "@/lib/format";

/** The only place a letter can be approved, so its full text is on screen when the decision is made. */
export function LetterDialog({ letter, onClose, onChanged }: { letter: Outbound; onClose: () => void; onChanged: () => void }) {
  const { api, t, lang, notify, refreshSummary } = useAdmin();
  const [busy, setBusy] = useState(false);
  const [denying, setDenying] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [stale, setStale] = useState(false);

  async function decide(approve: boolean) {
    setBusy(true);
    setError(null);
    try {
      await api.decideOutbound(letter.id, approve);
      notify(t("common.done"));
      onClose();
    } catch (e) {
      setError(errorMessage(t, e));
      setStale(e instanceof ApiError && e.status === 409);
      setBusy(false);
    }
    onChanged();
    refreshSummary();
  }

  const meta: [string, string][] = [
    [t("outbound.from"), letter.mailbox_address],
    [t("outbound.sender"), `${userName(letter.sender)} (ID ${letter.sender.telegram_id})`],
    [t("outbound.to"), letter.to],
    [t("common.created"), formatDate(letter.created_at, lang)],
  ];

  return (
    <Dialog open onOpenChange={(open) => !open && !busy && onClose()}>
      <DialogContent closeLabel={t("common.close")} className="sm:max-w-2xl" aria-describedby={undefined}>
        <DialogHeader>
          <DialogTitle className="pr-6 leading-snug wrap-anywhere">{letter.subject || t("outbound.noSubject")}</DialogTitle>
        </DialogHeader>
        <div className="min-w-0 space-y-4 text-sm">
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
            {meta.map(([term, value]) => (
              <div key={term} className="contents">
                <dt className="text-muted-foreground">{term}</dt>
                <dd className="wrap-anywhere">{value}</dd>
              </div>
            ))}
            <dt className="text-muted-foreground">{t("common.status")}</dt>
            <dd>
              <StatusBadge status={letter.status} />
            </dd>
          </dl>
          <section aria-label={t("outbound.body")} className="rounded-md border bg-muted p-3 whitespace-pre-wrap wrap-anywhere">
            {letter.body}
          </section>
          <section>
            <h3 className="font-medium">{t("outbound.files")}</h3>
            {letter.files.length ? (
              <>
                <ul className="mt-1 space-y-1">
                  {letter.files.map((file, i) => (
                    <li key={i} className="flex justify-between gap-3">
                      <span className="min-w-0 wrap-anywhere">{file.name}</span>
                      <span className="shrink-0 text-muted-foreground tabular-nums">{formatSize(file.size)}</span>
                    </li>
                  ))}
                </ul>
                <p className="mt-1 text-muted-foreground">{t("outbound.filesNote")}</p>
              </>
            ) : (
              <p className="text-muted-foreground">{t("outbound.noFiles")}</p>
            )}
          </section>
          {denying ? <p className="font-medium">{t("outbound.denyConfirm")}</p> : null}
          {error ? <p role="alert" className="text-danger">{error}</p> : null}
        </div>
        {letter.status === "pending" && !stale ? (
          <DialogFooter>
            {denying ? (
              <>
                <Button variant="secondary" disabled={busy} onClick={() => setDenying(false)}>
                  {t("common.back")}
                </Button>
                <Button variant="danger" disabled={busy} onClick={() => decide(false)}>
                  {t("common.deny")}
                </Button>
              </>
            ) : (
              <>
                <Button variant="secondary" disabled={busy} onClick={() => setDenying(true)}>
                  {t("common.deny")}
                </Button>
                <Button disabled={busy} onClick={() => decide(true)}>
                  {t("outbound.approveSend")}
                </Button>
              </>
            )}
          </DialogFooter>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
