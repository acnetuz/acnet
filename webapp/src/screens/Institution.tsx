import { cardClass, headingClass, type ScreenProps } from "./common";

export default function Institution({ t, config, me }: ScreenProps) {
  const inst = me.institution;

  return (
    <section className="flex flex-col gap-4 px-4 pb-10 pt-6">
      <h1 className={headingClass}>{t("institution.title")}</h1>

      {inst ? (
        <div className={`${cardClass} flex flex-col gap-3`}>
          <div className="flex flex-col gap-0.5">
            <span className="text-xs text-muted-foreground">{t("institution.name")}</span>
            <p className="text-base font-medium">{inst.name}</p>
          </div>
          <div className="flex flex-col gap-0.5">
            <span className="text-xs text-muted-foreground">{t("institution.provider")}</span>
            <p className="text-sm">{config.providers[inst.provider].title}</p>
          </div>
          <p className="text-sm font-medium">{t(`institution.status.${inst.status}`)}</p>
          <div className="flex flex-col gap-0.5">
            <span className="text-xs text-muted-foreground">{t("institution.domain")}</span>
            <p className="text-sm">{inst.domain ?? t("institution.noDomain")}</p>
          </div>
          {inst.status === "pending" ? (
            <p className="text-xs text-muted-foreground">{t("institution.pendingHint")}</p>
          ) : null}
        </div>
      ) : (
        <div className={cardClass}>
          <p className="text-sm text-muted-foreground">{t("institution.none")}</p>
        </div>
      )}
    </section>
  );
}
