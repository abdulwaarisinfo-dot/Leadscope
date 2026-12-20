"use client";

import { Search, Users } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { PageHeader } from "@/components/Shell";
import { AddLeadModal } from "@/components/leads/AddLeadModal";
import { ImportModal } from "@/components/leads/ImportModal";
import { LeadDrawer } from "@/components/leads/LeadDrawer";
import { LeadsTable } from "@/components/leads/LeadsTable";
import { Button } from "@/components/ui/Button";
import { Banner, EmptyState, Kbd, Skeleton } from "@/components/ui/Misc";
import { Menu } from "@/components/ui/Menu";
import { useToast } from "@/components/ui/Toast";
import { api } from "@/lib/api";
import { cn } from "@/lib/format";
import { refreshLeadViews, useLeads, useSettings } from "@/lib/hooks";
import type { Lead, Stage } from "@/lib/types";
import { isWaiting } from "@/lib/waiting";

type Filter = "all" | "ready" | "active" | "replied" | "lost";
type Sort = "newest" | "fit" | "next";

const FILTERS: { key: Filter; label: string; stages: Stage[] | null }[] = [
  { key: "all", label: "All", stages: null },
  { key: "ready", label: "To contact", stages: ["new", "ready"] },
  { key: "active", label: "In progress", stages: ["invite_sent", "connected", "contacted"] },
  { key: "replied", label: "Replied", stages: ["replied", "call_booked"] },
  { key: "lost", label: "Lost", stages: ["lost"] },
];

export default function LeadsPage() {
  return (
    <Suspense fallback={null}>
      <LeadsView />
    </Suspense>
  );
}

function LeadsView() {
  const router = useRouter();
  const params = useSearchParams();
  const toast = useToast();
  const { data: leads, error, isLoading } = useLeads();
  const { data: settings } = useSettings();

  const [filter, setFilter] = useState<Filter>("all");
  const [sort, setSort] = useState<Sort>("newest");
  const [query, setQuery] = useState("");
  const [hasEmail, setHasEmail] = useState(false);
  const [adding, setAdding] = useState(false);
  const [importing, setImporting] = useState(false);
  const [analyzingPending, setAnalyzingPending] = useState(false);
  const search = useRef<HTMLInputElement>(null);

  const openId = Number(params.get("lead")) || null;
  const openLead = useCallback((id: number | null) => router.replace(id ? `/leads?lead=${id}` : "/leads", { scroll: false }), [router]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName;
      if (["INPUT", "TEXTAREA", "SELECT"].includes(tag) || (e.target as HTMLElement).isContentEditable || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "a" && !openId) {
        e.preventDefault();
        setAdding(true);
      }
      if (e.key === "/") {
        e.preventDefault();
        search.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [openId]);

  const counts = useMemo(() => {
    const c: Record<Filter, number> = { all: 0, ready: 0, active: 0, replied: 0, lost: 0 };
    for (const l of leads ?? []) {
      c.all++;
      for (const f of FILTERS) if (f.stages?.includes(l.stage)) c[f.key]++;
    }
    return c;
  }, [leads]);

  const visible = useMemo(() => {
    const stages = FILTERS.find((f) => f.key === filter)?.stages;
    const q = query.trim().toLowerCase();
    let rows = (leads ?? []).filter((l: Lead) => {
      if (stages && !stages.includes(l.stage)) return false;
      if (hasEmail && !l.email) return false;
      if (!q) return true;
      return [l.full_name, l.company_name, l.job_title, l.email, l.linkedin_url].some((v) => v.toLowerCase().includes(q));
    });
    if (sort === "fit") rows = [...rows].sort((a, b) => (b.analysis?.fit_score ?? -1) - (a.analysis?.fit_score ?? -1));
    if (sort === "next") rows = [...rows].sort((a, b) => (a.next_action_at ?? "9999").localeCompare(b.next_action_at ?? "9999"));
    return rows;
  }, [leads, filter, query, hasEmail, sort]);

  const pending = (leads ?? []).filter((l) => l.analysis_status === "none" || l.analysis_status === "failed").length;

  const analyzePending = async () => {
    setAnalyzingPending(true);
    try {
      const r = await api.post<{ started: number }>("/leads/analyze-pending");
      await refreshLeadViews();
      toast.success(`Analyzing ${r.started} lead${r.started === 1 ? "" : "s"}`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not start.");
    } finally {
      setAnalyzingPending(false);
    }
  };

  const empty = !isLoading && !error && (leads?.length ?? 0) === 0;

  return (
    <>
      <PageHeader
        title="Leads"
        subtitle={leads ? `${leads.length} ${leads.length === 1 ? "lead" : "leads"}` : " "}
        actions={
          <>
            <Menu
              down
              quiet
              label="More"
              items={[
                { label: "Import a CSV file", onClick: () => setImporting(true) },
                ...(!empty ? [{ label: "Export to CSV", onClick: () => { window.location.href = "/api/leads/export.csv"; } }] : []),
              ]}
            />
            <Button variant="primary" onClick={() => setAdding(true)}>
              Add leads
              <span className="ml-1 hidden sm:inline">
                <Kbd>A</Kbd>
              </span>
            </Button>
          </>
        }
      />

      <div className="space-y-4 px-5 pb-12 md:px-8">
        {settings?.demo_mode && !empty && (
          <Banner tone="warn" action={<a href="/settings" className="shrink-0 font-medium underline underline-offset-2">Add AI key</a>}>
            Demo mode: analysis is template-based. Add an AI key for real research.
          </Banner>
        )}
        {pending > 0 && (
          <Banner tone="info" action={<Button size="sm" variant="primary" loading={analyzingPending} onClick={analyzePending}>Analyze them</Button>}>
            {pending} {pending === 1 ? "lead is" : "leads are"} waiting for analysis.
          </Banner>
        )}

        {!empty && leads && <NextUp leads={leads} />}

        {error && <Banner tone="error">Could not load your leads. {error instanceof Error ? error.message : ""}</Banner>}

        {!empty && (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
            <div className="flex gap-0.5 rounded-xl bg-sunken p-0.5" role="tablist" aria-label="Filter by stage">
              {FILTERS.map((f) => (
                <button key={f.key} role="tab" aria-selected={filter === f.key} onClick={() => setFilter(f.key)} className={cn("inline-flex h-8 items-center gap-1.5 rounded-[10px] px-3 text-sm font-medium transition", filter === f.key ? "bg-surface text-ink shadow-card" : "text-ink2 hover:text-ink")}>
                  {f.label}
                  <span className={cn("text-xs tabular-nums", filter === f.key ? "text-ink3" : "text-ink3/80")}>{counts[f.key]}</span>
                </button>
              ))}
            </div>
            <div className="ml-auto flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink3" aria-hidden />
                <input ref={search} value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === "Escape" && (setQuery(""), (e.target as HTMLInputElement).blur())} placeholder="Search" aria-label="Search leads" className="h-9 w-44 rounded-lg border border-line2 bg-surface pl-8 pr-8 text-sm placeholder:text-ink3 focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20 sm:w-56" />
                {!query && (
                  <span className="absolute right-2 top-1/2 -translate-y-1/2">
                    <Kbd>/</Kbd>
                  </span>
                )}
              </div>
              <select value={sort} onChange={(e) => setSort(e.target.value as Sort)} aria-label="Sort leads" className="h-9 rounded-lg border border-line2 bg-surface px-2.5 text-sm text-ink2 focus:border-accent focus:outline-none">
                <option value="newest">Newest first</option>
                <option value="fit">Best fit first</option>
                <option value="next">Next step soonest</option>
              </select>
              <button aria-pressed={hasEmail} onClick={() => setHasEmail((v) => !v)} className={cn("h-9 rounded-lg px-2.5 text-sm font-medium transition", hasEmail ? "bg-ink text-white" : "text-ink2 hover:bg-sunken")}>
                Has email
              </button>
            </div>
          </div>
        )}

        {isLoading && (
          <div className="space-y-2 rounded-2xl border border-line bg-surface p-4">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-12 w-full" />
            ))}
          </div>
        )}

        {empty && (
          <div className="rounded-2xl border border-dashed border-line2 bg-surface/50">
            <EmptyState icon={<Users className="h-5 w-5" />} title="Add your first lead" body="Paste a LinkedIn profile and get a fit score, a plan, and ready-to-send messages in about a minute.">
              <Button variant="primary" onClick={() => setAdding(true)}>
                Add a lead
              </Button>
              <Button onClick={() => setImporting(true)}>
                Import a CSV
              </Button>
            </EmptyState>
          </div>
        )}

        {leads && leads.length > 0 && visible.length === 0 && (
          <div className="rounded-2xl border border-line bg-surface">
            <EmptyState icon={<Search className="h-5 w-5" />} title="No leads match" body="Try a different search or clear a filter.">
              <Button onClick={() => { setQuery(""); setFilter("all"); setHasEmail(false); }}>Clear filters</Button>
            </EmptyState>
          </div>
        )}

        {visible.length > 0 && <LeadsTable leads={visible} onOpen={openLead} activeId={openId} />}
      </div>

      <AddLeadModal open={adding} onClose={() => setAdding(false)} onCreated={openLead} onOpenExisting={openLead} />
      <ImportModal open={importing} onClose={() => setImporting(false)} />
      <LeadDrawer id={openId} onClose={() => openLead(null)} />
    </>
  );
}

/** One calm line that says what to do, so this page never feels like a wall of data. */
function NextUp({ leads }: { leads: Lead[] }) {
  const toSend = leads.filter((l) => l.next_action === "start_outreach").length;
  const waiting = leads.filter(isWaiting).length;
  const toMessage = leads.filter((l) => l.next_action === "send_message" || l.next_action === "follow_up").length;
  const parts = [
    toSend > 0 && `${toSend} ready for a LinkedIn request`,
    waiting > 0 && `${waiting} waiting to accept`,
    toMessage > 0 && `${toMessage} ${toMessage === 1 ? "message" : "messages"} to send`,
  ].filter(Boolean) as string[];
  if (!parts.length) return null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-surface px-4 py-3 shadow-card">
      <div className="min-w-0">
        <p className="text-sm font-semibold text-ink">What to do next</p>
        <p className="text-sm text-ink2">{parts.join(" · ")}</p>
      </div>
      <Link href="/today" className="inline-flex h-9 items-center rounded-lg bg-ink px-3.5 text-sm font-medium text-white shadow-card transition hover:bg-ink/90">
        Go to Today
      </Link>
    </div>
  );
}
