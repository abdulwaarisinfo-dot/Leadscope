"use client";

import { CalendarCheck, PartyPopper, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback } from "react";
import { PageHeader } from "@/components/Shell";
import { LeadDrawer } from "@/components/leads/LeadDrawer";
import { AcceptanceBatch } from "@/components/today/AcceptanceBatch";
import { QueueCard } from "@/components/today/QueueCard";
import { Button } from "@/components/ui/Button";
import { Avatar, Banner, EmptyState, Skeleton } from "@/components/ui/Misc";
import { displayName, relativeDay } from "@/lib/format";
import { useLeads, useQueue } from "@/lib/hooks";
import { isWaiting } from "@/lib/waiting";
import type { Lead } from "@/lib/types";

export default function TodayPage() {
  return (
    <Suspense fallback={null}>
      <TodayView />
    </Suspense>
  );
}

function TodayView() {
  const router = useRouter();
  const params = useSearchParams();
  const { data: queue, error, isLoading } = useQueue();
  const { data: leads } = useLeads();
  const openId = Number(params.get("lead")) || null;
  const openLead = useCallback((id: number | null) => router.replace(id ? `/today?lead=${id}` : "/today", { scroll: false }), [router]);

  const date = new Date().toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" });
  const due = queue?.counts.due ?? 0;
  const noLeads = !!leads && leads.length === 0;
  // "Did they accept?" checks are grouped into one pass; everything else stays as it was.
  const isCheck = (l: Lead) => l.next_action === "check_acceptance";
  const rest = (xs: Lead[]) => xs.filter((l) => !isCheck(l));
  // Every request that is still waiting, not only the ones whose check date has come, so you can check as soon as you like.
  const waiting = (leads ?? []).filter(isWaiting);
  const subtitle = queue ? (due === 0 ? date : `${date} · ${due} to do${queue.counts.overdue ? `, ${queue.counts.overdue} overdue` : ""}`) : date;

  return (
    <>
      <PageHeader title="Today" subtitle={subtitle} />
      <div className="mx-auto max-w-3xl space-y-8 px-5 pb-12 md:mx-0 md:px-8">
        {error && <Banner tone="error">Could not load your queue. Check that the backend is running.</Banner>}

        {isLoading && (
          <div className="space-y-3">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-36 w-full rounded-2xl" />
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

        {queue && !noLeads && due === 0 && (
          <div className="rounded-2xl border border-line bg-surface">
            <EmptyState icon={<PartyPopper className="h-5 w-5" />} title="You are clear for today" body={queue.counts.upcoming ? `${queue.counts.upcoming} more ${queue.counts.upcoming === 1 ? "step is" : "steps are"} coming up this week.` : "Add more leads to keep the pipeline moving."}>
              <Link href="/leads">
                <Button>See all leads</Button>
              </Link>
            </EmptyState>
          </div>
        )}

        {waiting.length > 0 && <AcceptanceBatch leads={waiting} onOpen={openLead} />}
        {queue && rest(queue.overdue).length > 0 && <Group title="Overdue" tone="text-bad" leads={rest(queue.overdue)} onOpen={openLead} />}
        {queue && rest(queue.today).length > 0 && <Group title="Today" leads={rest(queue.today)} onOpen={openLead} />}

        {queue && queue.upcoming.length > 0 && (
          <section>
            <h2 className="mb-2 text-xs font-semibold uppercase tracking-wider text-ink3">Coming up this week</h2>
            <ul className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-surface">
              {queue.upcoming.map((l: Lead) => (
                <li key={l.id}>
                  <button onClick={() => openLead(l.id)} className="flex w-full items-center gap-3 px-4 py-3 text-left transition hover:bg-sunken/60">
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
          </section>
        )}
      </div>
      <LeadDrawer id={openId} onClose={() => openLead(null)} />
    </>
  );
}

function Group({ title, tone, leads, onOpen }: { title: string; tone?: string; leads: Lead[]; onOpen: (id: number) => void }) {
  return (
    <section>
      <h2 className={`mb-2 text-xs font-semibold uppercase tracking-wider ${tone ?? "text-ink3"}`}>
        {title} <span className="ml-1 font-medium text-ink3">{leads.length}</span>
      </h2>
      <div className="space-y-3">
        {leads.map((l) => (
          <QueueCard key={l.id} lead={l} onOpen={onOpen} />
        ))}
      </div>
    </section>
  );
}
