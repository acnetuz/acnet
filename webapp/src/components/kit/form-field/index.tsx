import { useId, type ReactElement, cloneElement } from "react";
import { cn } from "@/lib/utils";

export type FormFieldProps = {
  label: string;
  /** One control. It receives id, aria-describedby and aria-invalid. */
  children: ReactElement<{ id?: string; "aria-describedby"?: string; "aria-invalid"?: boolean }>;
  hint?: string;
  /** Replaces the hint and marks the control invalid. */
  error?: string;
  className?: string;
};

export function FormField({ label, children, hint, error, className }: FormFieldProps) {
  const id = useId();
  const noteId = `${id}-note`;
  const note = error ?? hint;
  return (
    <div className={cn("space-y-1.5", className)}>
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
      </label>
      {cloneElement(children, {
        id,
        "aria-describedby": note ? noteId : undefined,
        "aria-invalid": error ? true : undefined,
      })}
      {note ? (
        <p id={noteId} className={cn("text-sm", error ? "text-danger" : "text-muted-foreground")}>
          {note}
        </p>
      ) : null}
    </div>
  );
}
