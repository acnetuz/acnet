import { useState } from "react";
import type { Recipient } from "@/api/types";
import { FormField } from "@/components/kit/form-field";
import { PageHeader } from "@/components/kit/page-header";
import { Button } from "@/components/kit/tactile-button";
import { ActionDialog } from "@/components/molecules/action-dialog";
import { DataTable } from "@/components/molecules/data-table";
import { ResourceView } from "@/components/molecules/resource-view";
import { Input } from "@/components/ui/input";
import { useAdmin, useResource } from "@/lib/admin-context";
import { isTelegramId } from "@/lib/format";

export function Recipients() {
  const { api, t } = useAdmin();
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<Recipient | null>(null);
  const resource = useResource("recipients", () => api.getRecipients());
  const name = (row: Recipient) => row.label || `ID ${row.telegram_id}`;

  return (
    <>
      <PageHeader
        title={t("nav.recipients")}
        description={t("recipients.description")}
        action={<Button onClick={() => setAdding(true)}>{t("recipients.add")}</Button>}
      />
      <ResourceView resource={resource}>
        {(rows) => (
          <DataTable
            rows={rows}
            rowKey={(row) => row.telegram_id}
            columns={[
              { header: t("telegram.id"), cell: (row) => <span className="font-medium tabular-nums">{row.telegram_id}</span> },
              { header: t("recipients.label"), cell: (row) => row.label || "—" },
              { header: t("recipients.role"), cell: (row) => t(row.owner ? "recipients.owner" : "recipients.recipient") },
            ]}
            actions={(row) =>
              row.owner ? (
                <span className="py-1.5 text-muted-foreground">{t("recipients.ownerNote")}</span>
              ) : (
                <Button size="sm" variant="secondary" onClick={() => setRemoving(row)}>
                  {t("recipients.remove")}
                </Button>
              )
            }
          />
        )}
      </ResourceView>
      {adding ? <AddDialog onClose={() => setAdding(false)} onChanged={resource.reload} /> : null}
      {removing ? (
        <ActionDialog
          danger
          title={t("recipients.removeTitle", { name: name(removing) })}
          description={t("recipients.removeBody")}
          confirmLabel={t("recipients.remove")}
          onConfirm={() => api.removeRecipient(removing.telegram_id)}
          onClose={() => setRemoving(null)}
          onChanged={resource.reload}
        />
      ) : null}
    </>
  );
}

function AddDialog({ onClose, onChanged }: { onClose: () => void; onChanged: () => void }) {
  const { api, t } = useAdmin();
  const [id, setId] = useState("");
  const [label, setLabel] = useState("");
  const valid = isTelegramId(id);
  return (
    <ActionDialog
      title={t("recipients.add")}
      description={t("recipients.warning")}
      confirmLabel={t("recipients.add")}
      disabled={!valid}
      onConfirm={() => api.addRecipient(Number(id), label.trim())}
      onClose={onClose}
      onChanged={onChanged}
    >
      <FormField label={t("telegram.id")} hint={t("recipients.addHint")} error={id && !valid ? t("telegram.idInvalid") : undefined}>
        <Input inputMode="numeric" autoComplete="off" value={id} onChange={(e) => setId(e.target.value.trim())} />
      </FormField>
      <FormField label={t("recipients.label")} hint={t("recipients.labelHint")}>
        <Input maxLength={60} value={label} onChange={(e) => setLabel(e.target.value)} />
      </FormField>
    </ActionDialog>
  );
}
