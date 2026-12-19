"use client";

import { ExternalLink } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { useToast } from "@/components/ui/Toast";
import { api } from "@/lib/api";
import { relativeDay } from "@/lib/format";
import { refreshLeadViews } from "@/lib/hooks";
import type { ActionButton, Lead, LeadDetail } from "@/lib/types";

/** True when this lead is at the "send the LinkedIn request" step and has a profile link to open. */
export function canSendOnLinkedIn(lead: Lead): boolean {
  return lead.next_action === "start_outreach" && !!lead.linkedin_url && lead.buttons.some((b) => b.action === "invite_sent");
}

/** One click: copy the request note, open the profile, and record the request as sent (with Undo). The person goes back to
 *  nothing: the next check date is shown straight away. The old "Request sent" button stays for requests sent elsewhere. */
export function SendOnLinkedIn({ lead, size = "md", primary = true }: { lead: Lead; size?: "sm" | "md"; primary?: boolean }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const note = lead.drafts.find((d) => d.key === "invite")?.body ?? "";

  const go = async () => {
    // Open and copy first, inside the click, so the browser allows both.
    window.open(lead.linkedin_url, "_blank", "noopener,noreferrer");
    if (note) void navigator.clipboard?.writeText(note).catch(() => undefined);
    setBusy(true);
    try {
      const updated = await api.post<LeadDetail>(`/leads/${lead.id}/actions`, { action: "invite_sent" });
      const undo = async () => {
        try {
          await api.post<LeadDetail>(`/leads/${lead.id}/actions`, { action: "undo_invite" });
          await refreshLeadViews();
          toast.success("Undone. The request is not marked as sent.");
        } catch (e) {
          toast.error(e instanceof Error ? e.message : "Could not undo.");
        }
      };
      const when = updated.next_action_at ? ` We will ask you to check ${relativeDay(updated.next_action_at).toLowerCase()}.` : "";
      toast.success(`${note ? "Note copied. " : ""}Marked as sent.${when}`, { label: "Undo", run: undo });
      await refreshLeadViews();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Button size={size} variant={primary ? "primary" : "secondary"} loading={busy} icon={<ExternalLink className="h-4 w-4" />} onClick={go}>
      {note ? "Copy note and open LinkedIn" : "Open LinkedIn and mark sent"}
    </Button>
  );
}

/** The buttons of the "send request" step with the one-click button first and the old one quieter. */
export function withSendOnLinkedIn(buttons: ActionButton[]): ActionButton[] {
  return buttons.map((b) => (b.action === "invite_sent" ? { ...b, label: "I already sent it", tone: "default" as const } : b));
}
