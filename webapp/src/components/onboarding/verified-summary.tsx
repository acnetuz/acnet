import { useEffect, useRef } from "react";
import type { Me } from "@/api/types";
import { Button } from "@/components/kit/tactile-button";
import type { Translator } from "@/i18n";
import { previewLocalPart } from "@/lib/domain";
import { cardClass, headingClass } from "@/screens/common";

function addressLine(t: Translator, me: Me): string | null {
  const name = me.display_name ?? me.original_name;
  const local = name ? previewLocalPart(name.first, name.last) : null;
  if (!local) return null;
  const domain = me.institution?.domain;
  return domain ? `${local}@${domain}` : t("onboarding.verified.addressPending", { local });
}

/** Shows what the provider returned, so the user can check it before continuing. */
export function VerifiedSummary({ t, me, onContinue }: { t: Translator; me: Me; onContinue: () => void }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), []);
  const name = me.original_name;
  const rows = [
    ["onboarding.verified.name", name ? `${name.first} ${name.last}` : null],
    ["onboarding.verified.institution", me.institution?.name],
    ["onboarding.verified.address", addressLine(t, me)],
  ] as const;

  return (
    <section className="flex flex-col gap-4 px-4 pb-10 pt-6">
      <h1 ref={heading} tabIndex={-1} className={`${headingClass} outline-none`}>{t("onboarding.verified.title")}</h1>
      <dl className={`${cardClass} flex flex-col gap-3`}>
        {rows.map(([key, value]) =>
          value ? (
            <div key={key}>
              <dt className="text-xs text-muted-foreground">{t(key)}</dt>
              <dd className="text-base font-medium [overflow-wrap:anywhere]">{value}</dd>
            </div>
          ) : null,
        )}
      </dl>
      {me.institution?.status === "pending" ? (
        <p className="text-sm text-muted-foreground">{t("institution.pendingHint")}</p>
      ) : null}
      <Button size="lg" className="w-full" onClick={onContinue}>
        {t("onboarding.verified.continue")}
      </Button>
    </section>
  );
}
