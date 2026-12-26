import { useState } from "react";
import { ApiError } from "@/api/client";
import type { Mailbox } from "@/api/types";
import { FormField } from "@/components/kit/form-field";
import { ActionDialog } from "@/components/molecules/action-dialog";
import { Input } from "@/components/ui/input";
import { useAdmin } from "@/lib/admin-context";
import { isTelegramId, userName } from "@/lib/format";

export type ReassignDialogProps = { mailbox: Mailbox; address: string; onClose: () => void; onChanged: () => void };

/** Two steps: enter the target's Telegram ID, then confirm the move with the target's name shown. */
export function ReassignDialog({ mailbox, address, onClose, onChanged }: ReassignDialogProps) {
  const { api, t } = useAdmin();
  const [id, setId] = useState("");
  const [target, setTarget] = useState<string | null>(null);
  const valid = isTelegramId(id);

  // Both steps render the same ActionDialog instance, so focus returns to the button that opened it.
  if (target === null) {
    return (
      <ActionDialog
        step
        title={t("addresses.reassignTitle", { address })}
        description={t("addresses.reassignBody")}
        confirmLabel={t("common.continue")}
        disabled={!valid}
        onConfirm={async () => {
          const { items } = await api.getUsers({ q: id });
          const user = items.find((u) => String(u.telegram_id) === id && u.verified);
          if (!user) throw new ApiError(404, "user_not_found", "");
          // Early, readable refusal; the server enforces the same rule by institution id.
          if (user.institution_name !== mailbox.institution_name) throw new ApiError(409, "other_institution", "");
          setTarget(`${userName(user)} (ID ${id})`);
        }}
        onClose={onClose}
        onChanged={onChanged}
      >
        <FormField label={t("telegram.id")} error={id && !valid ? t("telegram.idInvalid") : undefined}>
          <Input inputMode="numeric" autoComplete="off" value={id} onChange={(e) => setId(e.target.value.trim())} />
        </FormField>
      </ActionDialog>
    );
  }

  return (
    <ActionDialog
      danger
      title={t("addresses.reassignTitle", { address })}
      description={t("addresses.reassignConfirm", {
        address,
        from: `${userName(mailbox.owner)} (ID ${mailbox.owner.telegram_id})`,
        to: target,
      })}
      confirmLabel={t("addresses.reassign")}
      onConfirm={() => api.reassignMailbox(mailbox.id, Number(id))}
      onClose={onClose}
      onChanged={onChanged}
    />
  );
}
