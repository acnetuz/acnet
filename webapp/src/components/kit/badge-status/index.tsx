import { cn } from "@/lib/utils";

export type StatusTone = "info" | "neutral" | "danger";

const tones: Record<string, StatusTone> = {
  active: "info",
  verified: "info",
  completed: "info",
  approved: "info",
  sent: "info",
  denied: "danger",
  rejected: "danger",
  failed: "danger",
};

const toneClass: Record<StatusTone, string> = {
  info: "bg-accent text-accent-foreground",
  neutral: "bg-muted text-muted-foreground",
  danger: "bg-danger-muted text-danger",
};

/** Adapted from the component library's kit/badge-status: status key to token colour. */
export function BadgeStatus({ status, label, className }: { status: string; label: string; className?: string }) {
  const tone = tones[status] ?? "neutral";
  return (
    <span data-tone={tone} className={cn("inline-flex shrink-0 items-center rounded-md px-2 py-0.5 text-xs font-medium", toneClass[tone], className)}>
      {label}
    </span>
  );
}
