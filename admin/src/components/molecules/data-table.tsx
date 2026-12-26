import type { ReactNode } from "react";
import { useAdmin } from "@/lib/admin-context";

export type Column<Row> = { header: string; cell: (row: Row) => ReactNode };

export type DataTableProps<Row> = {
  columns: Column<Row>[];
  rows: Row[];
  rowKey: (row: Row) => string | number;
  actions?: (row: Row) => ReactNode;
};

/** A table from `md` up; below it each row stacks into a labelled block, without duplicating the DOM. */
export function DataTable<Row>({ columns, rows, rowKey, actions }: DataTableProps<Row>) {
  const { t } = useAdmin();
  if (rows.length === 0) {
    return (
      <div className="rounded-md border px-4 py-10 text-center">
        <p className="text-sm font-medium">{t("common.empty")}</p>
        <p className="mt-1 text-sm text-muted-foreground">{t("common.emptyHint")}</p>
      </div>
    );
  }
  return (
    <div className="rounded-md border md:overflow-x-auto">
      <table className="w-full text-left text-sm max-md:block">
        <thead className="border-b bg-muted text-muted-foreground max-md:hidden">
          <tr>
            {columns.map((column) => (
              <th key={column.header} scope="col" className="px-3 py-2 font-medium whitespace-nowrap">
                {column.header}
              </th>
            ))}
            {actions ? (
              <th scope="col" className="px-3 py-2">
                <span className="sr-only">{t("common.actions")}</span>
              </th>
            ) : null}
          </tr>
        </thead>
        <tbody className="divide-y max-md:block">
          {rows.map((row) => (
            <tr key={rowKey(row)} className="align-top max-md:block max-md:p-3">
              {columns.map((column) => (
                <td key={column.header} className="px-3 py-2.5 wrap-break-word max-md:flex max-md:gap-3 max-md:px-0 max-md:py-1">
                  <span className="w-28 shrink-0 text-muted-foreground md:hidden">{column.header}</span>
                  <div className="min-w-0 max-md:wrap-anywhere">{column.cell(row)}</div>
                </td>
              ))}
              {actions ? (
                <td className="px-3 py-1.5 max-md:block max-md:px-0 max-md:pt-2">
                  <div className="flex flex-wrap gap-2 md:flex-nowrap md:justify-end">{actions(row)}</div>
                </td>
              ) : null}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
