import type { ReactNode } from "react";
import { ErrorState } from "@/components/kit/error-state";
import { Button } from "@/components/kit/tactile-button";
import { useAdmin, type Resource } from "@/lib/admin-context";
import { errorMessage } from "@/lib/errors";

export function ResourceView<T>({ resource, children }: { resource: Resource<T>; children: (data: T) => ReactNode }) {
  const { t } = useAdmin();
  if (resource.error !== undefined) {
    return (
      <ErrorState
        title={t("error.load")}
        description={errorMessage(t, resource.error)}
        action={<Button variant="secondary" onClick={resource.reload}>{t("common.retry")}</Button>}
      />
    );
  }
  if (resource.data === undefined) {
    return <p role="status" className="py-10 text-center text-sm text-muted-foreground">{t("common.loading")}</p>;
  }
  return (
    <div aria-busy={resource.loading} className={resource.loading ? "opacity-60" : undefined}>
      {children(resource.data)}
    </div>
  );
}
