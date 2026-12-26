import type { Key } from "@/i18n";
import { useAdmin } from "@/lib/admin-context";

export type StatusFilterProps<S extends string> = {
  value: S | "";
  options: readonly S[];
  onChange: (value: S | "") => void;
};

export function StatusFilter<S extends string>({ value, options, onChange }: StatusFilterProps<S>) {
  const { t } = useAdmin();
  return (
    <label className="flex items-center gap-2 text-sm text-muted-foreground">
      {t("common.status")}
      <select
        value={value}
        onChange={(e) => onChange(e.target.value as S | "")}
        className="h-9 rounded-md border border-input bg-background px-2 text-sm text-foreground"
      >
        <option value="">{t("common.all")}</option>
        {options.map((option) => (
          <option key={option} value={option}>
            {t(`status.${option}` as Key)}
          </option>
        ))}
      </select>
    </label>
  );
}
