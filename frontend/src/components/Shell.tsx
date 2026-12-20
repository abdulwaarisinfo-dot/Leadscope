"use client";

import { CalendarCheck, LogOut, Settings as SettingsIcon, Users } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import type { ReactNode } from "react";
import { api } from "@/lib/api";
import { BRAND } from "@/lib/brand";
import { cn } from "@/lib/format";
import { useProfile, useQueue, useSettings } from "@/lib/hooks";
import { AcceptanceWatch } from "./AcceptanceWatch";
import { NotificationBell } from "./NotificationBell";
import { useAuthGate } from "./AuthGate";
import { Spinner } from "./ui/Misc";

const NAV = [
  { href: "/today", label: "Today", icon: CalendarCheck },
  { href: "/leads", label: "Leads", icon: Users },
  { href: "/settings", label: "Settings", icon: SettingsIcon },
];

export function Logo() {
  return (
    <div className="flex items-center gap-2.5">
      <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-ink text-white">
        <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <circle cx="11" cy="11" r="6" />
          <path d="m20 20-4-4" />
        </svg>
      </span>
      <span className="text-[15px] font-semibold tracking-tight text-ink">{BRAND}</span>
    </div>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const ready = useAuthGate();
  const router = useRouter();
  const pathname = usePathname();
  const { data: profile } = useProfile();
  const { data: queue } = useQueue();
  const { data: settings } = useSettings();

  useEffect(() => {
    if (profile && !profile.onboarded && pathname !== "/settings") router.replace("/onboarding");
  }, [profile, pathname, router]);

  const blocked = !ready || !profile || (!profile.onboarded && pathname !== "/settings");
  if (blocked) {
    return (
      <div className="flex h-screen items-center justify-center">
        <Spinner className="h-5 w-5" />
      </div>
    );
  }

  const due = queue?.counts.due ?? 0;
  const signOut = async () => {
    await api.post("/auth/logout");
    window.location.href = "/login";
  };

  return (
    <div className="min-h-screen">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-56 flex-col border-r border-line bg-surface/70 px-3 py-4 backdrop-blur md:flex">
        <div className="px-2 pb-5 pt-1">
          <Logo />
        </div>
        <nav className="flex flex-1 flex-col gap-0.5" aria-label="Main">
          {NAV.map(({ href, label, icon: Icon }) => {
            const active = pathname.startsWith(href);
            return (
              <Link key={href} href={href} aria-current={active ? "page" : undefined} className={cn("flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-sm font-medium transition", active ? "bg-sunken text-ink" : "text-ink2 hover:bg-sunken/70 hover:text-ink")}>
                <Icon className="h-4 w-4" aria-hidden />
                {label}
                {href === "/today" && due > 0 && <span className="ml-auto rounded-full bg-ink px-1.5 py-px text-2xs font-semibold text-white">{due}</span>}
              </Link>
            );
          })}
        </nav>
        <div className="space-y-1 border-t border-line pt-3">
          <Link href="/settings" className="flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-ink2 transition hover:bg-sunken">
            <span className={cn("h-2 w-2 rounded-full", settings?.demo_mode ? "bg-amber-400" : "bg-emerald-500")} aria-hidden />
            {settings ? (settings.demo_mode ? "Demo mode · add an AI key" : `AI connected · ${settings.llm_provider}`) : "Checking AI…"}
          </Link>
          {settings?.auth_required && (
            <button onClick={signOut} className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-ink2 transition hover:bg-sunken">
              <LogOut className="h-3.5 w-3.5" aria-hidden /> Sign out
            </button>
          )}
        </div>
      </aside>

      <AcceptanceWatch />
      <main className="pb-20 md:ml-56 md:pb-0">
        <div className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 bg-bg/85 px-5 backdrop-blur md:justify-end md:px-8">
          <div className="md:hidden">
            <Logo />
          </div>
          <NotificationBell />
        </div>
        {children}
      </main>

      <nav className="fixed inset-x-0 bottom-0 z-30 flex border-t border-line bg-surface/95 backdrop-blur md:hidden" aria-label="Main">
        {NAV.map(({ href, label, icon: Icon }) => {
          const active = pathname.startsWith(href);
          return (
            <Link key={href} href={href} aria-current={active ? "page" : undefined} className={cn("relative flex flex-1 flex-col items-center gap-0.5 py-2 text-2xs font-medium", active ? "text-ink" : "text-ink3")}>
              <Icon className="h-5 w-5" aria-hidden />
              {label}
              {href === "/today" && due > 0 && <span className="absolute right-[28%] top-1 rounded-full bg-ink px-1.5 text-2xs font-semibold text-white">{due}</span>}
            </Link>
          );
        })}
      </nav>
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-3 px-5 pb-5 pt-2 md:px-8">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-ink">{title}</h1>
        {subtitle && <p className="mt-0.5 text-sm text-ink2">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </header>
  );
}
