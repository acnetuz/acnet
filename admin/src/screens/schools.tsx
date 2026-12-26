import { useState } from "react";
import type { Institution, InstitutionStatus } from "@/api/types";
import { FormField } from "@/components/kit/form-field";
import { PageHeader } from "@/components/kit/page-header";
import { Button } from "@/components/kit/tactile-button";
import { ActionDialog } from "@/components/molecules/action-dialog";
import { DataTable } from "@/components/molecules/data-table";
import { ResourceView } from "@/components/molecules/resource-view";
import { StatusBadge } from "@/components/molecules/status-badge";
import { StatusFilter } from "@/components/molecules/status-filter";
import { Input } from "@/components/ui/input";
import { useAdmin, useResource } from "@/lib/admin-context";
import { formatDay } from "@/lib/format";

const STATUSES = ["pending", "active", "rejected"] as const;
const SLUG_PATTERN = /^[a-z0-9-]{2,40}$/;
const PROVIDERS = { emis: "EMIS", kundalik: "Kundalik", hemis: "HEMIS" } as const;

type Pending = { kind: "accept" | "reject"; row: Institution };

export function Schools({ initialStatus }: { initialStatus: InstitutionStatus | "" }) {
  const { api, t, lang } = useAdmin();
  const [status, setStatus] = useState(initialStatus);
  const [pending, setPending] = useState<Pending | null>(null);
  const resource = useResource(`institutions:${status}`, () => api.getInstitutions(status || undefined));
  const close = () => setPending(null);

  return (
    <>
      <PageHeader title={t("nav.schools")} description={t("schools.description")} />
      <StatusFilter value={status} options={STATUSES} onChange={setStatus} />
      <ResourceView resource={resource}>
        {(rows) => (
          <DataTable
            rows={rows}
            rowKey={(row) => row.id}
            columns={[
              { header: t("schools.name"), cell: (row) => <span className="font-medium">{row.name}</span> },
              {
                header: t("schools.provider"),
                cell: (row) => (
                  <>
                    <span className="block">{PROVIDERS[row.provider]}</span>
                    {row.source_host ? <span className="block font-semibold wrap-anywhere">{row.source_host}</span> : null}
                  </>
                ),
              },
              { header: t("schools.domain"), cell: (row) => row.domain ?? "—" },
              { header: t("schools.users"), cell: (row) => row.users },
              { header: t("common.status"), cell: (row) => <StatusBadge status={row.status} /> },
              { header: t("common.created"), cell: (row) => <span className="whitespace-nowrap">{formatDay(row.created_at, lang)}</span> },
            ]}
            actions={(row) =>
              row.status === "pending" ? (
                <>
                  <Button size="sm" onClick={() => setPending({ kind: "accept", row })}>
                    {t("schools.accept")}
                  </Button>
                  <Button size="sm" variant="secondary" onClick={() => setPending({ kind: "reject", row })}>
                    {t("schools.reject")}
                  </Button>
                </>
              ) : null
            }
          />
        )}
      </ResourceView>
      {pending?.kind === "accept" ? <AcceptDialog row={pending.row} onClose={close} onChanged={resource.reload} /> : null}
      {pending?.kind === "reject" ? (
        <ActionDialog
          danger
          title={t("schools.rejectTitle", { name: pending.row.name })}
          description={t("schools.rejectBody")}
          confirmLabel={t("schools.reject")}
          onConfirm={() => api.rejectInstitution(pending.row.id)}
          onClose={close}
          onChanged={resource.reload}
        />
      ) : null}
    </>
  );
}

function AcceptDialog({ row, onClose, onChanged }: { row: Institution; onClose: () => void; onChanged: () => void }) {
  const { api, t } = useAdmin();
  const [slug, setSlug] = useState("");
  return (
    <ActionDialog
      title={t("schools.acceptTitle", { name: row.name })}
      description={t("schools.acceptBody")}
      confirmLabel={t("schools.accept")}
      disabled={!SLUG_PATTERN.test(slug)}
      onConfirm={() => api.setInstitutionDomain(row.id, slug)}
      onClose={onClose}
      onChanged={onChanged}
    >
      {row.source_host ? (
        <div className="rounded-md border border-brand px-3 py-2 text-sm">
          <p className="text-muted-foreground">{t("schools.sourceHost")}</p>
          <p className="text-base font-semibold wrap-anywhere">{row.source_host}</p>
          <p className="text-muted-foreground">{t("schools.sourceHostHint")}</p>
        </div>
      ) : null}
      <FormField label={t("schools.slug")} hint={t("schools.slugHint")}>
        <Input
          value={slug}
          onChange={(e) => setSlug(e.target.value.trim().toLowerCase())}
          maxLength={40}
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          placeholder="maktab200"
        />
      </FormField>
      <div aria-live="polite">
        {slug ? (
          <p className="rounded-md bg-muted px-3 py-2 text-sm wrap-anywhere">
            <span className="block font-semibold text-brand">
              {slug}.{__ROOT_DOMAIN__}
            </span>
            <span className="text-muted-foreground">{t("schools.preview", { domain: `${slug}.${__ROOT_DOMAIN__}` })}</span>
          </p>
        ) : null}
      </div>
    </ActionDialog>
  );
}
