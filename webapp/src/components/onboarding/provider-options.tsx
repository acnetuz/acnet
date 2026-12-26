import type { ProviderId, ProviderInfo } from "@/api/types";
import { ChoiceCard } from "@/components/kit/choice-card";
import type { Translator } from "@/i18n";

type ProviderOptionsProps = {
  t: Translator;
  providers: ProviderInfo[];
  value: ProviderId | "";
  onChange: (id: ProviderId) => void;
};

export function ProviderOptions({ t, providers, value, onChange }: ProviderOptionsProps) {
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="mb-2 text-sm font-medium">{t("onboarding.provider")}</legend>
      {providers.map((p) => (
        <ChoiceCard
          key={p.id}
          name="onboarding-provider"
          value={p.id}
          checked={value === p.id}
          onChange={() => onChange(p.id)}
          title={p.title}
          hint={t(`onboarding.providerHint.${p.id}`)}
        />
      ))}
    </fieldset>
  );
}
