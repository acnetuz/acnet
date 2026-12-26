export function Brand({ suffix }: { suffix: string }) {
  return (
    <span className="flex min-w-0 items-center gap-2">
      <img src="/brand/icon.svg" alt={__BRAND_NAME__} className="h-8 w-auto shrink-0" />
      <span className="truncate text-sm font-semibold">{suffix}</span>
    </span>
  );
}
