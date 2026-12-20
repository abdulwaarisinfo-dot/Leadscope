"use client";

import { CalendarCheck, PartyPopper, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useMemo, useState } from "react";
import { PageHeader } from "@/components/Shell";
import { LeadDrawer } from "@/components/leads/LeadDrawer";
import { AcceptanceBatch } from "@/components/today/AcceptanceBatch";
import { QueueCard } from "@/components/today/QueueCard";
import { Button } from "@/components/ui/Button";
import { Avatar, Banner, EmptyState, Skeleton } from "@/components/ui/Misc";
import { cn, displayName, relativeDay } from "@/lib/format";
import { useLeads, useQueue } from "@/lib/hooks";
import type { Lead } from "@/lib/types";
import { isWaiting } from "@/lib/waiting";

export default function TodayPage() {
  return (
    <Suspense fallback={null}>
      <TodayView />
    </Suspense>
  );
}

const SECTIONS = [
  { key: "requests", title: "Send LinkedIn requests", hint: "Open the profile, paste your note, send it, then come back and tap Request sent.", match: (l: Lead) => l.next_action === "start_outreach" },
  { key: "messages", title: "Send messages", hint: "Copy the message, send it on LinkedIn, then tap Message sent.", match: (l: Lead) => l.next_action === "send_message" || l.next_action === "follow_up" },
  { key: "wrap", title: "Wrap up", hint: "No reply after every follow-up. Close the lead, or wait a little longer.", match: (l: Lead) => l.next_action === "close_out" },
] as const;

function TodayView() {
  const router = useRouter();
  const params = useSearchParams();
  const { data: queue, error, isLoading } = useQueue();
  const { data: leads } = useLeads();
  const openId = Number(params.get("lead")) || null;
  const openLead = useCallback((id: number | null) => router.replace(id ? `/today?lead=${id}` : "/today", { scroll: false }), [router]);
  const [openKey, setOpenKey] = useState<number | null | undefined>(undefined);
  const [showAll, setShowAll] = useState(false);

  const date = new Date().toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" });
  const due = queue?.counts.due ?? 0;
  const noLeads = !!leads && leads.length === 0;
  const waiting = useMemo(() => (leads ?? []).filter(isWaiting), [leads]);
  // Overdue first, then today. The "did they accept?" checks live in their own card above.
  const todo = useMemo(() => (queue ? [...queue.overdue, ...queue.today].filter((l) => l.next_action !== "check_acceptance") : []), [queue]);
  const sections = SECTIONS.map((s) => ({ ...s, leads: todo.filter(s.match) })).filter((s) => s.leads.length > 0);
  // The first task is open so there is always one obvious thing to do. Opening another one closes it.
  const firstId = sections[0]?.leads[0]?.id ?? null;
  const expandedId = openKey === undefined ? firstId : openKey;
  const upcoming = queue?.upcoming ?? [];
  const shownUpcoming = showAll ? upcoming : upcoming.slice(0, 5);

  const parts = [
    sections.find((s) => s.key === "requests") && `${sections.find((s) => s.key === "requests")!.leads.length} to send`,
    sections.find((s) => s.key === "messages") && `${sections.find((s) => s.key === "messages")!.leads.length} to message`,
    waiting.length > 0 && `${waiting.length} to check`,
  ].filter(Boolean);

  return (
    <>
      <PageHeader title="Today" subtitle={parts.length ? `${date} · ${parts.join(" · ")}` : date} />
      <div className="mx-auto max-w-3xl space-y-9 px-5 pb-16 md:mx-0 md:px-8">
        {error && <Banner tone="error">Could not load your queue. Check that the backend is running.</Banner>}

        {isLoading && (
          <div className="space-y-3">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-16 w-full rounded-2xl" />
            ))}
          </div>
        )}

        {queue && noLeads && (
          <div className="rounded-2xl border border-dashed border-line2 bg-surface/50">
            <EmptyState icon={<CalendarCheck className="h-5 w-5" />} title="Nothing here yet" body="Add a lead and your next steps will show up here every day, with the message ready to send.">
              <Link href="/leads">
                <Button variant="primary" icon={<Plus className="h-4 w-4" />}>
                  Add your first lead
                </Button>
              </Link>
            </EmptyState>
          </div>
        )}

        {queue && !noLeads && due === 0 && waiting.length === 0 && (
          <div className="rounded-2xl border border-line bg-surface">
            <EmptyState icon={<PartyPopper className="h-5 w-5" />} title="You are clear for today" body={queue.counts.upcoming ? `${queue.counts.upcoming} more ${queue.counts.upcoming === 1 ? "step is" : "steps are"} coming up this week.` : "Add more leads to keep the pipeline moving."}>
              <Link href="/leads">
                <Button>See all leads</Button>
              </Link>
            </EmptyState>
          </div>
        )}

        {waiting.length > 0 && (
          <Step n={1} title="Check who accepted" hint="One pass on LinkedIn, then tap the people who accepted.">
            <AcceptanceBatch leads={waiting} onOpen={openLead} />
          </Step>
        )}

        {sections.map((s, i) => (
          <Step key={s.key} n={i + 1 + (waiting.length > 0 ? 1 : 0)} title={s.title} count={s.leads.length} hint={s.hint}>
            <div className="space-y-2">
              {s.leads.map((l) => (
                <QueueCard key={l.id} lead={l} onOpen={openLead} expanded={expandedId === l.id} onToggle={() => setOpenKey(expandedId === l.id ? null : l.id)} />
              ))}
            </div>
          </Step>
        ))}

        {upcoming.length > 0 && (
          <section aria-label="Coming up">
            <h2 className="mb-2 text-sm font-semibold text-ink">
              Coming up this week <span className="ml-1 font-normal text-ink3">{upcoming.length}</span>
            </h2>
            <ul className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-surface">
              {shownUpcoming.map((l: Lead) => (
                <li key={l.id}>
                  <button onClick={() => openLead(l.id)} className="flex w-full items-center gap-3 px-4 py-2.5 text-left transition hover:bg-sunken/60">
                    <Avatar name={displayName(l)} size={28} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-medium text-ink">{displayName(l)}</span>
                      <span className="block truncate text-xs text-ink2">{l.next_action_label}</span>
                    </span>
                    <span className="text-xs font-medium text-ink3">{relativeDay(l.next_action_at)}</span>
                  </button>
                </li>
              ))}
            </ul>
            {upcoming.length > 5 && (
              <button onClick={() => setShowAll(!showAll)} className="mt-2 text-sm font-medium text-accent hover:underline">
                {showAll ? "Show fewer" : `Show all ${upcoming.length}`}
              </button>
            )}
          </section>
        )}
      </div>
      <LeadDrawer id={openId} onClose={() => openLead(null)} />
    </>
  );
}

function Step({ n, title, count, hint, children }: { n: number; title: string; count?: number; hint: string; children: React.ReactNode }) {
  return (
    <section aria-label={title}>
      <div className="mb-3 flex items-start gap-3">
        <span className={cn("mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-ink text-xs font-semibold text-white")} aria-hidden>
          {n}
        </span>
        <div>
          <h2 className="text-[15px] font-semibold text-ink">
            {title}
            {count !== undefined && <span className="ml-2 text-sm font-normal text-ink3">{count}</span>}
          </h2>
          <p className="text-sm text-ink2">{hint}</p>
        </div>
      </div>
      <div className="md:pl-9">{children}</div>
    </section>
  );
}
