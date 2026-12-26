// Adapted from the component library's kit/app-shell: flat sidebar, drawer on small screens, localised labels.
import { ArrowLeftRight, AtSign, Bell, Globe, LayoutDashboard, LogOut, Menu, School, Send, Users, type LucideIcon } from "lucide-react";
import { Dialog } from "radix-ui";
import { useState, type ReactNode } from "react";
import type { Summary } from "@/api/types";
import { Button } from "@/components/kit/tactile-button";
import type { T } from "@/i18n";
import { PAGES, type PageName } from "@/lib/route";
import { cn } from "@/lib/utils";
import { Brand } from "./brand";

const icons: Record<PageName, LucideIcon> = {
  overview: LayoutDashboard,
  schools: School,
  addresses: AtSign,
  transfers: ArrowLeftRight,
  outbound: Send,
  domains: Globe,
  users: Users,
  recipients: Bell,
};

export const pendingKey: Partial<Record<PageName, keyof Summary>> = {
  schools: "institutions",
  addresses: "mailboxes",
  transfers: "transfers",
  outbound: "outbound",
  domains: "domains",
};

export type ShellProps = {
  t: T;
  page: PageName;
  summary?: Summary;
  telegramId: number;
  headerActions: ReactNode;
  onLogout: () => void;
  children: ReactNode;
};

export function Shell({ t, page, summary, telegramId, headerActions, onLogout, children }: ShellProps) {
  const [open, setOpen] = useState(false);

  const nav = (
    <nav aria-label={t("nav.menu")} className="flex-1 space-y-0.5 overflow-y-auto p-2">
      {PAGES.map((name) => {
        const Icon = icons[name];
        const key = pendingKey[name];
        const count = key ? (summary?.[key] ?? 0) : 0;
        return (
          <a
            key={name}
            href={name === "overview" ? "#/" : `#/${name}`}
            aria-current={name === page ? "page" : undefined}
            onClick={() => setOpen(false)}
            className={cn(
              "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm",
              name === page ? "bg-brand font-medium text-brand-foreground" : "hover:bg-accent/60",
            )}
          >
            <Icon className="size-4 shrink-0" aria-hidden />
            <span className="min-w-0 flex-1">{t(`nav.${name}`)}</span>
            {count > 0 ? (
              <span className="rounded-sm bg-accent px-1.5 text-xs font-semibold text-accent-foreground tabular-nums">{count}</span>
            ) : null}
          </a>
        );
      })}
    </nav>
  );

  const footer = (
    <div className="border-t p-2">
      <p className="px-3 py-1 text-xs text-muted-foreground tabular-nums">Telegram ID {telegramId}</p>
      <Button variant="ghost" className="w-full justify-start px-3" onClick={onLogout}>
        <LogOut aria-hidden />
        {t("common.logout")}
      </Button>
    </div>
  );

  const brand = (
    <div className="flex h-14 shrink-0 items-center border-b px-4">
      <Brand suffix={t("app.admin")} />
    </div>
  );

  return (
    <div className="min-h-dvh md:flex">
      <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 flex-col border-r bg-muted md:flex">
        {brand}
        {nav}
        {footer}
      </aside>
      <div className="min-w-0 flex-1">
        <header className="flex h-14 items-center gap-2 border-b px-3 md:px-6">
          <Dialog.Root open={open} onOpenChange={setOpen}>
            <Dialog.Trigger asChild>
              <Button variant="ghost" size="icon" className="md:hidden" aria-label={t("nav.menu")}>
                <Menu />
              </Button>
            </Dialog.Trigger>
            <Dialog.Portal>
              <Dialog.Overlay className="fixed inset-0 z-40 bg-foreground/40" />
              <Dialog.Content
                aria-describedby={undefined}
                className="fixed inset-y-0 left-0 z-50 flex w-72 max-w-[85vw] flex-col bg-muted"
              >
                <Dialog.Title className="sr-only">{t("nav.menu")}</Dialog.Title>
                {brand}
                {nav}
                {footer}
              </Dialog.Content>
            </Dialog.Portal>
          </Dialog.Root>
          <div className="md:hidden">
            <Brand suffix={t("app.admin")} />
          </div>
          <div className="ml-auto">{headerActions}</div>
        </header>
        <main className="mx-auto w-full max-w-7xl space-y-5 px-3 py-5 md:px-6 md:py-8">{children}</main>
      </div>
    </div>
  );
}
