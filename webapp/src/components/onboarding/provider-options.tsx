import type { ProviderId, ProviderInfo } from "@/api/types";
import { ChoiceCard } from "@/components/kit/choice-card";
import type { Translator } from "@/i18n";

type ProviderOptionsProps = {
  t: Translator;
  providers: ProviderInfo[];
  value: ProviderId | "";
  onChange: (id: ProviderId) => void;
};

// Official marks. HEMIS has white lettering and EMIS dark red, so each keeps its own background in both themes.
const LOGOS: Record<ProviderId, { src: string; className: string }> = {
  kundalik: { src: "/providers/kundalik.ico", className: "bg-white" },
  emis: { src: "/providers/emis.svg", className: "bg-white" },
  hemis: { src: "/providers/hemis.svg", className: "bg-[#00365E]" },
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
          logo={LOGOS[p.id]}
          hint={t(`onboarding.providerHint.${p.id}`)}
        />
      ))}
    </fieldset>
  );
}
