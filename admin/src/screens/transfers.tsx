import { useState } from "react";
import type { Transfer, TransferStatus, UserRef } from "@/api/types";
import { PageHeader } from "@/components/kit/page-header";
import { Button } from "@/components/kit/tactile-button";
import { ActionDialog } from "@/components/molecules/action-dialog";
import { DataTable } from "@/components/molecules/data-table";
import { ResourceView } from "@/components/molecules/resource-view";
import { StatusBadge } from "@/components/molecules/status-badge";
import { StatusFilter } from "@/components/molecules/status-filter";
import { useAdmin, useResource } from "@/lib/admin-context";
import { formatDay, userName } from "@/lib/format";

const STATUSES = ["pending", "completed", "denied"] as const;
const person = (user: UserRef) => (
  <>
    <span className="block">{userName(user)}</span>
    <span className="text-muted-foreground tabular-nums">{user.telegram_id}</span>
  </>
);

export function Transfers({ initialStatus }: { initialStatus: TransferStatus | "" }) {
  const { api, t, lang } = useAdmin();
  const [status, setStatus] = useState(initialStatus);
  const [pending, setPending] = useState<{ approve: boolean; row: Transfer } | null>(null);
  const resource = useResource(`transfers:${status}`, () => api.getTransfers(status || undefined));

  return (
    <>
      <PageHeader title={t("nav.transfers")} description={t("transfers.description")} />
      <StatusFilter value={status} options={STATUSES} onChange={setStatus} />
      <ResourceView resource={resource}>
        {(rows) => (
          <DataTable
            rows={rows}
            rowKey={(row) => row.id}
            columns={[
              {
                header: t("addresses.address"),
                cell: (row) => (
                  <>
                    <span className="block font-medium">{row.address}</span>
                    <span className="block whitespace-nowrap text-muted-foreground">{formatDay(row.created_at, lang)}</span>
                    <StatusBadge status={row.status} />
                    {row.message ? (
                      <span className="mt-1 block max-w-xs whitespace-pre-wrap">
                        <span className="text-muted-foreground">{t("transfers.message")}: </span>
                        {row.message}
                      </span>
                    ) : null}
                  </>
                ),
              },
              { header: t("transfers.from"), cell: (row) => person(row.from) },
              { header: t("transfers.to"), cell: (row) => person(row.to) },
              {
                header: t("transfers.decisions"),
                cell: (row) => (
                  <div className="space-y-1 whitespace-nowrap">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-muted-foreground">{t("transfers.ownerDecision")}</span>
                      <StatusBadge status={row.owner_decision} />
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-muted-foreground">{t("transfers.adminDecision")}</span>
                      <StatusBadge status={row.admin_decision} />
                    </div>
                  </div>
                ),
              },
            ]}
            actions={(row) =>
              row.status === "pending" && row.admin_decision === "pending" ? (
                <>
                  <Button size="sm" onClick={() => setPending({ approve: true, row })}>
                    {t("common.approve")}
                  </Button>
                  <Button size="sm" variant="secondary" onClick={() => setPending({ approve: false, row })}>
                    {t("common.deny")}
                  </Button>
                </>
              ) : null
            }
          />
        )}
      </ResourceView>
      {pending ? (
        <ActionDialog
          danger={!pending.approve}
          title={t(pending.approve ? "transfers.approveTitle" : "transfers.denyTitle", { address: pending.row.address })}
          description={t(pending.approve ? "transfers.approveBody" : "transfers.denyBody", {
            from: userName(pending.row.from),
            to: userName(pending.row.to),
          })}
          confirmLabel={t(pending.approve ? "common.approve" : "common.deny")}
          onConfirm={() => api.decideTransfer(pending.row.id, pending.approve)}
          onClose={() => setPending(null)}
          onChanged={resource.reload}
        />
      ) : null}
    </>
  );
}
