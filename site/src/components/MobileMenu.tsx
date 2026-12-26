import { useEffect, useRef, useState } from "react";

interface Link {
  href: string;
  label: string;
}

interface Props {
  links: Link[];
  menuLabel: string;
  closeLabel: string;
  navLabel: string;
  ctaHref: string;
  ctaLabel: string;
}

export default function MobileMenu({ links, menuLabel, closeLabel, navLabel, ctaHref, ctaLabel }: Props) {
  const [open, setOpen] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      toggle.current?.focus();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);
  return (
    <div className="lg:hidden">
      <button
        ref={toggle}
        type="button"
        aria-expanded={open}
        aria-controls="mobile-nav"
        onClick={() => setOpen((value) => !value)}
        className="rounded-md border border-control px-3 py-1.5 text-sm text-ink"
      >
        {open ? closeLabel : menuLabel}
      </button>
      {open && (
        <nav id="mobile-nav" aria-label={navLabel} className="absolute inset-x-0 top-full border-b border-line bg-white px-5 pb-5">
          <ul className="flex flex-col gap-1">
            {links.map((link) => (
              <li key={link.href}>
                <a href={link.href} onClick={() => setOpen(false)} className="block py-2 text-base text-ink">
                  {link.label}
                </a>
              </li>
            ))}
            <li>
              <a href={ctaHref} rel="noopener" className="mt-2 inline-block rounded-md bg-primary px-4 py-2 text-sm font-medium text-white">
                {ctaLabel}
              </a>
            </li>
          </ul>
        </nav>
      )}
    </div>
  );
}
