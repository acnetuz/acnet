import type { Summary } from "@/api/types";
import { PageHeader } from "@/components/kit/page-header";
import { pendingKey } from "@/components/organisms/shell";
import { useAdmin } from "@/lib/admin-context";
import { PAGES } from "@/lib/route";

const queueStatus: Record<string, string> = {
  schools: "pending",
  addresses: "pending_admin",
  transfers: "pending",
  outbound: "pending",
  domains: "pending_admin",
};

export function Overview({ summary }: { summary: Summary }) {
  const { t } = useAdmin();
  return (
    <>
      <PageHeader title={t("overview.title")} description={t("overview.description")} />
      <ul className="divide-y overflow-hidden rounded-md border">
        {PAGES.map((page) => {
          const key = pendingKey[page];
          if (!key) return null;
          return (
            <li key={page}>
              <a href={`#/${page}?status=${queueStatus[page]}`} className="flex items-center gap-4 px-4 py-4 hover:bg-muted">
                <span className="min-w-0 flex-1 text-sm font-medium">{t(`nav.${page}`)}</span>
                <span
                  className={
                    summary[key] > 0 ? "text-sm font-semibold text-brand tabular-nums" : "text-sm text-muted-foreground tabular-nums"
                  }
                >
                  {t("overview.pending", { count: summary[key] })}
                </span>
              </a>
            </li>
          );
        })}
      </ul>
      <a href="#/users" className="flex items-center justify-between gap-4 rounded-md border px-4 py-4 text-sm hover:bg-muted">
        <span className="font-medium">{t("overview.users")}</span>
        <span className="font-semibold tabular-nums">{summary.users}</span>
      </a>
    </>
  );
}
