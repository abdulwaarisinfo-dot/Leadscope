"use client";

import { Button } from "@/components/ui/Button";
import { useToast } from "@/components/ui/Toast";
import { api } from "@/lib/api";
import { relativeDay } from "@/lib/format";
import { refreshLeadViews } from "@/lib/hooks";
import { clearOpened, markOpened, useOpened } from "@/lib/invite";
import type { ActionButton, Lead, LeadDetail } from "@/lib/types";

/** True when this lead is at the "send the LinkedIn request" step and has a profile link to open. */
export function canSendOnLinkedIn(lead: Lead): boolean {
  return lead.next_action === "start_outreach" && !!lead.linkedin_url && lead.buttons.some((b) => b.action === "invite_sent");
}

type Toast = ReturnType<typeof useToast>;

/** Record the request as sent (with a short Undo). Used by every "Request sent" button. */
export async function markInviteSent(lead: Pick<Lead, "id">, toast: Toast): Promise<LeadDetail> {
  const updated = await api.post<LeadDetail>(`/leads/${lead.id}/actions`, { action: "invite_sent" });
  clearOpened(lead.id);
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
  toast.success(`Marked as sent.${when}`, { label: "Undo", run: undo });
  return updated;
}

/** Step 1 of a LinkedIn request: open their profile (the note is copied for pasting). Nothing is marked as sent yet. */
export function SendOnLinkedIn({ lead, size = "md" }: { lead: Lead; size?: "sm" | "md" }) {
  const toast = useToast();
  const opened = useOpened(lead.id);
  const note = lead.drafts.find((d) => d.key === "invite")?.body ?? "";

  const go = () => {
    // Open and copy inside the click so the browser allows both.
    window.open(lead.linkedin_url, "_blank", "noopener,noreferrer");
    if (note) void navigator.clipboard?.writeText(note).catch(() => undefined);
    markOpened(lead.id);
    toast.success(note ? "Profile opened. Your note is copied, paste it when LinkedIn asks to add a note." : "Profile opened.");
  };

  if (opened) {
    return (
      <Button size={size} variant="secondary" onClick={go}>
        Open profile again
      </Button>
    );
  }
  return (
    <Button size={size} variant={lead.buttons.some((b) => b.action === "email_sent") ? "secondary" : "primary"} onClick={go}>
      Open profile
    </Button>
  );
}

/**
 * Buttons of the "send request" step. Before the profile is opened the old button is "I already sent it". After the profile
 * was opened, the same button becomes the main one: "Request sent" (what you press when you come back).
 */
export function withSendOnLinkedIn(buttons: ActionButton[], opened = false): ActionButton[] {
  const mapped = buttons.map((b) => (b.action === "invite_sent" ? (opened ? { ...b, label: "Request sent", tone: "primary" as const } : { ...b, label: "I already sent it", tone: "default" as const }) : b));
  return opened ? [...mapped.filter((b) => b.action === "invite_sent"), ...mapped.filter((b) => b.action !== "invite_sent")] : mapped;
}
