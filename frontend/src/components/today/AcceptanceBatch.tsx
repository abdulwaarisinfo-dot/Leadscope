"use client";

import { ExternalLink, FileUp } from "lucide-react";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Avatar } from "@/components/ui/Misc";
import { useToast } from "@/components/ui/Toast";
import { api } from "@/lib/api";
import { displayName, relativeDay } from "@/lib/format";
import { refreshLeadViews } from "@/lib/hooks";
import type { ConnectionsResult, Lead, LeadDetail } from "@/lib/types";

const SENT_PAGE = "https://www.linkedin.com/mynetwork/invitation-manager/sent/";

/** All the "did they accept?" checks in one place, so it is one short pass on LinkedIn instead of one trip per lead. */
export function AcceptanceBatch({ leads, onOpen }: { leads: Lead[]; onOpen: (id: number) => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState("");
  const file = useRef<HTMLInputElement>(null);

  const mark = async (l: Lead, action: "accepted" | "snooze") => {
    setBusy(`${l.id}:${action}`);
    try {
      const updated = await api.post<LeadDetail>(`/leads/${l.id}/actions`, action === "snooze" ? { action, days: 3 } : { action });
      toast.success(`${displayName(l).split(" ")[0]}: ${updated.activities[0]?.note ?? "updated"}`);
      await refreshLeadViews();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setBusy("");
    }
  };

  const upload = async (f: File | undefined) => {
    if (!f) return;
    setBusy("file");
    try {
      const form = new FormData();
      form.append("file", f);
      const r = await api.upload<ConnectionsResult>("/leads/connections", form);
      toast.success(r.marked_accepted ? `${r.marked_accepted} marked as accepted from your Connections file.` : "Nobody new in that file. Your waiting requests are unchanged.");
      await refreshLeadViews();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not read that file.");
    } finally {
      setBusy("");
      if (file.current) file.current.value = "";
    }
  };

  return (
    <section aria-label="Check who accepted" className="rounded-2xl border border-line2 bg-sunken/60 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-[15px] font-semibold text-ink">
            {leads.length} {leads.length === 1 ? "request is" : "requests are"} waiting for an answer
          </h2>
          <p className="mt-0.5 text-sm text-ink2">One quick pass: open your sent invitations, then tap who has accepted. Anyone no longer listed there has most likely accepted.</p>
        </div>
        <a href={SENT_PAGE} target="_blank" rel="noreferrer" className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-ink px-3 text-sm font-medium text-white transition hover:bg-ink/90">
          Open sent invitations <ExternalLink className="h-3.5 w-3.5" aria-hidden />
        </a>
      </div>

      <ul className="mt-3 divide-y divide-line overflow-hidden rounded-xl border border-line bg-surface">
        {leads.map((l) => (
          <li key={l.id} className="flex items-center gap-3 px-3 py-2.5">
            <Avatar name={displayName(l)} size={32} />
            <button onClick={() => onOpen(l.id)} className="min-w-0 flex-1 text-left">
              <span className="block truncate text-sm font-medium text-ink">{displayName(l)}</span>
              <span className="block truncate text-xs text-ink3">
                {[l.company_name, l.invite_sent_at ? `request sent ${relativeDay(l.invite_sent_at).toLowerCase()}` : ""].filter(Boolean).join(" · ")}
              </span>
            </button>
            <Button size="sm" variant="primary" loading={busy === `${l.id}:accepted`} disabled={!!busy} onClick={() => mark(l, "accepted")}>
              Accepted
            </Button>
            <Button size="sm" variant="secondary" loading={busy === `${l.id}:snooze`} disabled={!!busy} onClick={() => mark(l, "snooze")}>
              Not yet
            </Button>
          </li>
        ))}
      </ul>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-ink3">
        <span>Skip the tapping: upload your LinkedIn Connections file and matches are marked for you. LinkedIn: Settings, Data privacy, Get a copy of your data, Connections.</span>
        <input ref={file} type="file" accept=".csv,text/csv" className="hidden" onChange={(e) => upload(e.target.files?.[0])} />
        <Button size="sm" variant="secondary" loading={busy === "file"} disabled={!!busy} icon={<FileUp className="h-3.5 w-3.5" />} onClick={() => file.current?.click()}>
          Upload Connections file
        </Button>
      </div>
    </section>
  );
}
