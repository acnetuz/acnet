import { useCallback, useEffect, useState } from "react";
import type { Transfer } from "@/api/types";
import { cardClass, errorMessage, headingClass, type ScreenProps } from "./common";
import { Button } from "@/components/kit/tactile-button";

export default function Transfers({ api, t, config }: ScreenProps) {
  const [transfers, setTransfers] = useState<Transfer[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [pendingId, setPendingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setTransfers(await api.getTransfers());
      setLoadError(null);
    } catch (error) {
      setLoadError(errorMessage(t, error));
    }
  }, [api, t]);

  useEffect(() => {
    void load();
  }, [load]);

  async function respond(transfer: Transfer, accept: boolean) {
    setNotice(null);
    setActionError(null);
    setPendingId(transfer.id);
    try {
      await api.respondTransfer(transfer.id, accept);
      setNotice(t(accept ? "transfers.acceptDone" : "transfers.declineDone"));
      await load();
    } catch (error) {
      setActionError(errorMessage(t, error));
    } finally {
      setPendingId(null);
    }
  }

  const incoming = transfers?.filter((x) => x.direction === "incoming") ?? [];
  const outgoing = transfers?.filter((x) => x.direction === "outgoing") ?? [];

  return (
    <section className="flex flex-col gap-4 p-4">
      <header>
        <h1 className={headingClass}>{t("transfers.title")}</h1>
        <p className="text-sm opacity-70">{t("transfers.description")}</p>
      </header>

      {notice && <p role="status" className="text-sm">{notice}</p>}
      {actionError && <p role="alert" className="text-sm text-danger">{actionError}</p>}
      {loadError && <p role="alert" className="text-sm text-danger">{loadError}</p>}

      <section className="flex flex-col gap-3">
        <h2 className="font-semibold">{t("transfers.incoming")}</h2>
        {incoming.length === 0 && transfers && <p className="text-sm opacity-70">{t("transfers.empty")}</p>}
        {incoming.map((x) => (
          <article key={x.id} className={`${cardClass} flex flex-col gap-2`}>
            <span className="break-all font-medium">{x.address}</span>
            <span className="text-sm">{t("transfers.from", { name: x.from_user_name })}</span>
            {x.message && <p className="text-sm italic opacity-80">{x.message}</p>}
            {x.owner_decision === "pending" ? (
              <div className="flex gap-2">
                <Button
                  type="button"
                  disabled={pendingId === x.id}
                  onClick={() => void respond(x, true)}
                >
                  {t("transfers.accept")}
                </Button>
                <Button variant="secondary" className="text-danger"
                  disabled={pendingId === x.id}
                  onClick={() => void respond(x, false)}
                >
                  {t("transfers.decline")}
                </Button>
              </div>
            ) : (
              <span className="text-sm">{t(`transfers.status.${x.status}`)}</span>
            )}
          </article>
        ))}
      </section>

      <section className="flex flex-col gap-3">
        <h2 className="font-semibold">{t("transfers.outgoing")}</h2>
        {outgoing.length === 0 && transfers && <p className="text-sm opacity-70">{t("transfers.empty")}</p>}
        {outgoing.map((x) => (
          <article key={x.id} className={`${cardClass} flex flex-col gap-2`}>
            <span className="break-all font-medium">{x.address}</span>
            <span className="text-sm">{t("transfers.to", { name: x.to_user_name })}</span>
            <span className="text-sm">{t(`transfers.status.${x.status}`)}</span>
            <OwnerStage t={t} transfer={x} />
          </article>
        ))}
      </section>
    </section>
  );
}

function OwnerStage({ t, transfer }: { t: ScreenProps["t"]; transfer: Transfer }) {
  if (transfer.owner_decision === "pending") return <span className="text-xs opacity-70">{t("transfers.awaitingOwner")}</span>;
  if (transfer.owner_decision === "declined") return <span className="text-xs opacity-70">{t("transfers.ownerDeclined")}</span>;
  return (
    <>
      <span className="text-xs opacity-70">{t("transfers.ownerAccepted")}</span>
      {transfer.admin_decision === "pending" && <span className="text-xs opacity-70">{t("transfers.awaitingAdmin")}</span>}
    </>
  );
}
