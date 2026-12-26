import { BadgeStatus, type StatusTone } from "@/components/kit/badge-status";
import type { Key } from "@/i18n";
import { useAdmin } from "@/lib/admin-context";

const tones: Record<string, StatusTone> = {
  active: "success",
  completed: "success",
  approved: "success",
  accepted: "success",
  sent: "success",
  pending: "info",
  pending_admin: "info",
  pending_domain: "neutral",
  pending_dns: "neutral",
  denied: "danger",
  rejected: "danger",
  declined: "danger",
  failed: "danger",
};

export function StatusBadge({ status }: { status: string }) {
  const { t } = useAdmin();
  return <BadgeStatus status={status} tones={tones} label={t(`status.${status}` as Key)} />;
}
