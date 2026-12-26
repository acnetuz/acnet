import { AlertCircle } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export type ErrorStateProps = {
  /** What failed, in plain words. */
  title: string;
  /** What the user can do about it. */
  description: string;
  /** Usually a retry button. */
  action?: ReactNode;
  className?: string;
};

export function ErrorState({ title, description, action, className }: ErrorStateProps) {
  return (
    <div role="alert" className={cn("flex flex-col items-center rounded-xl border bg-danger-muted px-6 py-12 text-center", className)}>
      <AlertCircle className="size-4 text-danger" aria-hidden />
      <h3 className="mt-3 text-base font-semibold">{title}</h3>
      <p className="mt-1 max-w-sm text-sm text-muted-foreground">{description}</p>
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  );
}
