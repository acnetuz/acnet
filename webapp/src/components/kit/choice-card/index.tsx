import { useId } from "react";

type ChoiceCardProps = {
  name: string;
  value: string;
  checked: boolean;
  onChange: () => void;
  title: string;
  hint: string;
  /** Decorative: the title names the choice. */
  logo?: { src: string; className: string };
};

/** A radio option drawn as a card; the selected one is tinted. */
export function ChoiceCard({ title, hint, logo, ...input }: ChoiceCardProps) {
  const id = useId();
  return (
    <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-border bg-background p-3 has-checked:border-brand-text has-checked:bg-accent">
      <input
        {...input}
        type="radio"
        className="mt-0.5 size-4 shrink-0 accent-(--brand)"
        aria-labelledby={id}
        aria-describedby={`${id}-hint`}
      />
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span id={id} className="text-sm font-medium">{title}</span>
        <span id={`${id}-hint`} className="text-xs text-muted-foreground">{hint}</span>
      </span>
      {logo ? (
        <span className={`inline-flex h-9 shrink-0 items-center rounded-md px-2 ${logo.className}`}>
          <img src={logo.src} alt="" className="h-6 w-auto" />
        </span>
      ) : null}
    </label>
  );
}
