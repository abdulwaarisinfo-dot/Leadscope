"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Textarea } from "@/components/ui/Fields";
import { useToast } from "@/components/ui/Toast";
import { api } from "@/lib/api";
import { cn } from "@/lib/format";
import { refreshLeadViews } from "@/lib/hooks";
import type { LeadDetail } from "@/lib/types";

const LEVEL = {
  strong: { label: "Strong", cls: "bg-emerald-50 text-emerald-800 ring-emerald-200" },
  partial: { label: "Partial", cls: "bg-amber-50 text-amber-800 ring-amber-200" },
  weak: { label: "Weak", cls: "bg-red-50 text-red-800 ring-red-200" },
  unknown: { label: "Unknown", cls: "bg-sunken text-ink3 ring-line2" },
} as const;

const VERDICTS = [
  { v: "high", label: "Too high" },
  { v: "right", label: "About right" },
  { v: "low", label: "Too low" },
] as const;

export function ScoreCard({ lead }: { lead: LeadDetail }) {
  const toast = useToast();
  const a = lead.analysis;
  const [note, setNote] = useState(lead.fit_feedback_note);
  const [pending, setPending] = useState<"high" | "low" | null>(null);
  const [busy, setBusy] = useState(false);
  if (!a) return null;

  const save = async (verdict: "" | "high" | "right" | "low", text = "") => {
    setBusy(true);
    try {
      await api.put<LeadDetail>(`/leads/${lead.id}/fit-feedback`, { verdict, note: text });
      await refreshLeadViews();
      setPending(null);
      if (verdict) toast.success("Noted. Future scores will learn from this.");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not save.");
    } finally {
      setBusy(false);
    }
  };

  const pick = (v: "high" | "right" | "low") => {
    if (lead.fit_feedback === v && pending === null) return void save("");
    setNote(v === lead.fit_feedback ? lead.fit_feedback_note : "");
    if (v === "right") return void save("right");
    setPending(v);
  };

  const askNote = pending !== null;
  const confidenceText = a.confidence === "low" ? "Low confidence: not much to go on. Add profile text to firm this up." : a.confidence === "medium" ? "Medium confidence" : a.confidence === "high" ? "High confidence" : "";

  return (
    <section aria-label="Why this score">
      <div className="mb-2 flex items-baseline justify-between gap-3">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-ink3">Why this score</h3>
        {confidenceText && <span className={cn("text-xs", a.confidence === "low" ? "font-medium text-amber-700" : "text-ink3")}>{confidenceText}</span>}
      </div>

      {a.prospect_type === "peer" && (
        <p className="mb-2 rounded-lg bg-amber-50 px-3 py-2 text-sm font-medium text-amber-900 ring-1 ring-inset ring-amber-200">
          Peer, not a buyer. They sell what you sell. Do not pitch. A referral or partner chat is the best case.
        </p>
      )}

      {a.scorecard.length > 0 && (
        <ul className="divide-y divide-line overflow-hidden rounded-xl border border-line">
          {a.scorecard.map((c) => (
            <li key={c.key} className="flex items-start gap-3 px-3.5 py-2.5">
              <span className={cn("mt-0.5 w-[4.5rem] shrink-0 rounded-md px-1.5 py-0.5 text-center text-xs font-medium ring-1 ring-inset", LEVEL[c.level].cls)}>{LEVEL[c.level].label}</span>
              <span className="min-w-0 text-sm">
                <span className="font-medium text-ink">{c.label}</span>
                {c.note && <span className="text-ink2">. {c.note}</span>}
              </span>
            </li>
          ))}
        </ul>
      )}

      {a.score_notes.length > 0 && (
        <ul className="mt-2 space-y-1">
          {a.score_notes.map((n) => (
            <li key={n} className="text-sm text-amber-800">{n}</li>
          ))}
        </ul>
      )}

      {!a.demo && (
        <div className="mt-3 rounded-xl bg-sunken/70 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-medium text-ink">Was this score right?</span>
            <div className="inline-flex rounded-lg bg-surface p-0.5 ring-1 ring-inset ring-line" role="group" aria-label="Your verdict on the score">
              {VERDICTS.map(({ v, label }) => (
                <button key={v} disabled={busy} aria-pressed={(pending ?? lead.fit_feedback) === v} onClick={() => pick(v)} className={cn("rounded-md px-2.5 py-1 text-sm font-medium transition", (pending ?? lead.fit_feedback) === v ? "bg-ink text-white" : "text-ink2 hover:text-ink")}>
                  {label}
                </button>
              ))}
            </div>
          </div>
          {askNote && (
            <div className="mt-3 space-y-2">
              <Textarea autoFocus minRows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder={pending === "high" ? "What did it miss? For example: owner-run clinics only, not groups." : "What did it miss? For example: they already tried a chatbot, so they are ready."} aria-label="What did the AI miss" />
              <div className="flex justify-end gap-2">
                <Button size="sm" variant="ghost" onClick={() => setPending(null)}>Cancel</Button>
                <Button size="sm" variant="primary" loading={busy} onClick={() => save(pending!, note)}>Save</Button>
              </div>
            </div>
          )}
          {!askNote && lead.fit_feedback && lead.fit_feedback_note && <p className="mt-2 text-sm text-ink2">Your note: {lead.fit_feedback_note}</p>}
          <p className="mt-2 text-xs text-ink3">Your answers teach the next analyses what a good lead looks like for you.</p>
        </div>
      )}
    </section>
  );
}
