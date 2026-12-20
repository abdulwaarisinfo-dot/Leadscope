"use client";

import { AlertCircle } from "lucide-react";
import type { KeyboardEvent } from "react";
import { Avatar, Skeleton, StagePill } from "@/components/ui/Misc";
import { cn, displayName, domainOf, dueTone, fitTone, relativeDay } from "@/lib/format";
import type { Lead } from "@/lib/types";
import { isWaiting } from "@/lib/waiting";

// One clean row per lead: who, where they work, how good a fit, and what happens next. Everything else is in the lead's panel.
const GRID = "md:grid-cols-[minmax(0,2.2fr)_minmax(0,1.5fr)_7.5rem_minmax(0,1.9fr)]";

export function LeadsTable({ leads, onOpen, activeId }: { leads: Lead[]; onOpen: (id: number) => void; activeId: number | null; apolloReady?: boolean }) {
  const onKey = (e: KeyboardEvent<HTMLElement>, id: number) => {
    if (e.key === "Enter") onOpen(id);
    if (e.key === "ArrowDown") (e.currentTarget.parentElement?.nextElementSibling?.firstElementChild as HTMLElement | null)?.focus();
    if (e.key === "ArrowUp") (e.currentTarget.parentElement?.previousElementSibling?.firstElementChild as HTMLElement | null)?.focus();
  };
  return (
    <div className="overflow-hidden rounded-2xl border border-line bg-surface shadow-card">
      <div className={cn("hidden gap-4 border-b border-line bg-sunken/50 px-5 py-2.5 text-xs font-medium text-ink3 md:grid", GRID)} role="row">
        <span>Lead</span>
        <span>Company</span>
        <span>Fit</span>
        <span>Status</span>
      </div>
      <ul>
        {leads.map((lead) => (
          <li key={lead.id} className="border-b border-line last:border-b-0">
            <Row lead={lead} active={lead.id === activeId} onOpen={onOpen} onKey={onKey} />
          </li>
        ))}
      </ul>
    </div>
  );
}

function Row({ lead, active, onOpen, onKey }: { lead: Lead; active: boolean; onOpen: (id: number) => void; onKey: (e: KeyboardEvent<HTMLElement>, id: number) => void }) {
  const a = lead.analysis;
  const running = lead.analysis_status === "running";
  const name = displayName(lead);
  const company = lead.company_name || lead.employment || "";
  return (
    <div role="button" tabIndex={0} onClick={() => onOpen(lead.id)} onKeyDown={(e) => onKey(e, lead.id)} aria-current={active ? "true" : undefined} className={cn("grid cursor-pointer grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 px-5 py-3.5 outline-none transition-colors md:items-center", GRID, active ? "bg-accent/[0.05]" : "hover:bg-sunken/60 focus-visible:bg-sunken/60")}>
      <div className="flex min-w-0 items-center gap-3">
        <Avatar name={name} size={36} />
        <div className="min-w-0">
          <p className="truncate text-[15px] font-semibold text-ink">{name}</p>
          <p className="truncate text-sm text-ink2">{lead.job_title || (running ? "Reading the profile…" : "No title yet")}</p>
          <p className="truncate text-sm text-ink3 md:hidden">{company}</p>
        </div>
      </div>

      <div className="hidden min-w-0 md:block">
        <p className={cn("truncate text-sm", company ? "text-ink" : "text-ink3")}>{company || "—"}</p>
        {lead.company_website && <p className="truncate text-xs text-ink3">{domainOf(lead.company_website)}</p>}
      </div>

      <div className="row-start-1 justify-self-end md:row-auto md:justify-self-start">
        <FitChip lead={lead} />
      </div>

      <div className="col-span-2 min-w-0 md:col-span-1">
        <Status lead={lead} />
      </div>
    </div>
  );
}

function FitChip({ lead }: { lead: Lead }) {
  const a = lead.analysis;
  if (lead.analysis_status === "running") return <Skeleton className="h-6 w-20 rounded-full" />;
  if (lead.analysis_status === "failed")
    return (
      <span className="inline-flex items-center gap-1 text-xs font-medium text-bad" title={lead.analysis_error}>
        <AlertCircle className="h-3.5 w-3.5" aria-hidden /> Failed
      </span>
    );
  if (!a) return <span className="text-xs text-ink3">Not analyzed</span>;
  const t = fitTone(a.fit_score);
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset", t.chip)} title={`Fit score ${a.fit_score} out of 100`}>
      <span className="tabular-nums">{a.fit_score}</span>
      <span className="font-medium opacity-80">{t.label}</span>
    </span>
  );
}

function Status({ lead }: { lead: Lead }) {
  const waiting = isWaiting(lead);
  let text = lead.next_action_label;
  let when = "";
  if (waiting) text = "Waiting for them to accept";
  else if (lead.next_action && lead.next_action !== "start_outreach") when = relativeDay(lead.next_action_at);
  if (!lead.next_action) text = "";
  return (
    <div className="flex min-w-0 items-center gap-2.5">
      <StagePill stage={lead.stage} />
      {text && <span className="min-w-0 truncate text-sm text-ink2">{text}</span>}
      {text && when && <span className={cn("shrink-0 text-xs font-medium", dueTone(lead.next_action_at, lead.next_action))}>{when}</span>}
    </div>
  );
}
