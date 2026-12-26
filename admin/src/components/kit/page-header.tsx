import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export type PageHeaderProps = {
  title: string;
  /** One muted sentence. */
  description?: string;
  /** Single primary action. */
  action?: ReactNode;
  /** Optional secondary action, shown beside the primary. */
  secondaryAction?: ReactNode;
  /** Optional control at the right, such as a select. */
  aside?: ReactNode;
  /** plain: left aligned. icon: leading icon tile. centered: centred stack. band: tinted band with the action row under the text. */
  variant?: "plain" | "icon" | "centered" | "band";
  icon?: LucideIcon;
  className?: string;
};

export function PageHeader({ title, description, action, secondaryAction, aside, variant = "plain", icon: Icon, className }: PageHeaderProps) {
  const centered = variant === "centered";
  const band = variant === "band";
  const actions =
    action || secondaryAction ? (
      <div className={cn("flex flex-wrap items-center gap-3", centered && "justify-center", band && "mt-4")}>
        {action}
        {secondaryAction}
      </div>
    ) : null;
  const text = (
    <div className={cn("flex min-w-0 gap-3", centered && "flex-col items-center")}>
      {variant === "icon" && Icon ? (
        <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground">
          <Icon className="size-4" aria-hidden />
        </span>
      ) : null}
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold">{title}</h1>
        {description ? <p className="mt-1 text-sm text-muted-foreground">{description}</p> : null}
        {band ? actions : null}
      </div>
    </div>
  );
  return (
    <header
      className={cn(
        "flex gap-4",
        centered ? "flex-col items-center text-center" : "flex-col sm:flex-row sm:items-start sm:justify-between",
        band && "rounded-xl bg-muted px-6 py-8",
        className,
      )}
    >
      {text}
      {band ? null : actions}
      {aside ? <div className={cn("w-full shrink-0", !centered && "sm:w-72")}>{aside}</div> : null}
    </header>
  );
}
