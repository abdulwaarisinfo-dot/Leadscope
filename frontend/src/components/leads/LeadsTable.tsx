"use client";

import { AlertCircle, ExternalLink, Search } from "lucide-react";
import { useState } from "react";
import type { KeyboardEvent, ReactNode } from "react";
import { Button } from "@/components/ui/Button";
import { Avatar, FitMeter, Skeleton, Spinner, StagePill } from "@/components/ui/Misc";
import { useToast } from "@/components/ui/Toast";
import { api } from "@/lib/api";
import { cn, displayName, domainOf, dueTone, relativeDay } from "@/lib/format";
import { refreshLeadViews } from "@/lib/hooks";
import type { Lead } from "@/lib/types";

const COLS = [
  { key: "lead", label: "Lead", w: 250, sticky: true },
  { key: "company", label: "Company", w: 190 },
  { key: "fit", label: "Fit", w: 130 },
  { key: "email", label: "Email", w: 220 },
  { key: "linkedin", label: "LinkedIn", w: 90 },
  { key: "why", label: "Why they fit", w: 300 },
  { key: "reach", label: "How to reach out", w: 300 },
  { key: "offer", label: "What to offer", w: 280 },
  { key: "stage", label: "Stage", w: 120 },
  { key: "next", label: "Next step", w: 190 },
];
const TOTAL = COLS.reduce((n, c) => n + c.w, 0);

export function LeadsTable({ leads, onOpen, activeId, apolloReady }: { leads: Lead[]; onOpen: (id: number) => void; activeId: number | null; apolloReady: boolean }) {
  const onKey = (e: KeyboardEvent<HTMLTableRowElement>, id: number) => {
    if (e.key === "Enter") onOpen(id);
    if (e.key === "ArrowDown") (e.currentTarget.nextElementSibling as HTMLElement | null)?.focus();
    if (e.key === "ArrowUp") (e.currentTarget.previousElementSibling as HTMLElement | null)?.focus();
  };
  return (
    <div className="overflow-auto rounded-2xl border border-line bg-surface shadow-card" style={{ maxHeight: "calc(100vh - 220px)" }}>
      <table className="border-separate border-spacing-0 text-left" style={{ width: TOTAL, tableLayout: "fixed" }}>
        <colgroup>
          {COLS.map((c) => (
            <col key={c.key} style={{ width: c.w }} />
          ))}
        </colgroup>
        <thead>
          <tr>
            {COLS.map((c) => (
              <th key={c.key} scope="col" className={cn("sticky top-0 z-10 border-b border-line bg-sunken px-3 py-2.5 text-xs font-semibold uppercase tracking-wider text-ink3", c.sticky && "left-0 z-20 border-r")}>
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {leads.map((lead) => (
            <Row key={lead.id} lead={lead} active={lead.id === activeId} onOpen={onOpen} onKey={onKey} apolloReady={apolloReady} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Row({ lead, active, onOpen, onKey, apolloReady }: { lead: Lead; active: boolean; onOpen: (id: number) => void; onKey: (e: KeyboardEvent<HTMLTableRowElement>, id: number) => void; apolloReady: boolean }) {
  const a = lead.analysis;
  const running = lead.analysis_status === "running";
  const name = displayName(lead);
  const cell = "border-b border-line px-3 py-3 align-top text-sm";

  return (
    <tr tabIndex={0} onClick={() => onOpen(lead.id)} onKeyDown={(e) => onKey(e, lead.id)} aria-selected={active} className={cn("group cursor-pointer outline-none", active ? "bg-accent/[0.04]" : "hover:bg-sunken/60 focus-visible:bg-sunken/60")}>
      <td className={cn(cell, "sticky left-0 z-[1] border-r bg-surface group-hover:bg-sunken", active && "bg-indigo-50/60")}>
        <div className="flex items-start gap-2.5">
          <Avatar name={name} size={32} />
          <div className="min-w-0">
            <p className="truncate font-medium text-ink">{name}</p>
            <p className="truncate text-xs text-ink2">{lead.job_title || (running ? "Reading profile…" : "")}</p>
          </div>
        </div>
      </td>
      <td className={cell}>
        <p className="truncate text-ink">{lead.company_name || <span className="text-ink3">{lead.employment || "—"}</span>}</p>
        {lead.company_website && <p className="truncate text-xs text-ink3">{domainOf(lead.company_website)}</p>}
      </td>
      <td className={cell}>
        {a ? <FitMeter score={a.fit_score} compact /> : running ? <Skeleton className="h-4 w-20" /> : <span className="text-ink3">—</span>}
      </td>
      <td className={cell}>
        <EmailCell lead={lead} apolloReady={apolloReady} />
      </td>
      <td className={cell}>
        {lead.linkedin_url ? (
          <a href={lead.linkedin_url} target="_blank" rel="noopener noreferrer" onClick={(e) => e.stopPropagation()} className="inline-flex items-center gap-1 text-accent hover:underline">
            Open <ExternalLink className="h-3 w-3" aria-hidden />
          </a>
        ) : (
          <span className="text-ink3">—</span>
        )}
      </td>
      <AnalysisCell className={cell} running={running} text={a?.why_fit} lead={lead} />
      <AnalysisCell className={cell} running={running} text={a?.approach} lead={lead} />
      <AnalysisCell className={cell} running={running} text={a?.offer} lead={lead} />
      <td className={cell}>
        <StagePill stage={lead.stage} />
      </td>
      <td className={cell}>
        {lead.next_action ? (
          <>
            <p className="truncate text-ink">{lead.next_action_label}</p>
            {lead.next_action !== "start_outreach" && <p className={cn("text-xs", dueTone(lead.next_action_at, lead.next_action))}>{relativeDay(lead.next_action_at)}</p>}
          </>
        ) : (
          <span className="text-ink3">—</span>
        )}
      </td>
    </tr>
  );
}

function AnalysisCell({ className, running, text, lead }: { className: string; running: boolean; text?: string; lead: Lead }): ReactNode {
  if (running)
    return (
      <td className={className}>
        <Skeleton className="mb-1.5 h-3 w-11/12" />
        <Skeleton className="h-3 w-7/12" />
      </td>
    );
  if (lead.analysis_status === "failed")
    return (
      <td className={className}>
        <span className="inline-flex items-center gap-1.5 text-xs text-bad" title={lead.analysis_error}>
          <AlertCircle className="h-3.5 w-3.5" aria-hidden /> Analysis failed
        </span>
      </td>
    );
  if (lead.analysis_status === "none")
    return (
      <td className={className}>
        <span className="text-xs text-ink3">Not analyzed yet</span>
      </td>
    );
  return (
    <td className={className}>
      <p className="clamp-2 text-ink2">{text || "—"}</p>
    </td>
  );
}

function EmailCell({ lead, apolloReady }: { lead: Lead; apolloReady: boolean }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  if (lead.email) return <p className="truncate text-ink">{lead.email}</p>;
  if (lead.enrich_status === "not_found") return <span className="text-xs text-ink3">Not found in Apollo</span>;
  if (!apolloReady) return <span className="text-ink3">—</span>;
  const find = async (e: React.MouseEvent) => {
    e.stopPropagation();
    setBusy(true);
    try {
      await api.post(`/leads/${lead.id}/enrich`);
      await refreshLeadViews();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Lookup failed.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Button size="sm" variant="secondary" onClick={find} disabled={busy} icon={busy ? <Spinner className="h-3.5 w-3.5" /> : <Search className="h-3.5 w-3.5" />} className="h-7 px-2 text-xs">
      Find email
    </Button>
  );
}
