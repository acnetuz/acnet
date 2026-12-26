import { useState } from "react";
import { PageHeader } from "@/components/kit/page-header";
import { DataTable } from "@/components/molecules/data-table";
import { ResourceView } from "@/components/molecules/resource-view";
import { PAGE_SIZE, Pager, SearchForm } from "@/components/molecules/search-pager";
import { useAdmin, useResource } from "@/lib/admin-context";

export function Users() {
  const { api, t } = useAdmin();
  const [filter, setFilter] = useState({ q: "", offset: 0 });
  const resource = useResource(`users:${JSON.stringify(filter)}`, () => api.getUsers({ ...filter, limit: PAGE_SIZE }));

  return (
    <>
      <PageHeader title={t("nav.users")} description={t("users.description")} />
      <SearchForm placeholder={t("addresses.searchPlaceholder")} onSearch={(q) => setFilter({ q, offset: 0 })} />
      <ResourceView resource={resource}>
        {({ items, total }) => (
          <div className="space-y-3">
            <DataTable
              rows={items}
              rowKey={(row) => row.id}
              columns={[
                { header: t("users.name"), cell: (row) => <span className="font-medium">{row.name || t("users.noName")}</span> },
                { header: t("telegram.id"), cell: (row) => <span className="tabular-nums">{row.telegram_id}</span> },
                {
                  header: t("common.status"),
                  cell: (row) => t(row.verified ? "users.verified" : "users.unverified"),
                },
                { header: t("addresses.school"), cell: (row) => row.institution_name ?? "—" },
                {
                  header: t("users.addresses"),
                  cell: (row) =>
                    row.addresses.length ? row.addresses.map((a) => <span key={a} className="block">{a}</span>) : "—",
                },
              ]}
            />
            <Pager offset={filter.offset} total={total} onOffset={(offset) => setFilter({ ...filter, offset })} />
          </div>
        )}
      </ResourceView>
    </>
  );
}
