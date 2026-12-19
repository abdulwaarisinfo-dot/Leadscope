"use client";

import { ArrowUpRight, Check } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Avatar, CopyButton } from "@/components/ui/Misc";
import { useToast } from "@/components/ui/Toast";
import { api } from "@/lib/api";
import { cn, displayName, dueTone, relativeDay } from "@/lib/format";
import { refreshLeadViews } from "@/lib/hooks";
import type { ActionButton, Lead, LeadDetail } from "@/lib/types";
import { SendOnLinkedIn, canSendOnLinkedIn, withSendOnLinkedIn } from "@/components/leads/SendOnLinkedIn";

export function QueueCard({ lead, onOpen }: { lead: Lead; onOpen: (id: number) => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState("");
  const name = displayName(lead);
  const draft = lead.drafts[0];

  const act = async (b: ActionButton) => {
    setBusy(b.action + (b.days ?? ""));
    try {
      const updated = await api.post<LeadDetail>(`/leads/${lead.id}/actions`, { action: b.action, days: b.days });
      toast.success(`${name.split(" ")[0]}: ${updated.activities[0]?.note ?? "updated"}`);
      await refreshLeadViews();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Something went wrong.");
      setBusy("");
    }
  };

  return (
    <article className="rounded-2xl border border-line bg-surface p-4 shadow-card transition hover:border-line2">
      <div className="flex items-start gap-3">
        <Avatar name={name} size={40} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-baseline gap-x-2">
            <h3 className="truncate text-[15px] font-semibold text-ink">{name}</h3>
            <span className="truncate text-sm text-ink2">{[lead.job_title, lead.company_name].filter(Boolean).join(" · ")}</span>
          </div>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-sm">
            <span className="font-medium text-ink">{lead.next_action_label}</span>
            {lead.next_action !== "start_outreach" && <span className={cn("text-xs font-medium", dueTone(lead.next_action_at, lead.next_action))}>{relativeDay(lead.next_action_at)}</span>}
          </p>
        </div>
        <button onClick={() => onOpen(lead.id)} className="inline-flex h-8 items-center gap-1 rounded-lg px-2 text-sm font-medium text-ink2 transition hover:bg-sunken hover:text-ink" aria-label={`Open ${name}`}>
          Open <ArrowUpRight className="h-3.5 w-3.5" aria-hidden />
        </button>
      </div>

      {draft && (
        <div className="mt-3 rounded-xl bg-sunken/70 p-3">
          <div className="mb-1 flex items-center justify-between">
            <span className="text-xs font-medium text-ink2">{draft.title}</span>
            <div className="flex">
              {draft.subject && <CopyButton text={draft.subject} label="Subject" />}
              <CopyButton text={draft.body} label={draft.subject ? "Body" : "Copy"} />
            </div>
          </div>
          <p className="clamp-3 whitespace-pre-line text-sm leading-relaxed text-ink">{draft.body}</p>
        </div>
      )}
      {lead.drafts.length > 1 && (
        <div className="mt-2 rounded-xl bg-sunken/70 p-3">
          <div className="mb-1 flex items-center justify-between">
            <span className="text-xs font-medium text-ink2">{lead.drafts[1].title}</span>
            <CopyButton text={lead.drafts[1].body} />
          </div>
          <p className="clamp-2 whitespace-pre-line text-sm leading-relaxed text-ink">{lead.drafts[1].body}</p>
        </div>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        {canSendOnLinkedIn(lead) && <SendOnLinkedIn lead={lead} size="sm" primary={!lead.buttons.some((b) => b.action === "email_sent")} />}
        {(canSendOnLinkedIn(lead) ? withSendOnLinkedIn(lead.buttons) : lead.buttons).map((b) => (
          <Button key={b.action + (b.days ?? "")} size="sm" variant={b.tone === "primary" ? "primary" : b.tone === "danger" ? "danger" : "secondary"} loading={busy === b.action + (b.days ?? "")} disabled={!!busy} icon={b.tone === "primary" ? <Check className="h-3.5 w-3.5" /> : undefined} onClick={() => act(b)}>
            {b.label}
          </Button>
        ))}
      </div>
    </article>
  );
}
