"use client";

import { Bell } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { cn, displayName, relativeDay } from "@/lib/format";
import { useLeads } from "@/lib/hooks";
import { lastSeen, markSeen, useNotices } from "@/lib/notifications";
import type { Notice } from "@/lib/notifications";
import { isWaiting } from "@/lib/waiting";

const DOT: Record<Notice["tone"], string> = { good: "bg-emerald-500", bad: "bg-red-500", info: "bg-accent", neutral: "bg-line2" };

function ago(iso: string): string {
  const mins = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 60000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  if (mins < 60 * 24) return `${Math.round(mins / 60)} h ago`;
  return relativeDay(iso);
}

/** The bell: what needs you right now, then everything that happened in the tool, newest first. */
export function NotificationBell() {
  const router = useRouter();
  const { data: notices } = useNotices();
  const { data: leads } = useLeads();
  const [open, setOpen] = useState(false);
  const [seen, setSeen] = useState(0);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => setSeen(lastSeen()), []);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  const unread = useMemo(() => (notices ?? []).filter((n) => Date.parse(n.at) > seen).length, [notices, seen]);

  // Things that need you now (not history): computed from the leads you already have.
  const needs = useMemo(() => {
    const all = leads ?? [];
    const out: { key: string; text: string; href: string }[] = [];
    const waiting = all.filter(isWaiting);
    if (waiting.length) out.push({ key: "wait", text: `${waiting.length} LinkedIn ${waiting.length === 1 ? "request is" : "requests are"} waiting. Has anyone accepted?`, href: "/today" });
    const toSend = all.filter((l) => l.next_action === "start_outreach").length;
    if (toSend) out.push({ key: "send", text: `${toSend} ${toSend === 1 ? "lead is" : "leads are"} ready for a LinkedIn request.`, href: "/today" });
    const msg = all.filter((l) => l.next_action === "send_message" || l.next_action === "follow_up");
    if (msg.length) out.push({ key: "msg", text: `${msg.length} ${msg.length === 1 ? "message is" : "messages are"} ready to send. First: ${displayName(msg[0])}.`, href: "/today" });
    const failed = all.filter((l) => l.analysis_status === "failed").length;
    if (failed) out.push({ key: "fail", text: `${failed} ${failed === 1 ? "analysis" : "analyses"} did not finish.`, href: "/leads" });
    return out;
  }, [leads]);

  const toggle = () => {
    const next = !open;
    setOpen(next);
    if (next) {
      const now = Date.now();
      markSeen(now);
      // Keep the dots visible while the panel is open, clear them the next time.
      setTimeout(() => setSeen(now), 1500);
    }
  };

  return (
    <div ref={ref} className="relative">
      <button type="button" onClick={toggle} aria-label={unread ? `Notifications, ${unread} new` : "Notifications"} aria-haspopup="dialog" aria-expanded={open} className={cn("relative flex h-9 w-9 items-center justify-center rounded-full border border-line bg-surface text-ink2 shadow-card transition hover:text-ink", open && "text-ink")}>
        <Bell className="h-[18px] w-[18px]" aria-hidden />
        {unread > 0 && <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-accent px-1 text-2xs font-semibold text-white animate-pop motion-reduce:animate-none">{unread > 9 ? "9+" : unread}</span>}
      </button>
      {open && (
        <div role="dialog" aria-label="Notifications" className="absolute right-0 top-11 z-50 w-[min(24rem,calc(100vw-2rem))] overflow-hidden rounded-2xl bg-surface shadow-pop animate-rise">
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <h2 className="text-sm font-semibold text-ink">Notifications</h2>
            <span className="text-xs text-ink3">{notices?.length ? `${notices.length} recent` : ""}</span>
          </div>
          <div className="max-h-[min(70vh,32rem)] overflow-y-auto">
            {needs.length > 0 && (
              <section className="border-b border-line bg-sunken/50 px-4 py-3">
                <h3 className="mb-1.5 text-2xs font-semibold uppercase tracking-wider text-ink3">Needs you</h3>
                <ul className="space-y-1">
                  {needs.map((n) => (
                    <li key={n.key}>
                      <Link href={n.href} onClick={() => setOpen(false)} className="block rounded-lg px-2 py-1.5 text-sm text-ink transition hover:bg-surface">
                        {n.text}
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            <section className="px-2 py-2">
              <h3 className="px-2 pb-1 pt-1 text-2xs font-semibold uppercase tracking-wider text-ink3">Recent activity</h3>
              {!notices || notices.length === 0 ? (
                <p className="px-2 py-6 text-center text-sm text-ink3">Nothing yet. What happens in Leadscope shows up here.</p>
              ) : (
                <ul>
                  {notices.map((n) => (
                    <li key={`${n.lead_id}-${n.id}`}>
                      <button type="button" onClick={() => { setOpen(false); router.push(`/leads?lead=${n.lead_id}`); }} className="flex w-full items-start gap-3 rounded-xl px-2 py-2 text-left transition hover:bg-sunken">
                        <span className={cn("mt-1.5 h-2 w-2 shrink-0 rounded-full", DOT[n.tone])} aria-hidden />
                        <span className="min-w-0 flex-1">
                          <span className="flex items-baseline justify-between gap-2">
                            <span className={cn("truncate text-sm", Date.parse(n.at) > seen ? "font-semibold text-ink" : "font-medium text-ink")}>{n.title}</span>
                            <span className="shrink-0 text-xs text-ink3">{ago(n.at)}</span>
                          </span>
                          <span className="block truncate text-sm text-ink2">{n.lead_name}</span>
                          {n.text && n.text !== n.title && <span className="block truncate text-xs text-ink3">{n.text}</span>}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
