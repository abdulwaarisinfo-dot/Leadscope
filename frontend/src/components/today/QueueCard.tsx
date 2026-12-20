"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Avatar, CopyButton } from "@/components/ui/Misc";
import { useToast } from "@/components/ui/Toast";
import { api } from "@/lib/api";
import { cn, displayName, dueTone, relativeDay } from "@/lib/format";
import { refreshLeadViews } from "@/lib/hooks";
import { useOpened } from "@/lib/invite";
import { fitTone } from "@/lib/format";
import type { ActionButton, Lead, LeadDetail } from "@/lib/types";
import { SendOnLinkedIn, canSendOnLinkedIn, markInviteSent, withSendOnLinkedIn } from "@/components/leads/SendOnLinkedIn";

/** One task for today. Closed: who, what and when, in one line. Open: the message and the buttons. */
export function QueueCard({ lead, onOpen, expanded, onToggle }: { lead: Lead; onOpen: (id: number) => void; expanded: boolean; onToggle: () => void }) {
  const toast = useToast();
  const opened = useOpened(lead.id);
  const [busy, setBusy] = useState("");
  const name = displayName(lead);
  const first = name.split(" ")[0];
  const draft = lead.drafts[0];
  const score = lead.analysis?.fit_score;
  const late = lead.next_action !== "start_outreach" && lead.next_action_at ? dueTone(lead.next_action_at, lead.next_action) : "";
  const linkedinStep = canSendOnLinkedIn(lead);

  const act = async (b: ActionButton) => {
    setBusy(b.action + (b.days ?? ""));
    try {
      if (b.action === "invite_sent") await markInviteSent(lead, toast);
      else {
        const updated = await api.post<LeadDetail>(`/leads/${lead.id}/actions`, { action: b.action, days: b.days });
        toast.success(`${first}: ${updated.activities[0]?.note ?? "updated"}`);
      }
      await refreshLeadViews();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setBusy("");
    }
  };

  const buttons = linkedinStep ? withSendOnLinkedIn(lead.buttons, opened) : lead.buttons;

  return (
    <article className={cn("overflow-hidden rounded-2xl border bg-surface transition-shadow", expanded ? "border-line2 shadow-pop" : "border-line shadow-card hover:border-line2")}>
      <button type="button" onClick={onToggle} aria-expanded={expanded} className="flex w-full items-center gap-3 px-4 py-3 text-left">
        <Avatar name={name} size={36} />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[15px] font-semibold text-ink">{name}</span>
          <span className="block truncate text-sm text-ink2">{[lead.job_title, lead.company_name].filter(Boolean).join(" · ") || "No title yet"}</span>
        </span>
        {typeof score === "number" && <span className={cn("hidden shrink-0 rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums ring-1 ring-inset sm:inline", fitTone(score).chip)}>Fit {score}</span>}
        {late && <span className={cn("shrink-0 text-xs font-medium", late)}>{relativeDay(lead.next_action_at)}</span>}
        <span className="w-12 shrink-0 text-right text-sm font-medium text-accent">{expanded ? "Close" : "Start"}</span>
      </button>

      {expanded && (
        <div className="animate-fadeIn border-t border-line px-4 pb-4 pt-3">
          {draft && (
            <div className="rounded-xl bg-sunken/70 p-3.5">
              <div className="mb-1.5 flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider text-ink3">{draft.title}</span>
                <div className="flex">
                  {draft.subject && <CopyButton text={draft.subject} label="Copy subject" />}
                  <CopyButton text={draft.body} label={draft.subject ? "Copy body" : "Copy"} />
                </div>
              </div>
              <p className="whitespace-pre-line text-sm leading-relaxed text-ink">{draft.body}</p>
            </div>
          )}
          {lead.drafts.length > 1 && (
            <div className="mt-2 rounded-xl bg-sunken/70 p-3.5">
              <div className="mb-1.5 flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider text-ink3">{lead.drafts[1].title}</span>
                <CopyButton text={lead.drafts[1].body} />
              </div>
              <p className="clamp-3 whitespace-pre-line text-sm leading-relaxed text-ink">{lead.drafts[1].body}</p>
            </div>
          )}

          {linkedinStep && (
            <p className="mt-3 text-sm text-ink2">
              {opened ? <><span className="font-medium text-ink">Step 2 of 2.</span> Send the request on LinkedIn, then come back and tap Request sent.</> : <><span className="font-medium text-ink">Step 1 of 2.</span> Open their profile. Your note is copied for you.</>}
            </p>
          )}

          <div className="mt-3 flex flex-wrap items-center gap-2">
            {linkedinStep && !opened && <SendOnLinkedIn lead={lead} size="sm" />}
            {buttons.map((b) => (
              <Button key={b.action + (b.days ?? "")} size="sm" variant={b.tone === "primary" ? "primary" : b.tone === "danger" ? "danger" : "secondary"} loading={busy === b.action + (b.days ?? "")} disabled={!!busy} onClick={() => act(b)}>
                {b.label}
              </Button>
            ))}
            {linkedinStep && opened && <SendOnLinkedIn lead={lead} size="sm" />}
            <button onClick={() => onOpen(lead.id)} className="ml-auto text-sm font-medium text-ink2 transition hover:text-ink">
              See full details
            </button>
          </div>
        </div>
      )}
    </article>
  );
}
