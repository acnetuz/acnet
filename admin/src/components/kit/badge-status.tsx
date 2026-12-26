import type { ComponentPropsWithoutRef } from "react";
import { cn } from "@/lib/utils";

export type StatusTone = "success" | "danger" | "info" | "neutral";

export const defaultStatusTones: Record<string, StatusTone> = {
  active: "success",
  paid: "success",
  completed: "success",
  pending: "info",
  draft: "neutral",
  overdue: "danger",
  failed: "danger",
  processing: "info",
  scheduled: "info",
  archived: "neutral",
};

const toneClass: Record<StatusTone, string> = {
  success: "bg-success-muted text-success",
  danger: "bg-danger-muted text-danger",
  info: "bg-info-muted text-info",
  neutral: "bg-muted text-muted-foreground",
};

export type BadgeStatusProps = Omit<ComponentPropsWithoutRef<"span">, "children"> & {
  /** Status key, such as "paid". Unknown keys render neutral. */
  status: string;
  /** Visible text. Defaults to the status in sentence case. */
  label?: string;
  /** Extra or overriding status-to-tone entries. */
  tones?: Record<string, StatusTone>;
};

export function BadgeStatus({ status, label, tones, className, ...props }: BadgeStatusProps) {
  const key = status.toLowerCase();
  const tone = { ...defaultStatusTones, ...tones }[key] ?? "neutral";
  const text = label ?? key.charAt(0).toUpperCase() + key.slice(1);
  return (
    <span
      data-tone={tone}
      className={cn("inline-flex items-center rounded-sm px-2 py-0.5 text-xs font-medium whitespace-nowrap", toneClass[tone], className)}
      {...props}
    >
      {text}
    </span>
  );
}
