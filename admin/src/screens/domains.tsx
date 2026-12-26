import { useState } from "react";
import type { CustomDomain, DomainStatus } from "@/api/types";
import { PageHeader } from "@/components/kit/page-header";
import { Button } from "@/components/kit/tactile-button";
import { ActionDialog } from "@/components/molecules/action-dialog";
import { DataTable } from "@/components/molecules/data-table";
import { ResourceView } from "@/components/molecules/resource-view";
import { StatusBadge } from "@/components/molecules/status-badge";
import { StatusFilter } from "@/components/molecules/status-filter";
import { useAdmin, useResource } from "@/lib/admin-context";
import { formatDay, userName } from "@/lib/format";

const STATUSES = ["pending_admin", "pending_dns", "active", "rejected"] as const;

export function Domains({ initialStatus }: { initialStatus: DomainStatus | "" }) {
  const { api, t, lang } = useAdmin();
  const [status, setStatus] = useState(initialStatus);
  const [pending, setPending] = useState<{ approve: boolean; row: CustomDomain } | null>(null);
  const resource = useResource(`domains:${status}`, () => api.getDomains(status || undefined));

  return (
    <>
      <PageHeader title={t("nav.domains")} description={t("domains.description")} />
      <StatusFilter value={status} options={STATUSES} onChange={setStatus} />
      <ResourceView resource={resource}>
        {(rows) => (
          <DataTable
            rows={rows}
            rowKey={(row) => row.id}
            columns={[
              { header: t("domains.domain"), cell: (row) => <span className="font-medium">{row.domain}</span> },
              { header: t("domains.scope"), cell: (row) => t(`domains.${row.scope}`) },
              {
                header: t("addresses.owner"),
                cell: (row) => (
                  <>
                    <span className="block">{userName(row.owner)}</span>
                    <span className="text-muted-foreground tabular-nums">{row.owner.telegram_id}</span>
                  </>
                ),
              },
              { header: t("common.status"), cell: (row) => <StatusBadge status={row.status} /> },
              { header: t("common.created"), cell: (row) => <span className="whitespace-nowrap">{formatDay(row.created_at, lang)}</span> },
            ]}
            actions={(row) =>
              row.status === "pending_admin" ? (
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
          title={t(pending.approve ? "domains.approveTitle" : "domains.denyTitle", { domain: pending.row.domain })}
          description={t(pending.approve ? "domains.approveBody" : "domains.denyBody", { name: userName(pending.row.owner) })}
          confirmLabel={t(pending.approve ? "common.approve" : "common.deny")}
          onConfirm={() => api.decideDomain(pending.row.id, pending.approve)}
          onClose={() => setPending(null)}
          onChanged={resource.reload}
        />
      ) : null}
    </>
  );
}
