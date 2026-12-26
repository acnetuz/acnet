import { useState } from "react";
import type { Mailbox, MailboxStatus } from "@/api/types";
import { PageHeader } from "@/components/kit/page-header";
import { Button } from "@/components/kit/tactile-button";
import { ActionDialog } from "@/components/molecules/action-dialog";
import { DataTable } from "@/components/molecules/data-table";
import { ResourceView } from "@/components/molecules/resource-view";
import { PAGE_SIZE, Pager, SearchForm } from "@/components/molecules/search-pager";
import { StatusBadge } from "@/components/molecules/status-badge";
import { StatusFilter } from "@/components/molecules/status-filter";
import { useAdmin, useResource } from "@/lib/admin-context";
import { formatDay, userName } from "@/lib/format";
import { ReassignDialog } from "./reassign-dialog";

const STATUSES = ["pending_admin", "pending_domain", "active", "denied"] as const;
const address = (row: Mailbox) => row.address ?? `${row.local_part}@${row.domain ?? "…"}`;

type Pending = { kind: "approve" | "deny" | "reassign"; row: Mailbox };

export function Addresses({ initialStatus }: { initialStatus: MailboxStatus | "" }) {
  const { api, t, lang } = useAdmin();
  const [filter, setFilter] = useState({ status: initialStatus, q: "", offset: 0 });
  const [pending, setPending] = useState<Pending | null>(null);
  const resource = useResource(`mailboxes:${JSON.stringify(filter)}`, () =>
    api.getMailboxes({ status: filter.status || undefined, q: filter.q, offset: filter.offset, limit: PAGE_SIZE }),
  );
  const close = () => setPending(null);

  return (
    <>
      <PageHeader title={t("nav.addresses")} description={t("addresses.description")} />
      <div className="flex flex-wrap items-center gap-3">
        <SearchForm placeholder={t("addresses.searchPlaceholder")} onSearch={(q) => setFilter({ ...filter, q, offset: 0 })} />
        <StatusFilter value={filter.status} options={STATUSES} onChange={(status) => setFilter({ ...filter, status, offset: 0 })} />
      </div>
      <ResourceView resource={resource}>
        {({ items, total }) => (
          <div className="space-y-3">
            <DataTable
              rows={items}
              rowKey={(row) => row.id}
              columns={[
                {
                  header: t("addresses.address"),
                  cell: (row) => (
                    <>
                      <span className="block font-medium">{address(row)}</span>
                      <span className="text-muted-foreground">{t(`addresses.${row.kind}`)}</span>
                    </>
                  ),
                },
                {
                  header: t("addresses.owner"),
                  cell: (row) => (
                    <>
                      <span className="block">{userName(row.owner)}</span>
                      <span className="text-muted-foreground tabular-nums">{row.owner.telegram_id}</span>
                      <span className="mt-1 block">{row.institution_name}</span>
                    </>
                  ),
                },
                {
                  header: t("common.status"),
                  cell: (row) => (
                    <>
                      <StatusBadge status={row.status} />
                      <span className="mt-1 block whitespace-nowrap text-muted-foreground">{formatDay(row.created_at, lang)}</span>
                    </>
                  ),
                },
              ]}
              actions={(row) =>
                row.status === "denied" ? null : (
                  <>
                    {row.status === "pending_admin" ? (
                      <>
                        <Button size="sm" onClick={() => setPending({ kind: "approve", row })}>
                          {t("common.approve")}
                        </Button>
                        <Button size="sm" variant="secondary" onClick={() => setPending({ kind: "deny", row })}>
                          {t("common.deny")}
                        </Button>
                      </>
                    ) : null}
                    <Button size="sm" variant="secondary" onClick={() => setPending({ kind: "reassign", row })}>
                      {t("addresses.reassign")}
                    </Button>
                  </>
                )
              }
            />
            <Pager offset={filter.offset} total={total} onOffset={(offset) => setFilter({ ...filter, offset })} />
          </div>
        )}
      </ResourceView>
      {pending?.kind === "reassign" ? (
        <ReassignDialog mailbox={pending.row} address={address(pending.row)} onClose={close} onChanged={resource.reload} />
      ) : pending ? (
        <ActionDialog
          danger={pending.kind === "deny"}
          title={t(pending.kind === "deny" ? "addresses.denyTitle" : "addresses.approveTitle", { address: address(pending.row) })}
          description={t(pending.kind === "deny" ? "addresses.denyBody" : "addresses.approveBody", { name: userName(pending.row.owner) })}
          confirmLabel={t(pending.kind === "deny" ? "common.deny" : "common.approve")}
          onConfirm={() => api.decideMailbox(pending.row.id, pending.kind === "approve")}
          onClose={close}
          onChanged={resource.reload}
        />
      ) : null}
    </>
  );
}
