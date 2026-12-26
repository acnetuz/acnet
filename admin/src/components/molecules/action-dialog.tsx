import { useState, type FormEvent, type ReactNode } from "react";
import { ApiError } from "@/api/client";
import { Button } from "@/components/kit/tactile-button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useAdmin } from "@/lib/admin-context";
import { errorMessage } from "@/lib/errors";

export type ActionDialogProps = {
  title: string;
  description?: string;
  confirmLabel: string;
  danger?: boolean;
  disabled?: boolean;
  onConfirm: () => Promise<unknown>;
  onClose: () => void;
  /** Reloads the list: after success, and when the server says the row is already out of date. */
  onChanged: () => void;
  /** Runs `onConfirm` as an intermediate step (no request, dialog stays open). */
  step?: boolean;
  className?: string;
  children?: ReactNode;
};

const STALE = new Set(["already_decided", "invalid_state", "not_found"]);

/** Confirmation for a consequential action. Mounted only while open, so its state resets between rows. */
export function ActionDialog({
  title,
  description,
  confirmLabel,
  danger,
  disabled,
  onConfirm,
  onClose,
  onChanged,
  step,
  className,
  children,
}: ActionDialogProps) {
  const { t, notify, refreshSummary } = useAdmin();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || disabled) return;
    setError(null);
    if (step) {
      onConfirm().catch((e: unknown) => setError(errorMessage(t, e)));
      return;
    }
    setBusy(true);
    try {
      await onConfirm();
      notify(t("common.done"));
      onChanged();
      refreshSummary();
      onClose();
    } catch (e) {
      setError(errorMessage(t, e));
      if (e instanceof ApiError && STALE.has(e.code)) {
        onChanged();
        refreshSummary();
      }
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && !busy && onClose()}>
      <DialogContent closeLabel={t("common.close")} className={className} {...(description ? {} : { "aria-describedby": undefined })}>
        <DialogHeader>
          <DialogTitle className="pr-6 leading-snug wrap-anywhere">{title}</DialogTitle>
          {description ? <DialogDescription className="wrap-anywhere">{description}</DialogDescription> : null}
        </DialogHeader>
        <form onSubmit={submit} className="space-y-4">
          {children}
          {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
          <DialogFooter>
            <Button variant="secondary" onClick={onClose} disabled={busy}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" variant={danger ? "danger" : "brand"} disabled={busy || disabled}>
              {confirmLabel}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
