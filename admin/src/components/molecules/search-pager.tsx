import { Search } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/kit/tactile-button";
import { Input } from "@/components/ui/input";
import { useAdmin } from "@/lib/admin-context";

export const PAGE_SIZE = 50;

export function SearchForm({ placeholder, onSearch }: { placeholder: string; onSearch: (q: string) => void }) {
  const { t } = useAdmin();
  const [value, setValue] = useState("");
  return (
    <form
      role="search"
      className="flex min-w-0 gap-2 max-sm:w-full"
      onSubmit={(e) => {
        e.preventDefault();
        onSearch(value.trim());
      }}
    >
      <Input
        type="search"
        aria-label={placeholder}
        placeholder={placeholder}
        className="sm:w-72"
        value={value}
        onChange={(e) => setValue(e.target.value)}
      />
      <Button type="submit" variant="secondary">
        <Search aria-hidden />
        <span className="max-sm:sr-only">{t("common.search")}</span>
      </Button>
    </form>
  );
}

export function Pager({ offset, total, onOffset }: { offset: number; total: number; onOffset: (offset: number) => void }) {
  const { t } = useAdmin();
  // A reassign or a new search can leave the offset past the end; the previous button brings it back.
  if (total <= PAGE_SIZE && offset === 0) return null;
  return (
    <div className="flex flex-wrap items-center justify-end gap-3 text-sm text-muted-foreground">
      <span className="tabular-nums">
        {t("common.range", { from: Math.min(offset + 1, total), to: Math.min(offset + PAGE_SIZE, total), total })}
      </span>
      <Button variant="secondary" size="sm" disabled={offset === 0} onClick={() => onOffset(Math.max(0, offset - PAGE_SIZE))}>
        {t("common.prev")}
      </Button>
      <Button variant="secondary" size="sm" disabled={offset + PAGE_SIZE >= total} onClick={() => onOffset(offset + PAGE_SIZE)}>
        {t("common.next")}
      </Button>
    </div>
  );
}
