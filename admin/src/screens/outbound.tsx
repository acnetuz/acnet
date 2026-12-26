import { Paperclip } from "lucide-react";
import { useState } from "react";
import type { Outbound, OutboundStatus } from "@/api/types";
import { PageHeader } from "@/components/kit/page-header";
import { Button } from "@/components/kit/tactile-button";
import { DataTable } from "@/components/molecules/data-table";
import { ResourceView } from "@/components/molecules/resource-view";
import { StatusBadge } from "@/components/molecules/status-badge";
import { StatusFilter } from "@/components/molecules/status-filter";
import { useAdmin, useResource } from "@/lib/admin-context";
import { formatDay, userName } from "@/lib/format";
import { LetterDialog } from "./letter-dialog";

const STATUSES = ["pending", "approved", "sent", "denied", "failed"] as const;

export function OutboundMail({ initialStatus }: { initialStatus: OutboundStatus | "" }) {
  const { api, t, lang } = useAdmin();
  const [status, setStatus] = useState(initialStatus);
  const [open, setOpen] = useState<Outbound | null>(null);
  const resource = useResource(`outbound:${status}`, () => api.getOutbound(status || undefined));

  return (
    <>
      <PageHeader title={t("nav.outbound")} description={t("outbound.description")} />
      <StatusFilter value={status} options={STATUSES} onChange={setStatus} />
      <ResourceView resource={resource}>
        {(rows) => (
          <DataTable
            rows={rows}
            rowKey={(row) => row.id}
            columns={[
              {
                header: t("outbound.subject"),
                cell: (row) => (
                  <>
                    <span className="block font-medium">{row.subject || t("outbound.noSubject")}</span>
                    {row.files.length ? (
                      <span className="inline-flex items-center gap-1 text-muted-foreground">
                        <Paperclip className="size-3" aria-label={t("outbound.files")} />
                        {row.files.length}
                      </span>
                    ) : null}
                  </>
                ),
              },
              {
                header: t("outbound.from"),
                cell: (row) => (
                  <>
                    <span className="block">{row.mailbox_address}</span>
                    <span className="text-muted-foreground">{userName(row.sender)}</span>
                  </>
                ),
              },
              { header: t("outbound.to"), cell: (row) => row.to },
              { header: t("common.status"), cell: (row) => <StatusBadge status={row.status} /> },
              { header: t("common.created"), cell: (row) => <span className="whitespace-nowrap">{formatDay(row.created_at, lang)}</span> },
            ]}
            actions={(row) => (
              <Button size="sm" variant="secondary" onClick={() => setOpen(row)}>
                {t("outbound.review")}
              </Button>
            )}
          />
        )}
      </ResourceView>
      {open ? <LetterDialog letter={open} onClose={() => setOpen(null)} onChanged={resource.reload} /> : null}
    </>
  );
}
