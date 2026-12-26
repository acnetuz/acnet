const LABEL = /^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$/;
const TLD = /^[a-z]{2,63}$/;
const LOCAL_PART = /^[a-z0-9]([a-z0-9._-]{0,62}[a-z0-9])?$/;

export type DomainCheck =
  | { ok: true; domain: string }
  | { ok: false; reason: "empty" | "invalid" | "too_long" | "brand_domain" };

export type LocalPartCheck = { ok: true; localPart: string } | { ok: false; reason: "empty" | "invalid" };

/** Validates a custom (institution- or personal-scope) domain. `brandRoot` comes from botconfig. */
export function validateCustomDomain(input: string, brandRoot: string): DomainCheck {
  const domain = input.trim().toLowerCase().replace(/\.$/, "");
  if (!domain) return { ok: false, reason: "empty" };
  if (domain.length > 253) return { ok: false, reason: "too_long" };
  const labels = domain.split(".");
  if (labels.length < 2 || !labels.every((l) => LABEL.test(l)) || !TLD.test(labels[labels.length - 1])) {
    return { ok: false, reason: "invalid" };
  }
  if (domain === brandRoot || domain.endsWith(`.${brandRoot}`)) return { ok: false, reason: "brand_domain" };
  return { ok: true, domain };
}

/** Validates a mailbox local part (the text before @). */
export function validateLocalPart(input: string): LocalPartCheck {
  const localPart = input.trim().toLowerCase();
  if (!localPart) return { ok: false, reason: "empty" };
  if (!LOCAL_PART.test(localPart)) return { ok: false, reason: "invalid" };
  return { ok: true, localPart };
}

/** Live preview of the address the mailbox will get; null while the local part is empty. */
/**
 * The personal local part the server derives from a name. Returns null for names that need
 * transliteration, which only the server does.
 */
export function previewLocalPart(first: string, last: string): string | null {
  const clean = (part: string) => part.toLowerCase().replace(/[‘’ʻʼ`']/g, "");
  const parts = [clean(first), clean(last)];
  if (parts.some((p) => !/^[\x20-\x7e]+$/.test(p))) return null;
  const [a, b] = parts.map((p) => p.replace(/[^a-z0-9]/g, ""));
  return a && b ? `${a}.${b}` : null;
}

export function addressPreview(localPart: string, domain: string): string | null {
  const local = localPart.trim().toLowerCase();
  return local ? `${local}@${domain}` : null;
}
