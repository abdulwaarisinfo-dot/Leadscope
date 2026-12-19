"use client";

import { AlertCircle, Check, Loader2 } from "lucide-react";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Checkbox, Field, Input, Textarea } from "@/components/ui/Fields";
import { Kbd } from "@/components/ui/Misc";
import { Modal } from "@/components/ui/Overlay";
import { useToast } from "@/components/ui/Toast";
import { api, ApiError } from "@/lib/api";
import { cn, displayName } from "@/lib/format";
import { refreshLeadViews, useLeads, useSettings } from "@/lib/hooks";
import type { Lead, LeadDetail } from "@/lib/types";

const EMPTY = { profile_text: "", linkedin_url: "", company_website: "", email: "" };

// Every LinkedIn profile link in a block of text (one per line, or split by spaces or commas). Repeats are dropped.
const LINK_RE = /(?:https?:\/\/)?(?:[\w-]+\.)?linkedin\.com\/in\/[^\s,;]+/gi;
const MAX_PER_PASTE = 30;

function slugOf(url: string): string {
  return (url.toLowerCase().match(/\/in\/([^/?#\s]+)/)?.[1] ?? url.toLowerCase()).replace(/\/+$/, "");
}

function findLinks(text: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of text.match(LINK_RE) ?? []) {
    const slug = slugOf(raw);
    if (seen.has(slug)) continue;
    seen.add(slug);
    out.push(raw);
  }
  return out.slice(0, MAX_PER_PASTE);
}

function prettySlug(url: string): string {
  const slug = url.match(/\/in\/([^/?#\s]+)/)?.[1] ?? url;
  try {
    return decodeURIComponent(slug).replace(/-[0-9a-f]{6,}$/i, "").replace(/-/g, " ");
  } catch {
    return slug.replace(/-/g, " ");
  }
}

interface Entry {
  key: string;
  url: string;
  id?: number;
  phase: "adding" | "added" | "duplicate" | "error";
  message?: string;
  existingId?: number;
}

export function AddLeadModal({ open, onClose, onCreated, onOpenExisting }: { open: boolean; onClose: () => void; onCreated: (id: number) => void; onOpenExisting: (id: number) => void }) {
  const toast = useToast();
  const { data: settings } = useSettings();
  const { data: leads } = useLeads();
  const [form, setForm] = useState(EMPTY);
  const [enrich, setEnrich] = useState(true);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [error, setError] = useState("");
  const counter = useRef(0);

  const set = (k: keyof typeof EMPTY, v: string) => setForm((f) => ({ ...f, [k]: v }));
  const links = findLinks(form.linkedin_url);
  const apolloOn = enrich && !!settings?.apollo_configured && !form.email;
  const hasText = form.profile_text.trim().length >= 40;
  const canSubmit = hasText || links.length > 0;
  const leadOf = (id?: number): Lead | undefined => (id ? leads?.find((l) => l.id === id) : undefined);

  const close = () => {
    const working = entries.filter((e) => e.phase === "added" && leadOf(e.id)?.analysis_status === "running").length;
    if (working > 0) toast.success(`${working} lead${working === 1 ? " is" : "s are"} still being analyzed. You can keep working.`);
    setForm(EMPTY);
    setEntries([]);
    setError("");
    onClose();
  };

  const patchEntry = (key: string, patch: Partial<Entry>) => setEntries((list) => list.map((e) => (e.key === key ? { ...e, ...patch } : e)));

  const addOne = async (entry: Entry, extra: typeof EMPTY) => {
    try {
      const lead = await api.post<LeadDetail>("/leads", { ...extra, linkedin_url: entry.url, enrich: enrich && !!settings?.apollo_configured });
      patchEntry(entry.key, { phase: "added", id: lead.id });
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Could not add this one.";
      if (e instanceof ApiError && e.status === 409) {
        const m = msg.match(/lead (\d+)\)/);
        patchEntry(entry.key, { phase: "duplicate", message: "Already in your list", existingId: m ? Number(m[1]) : undefined });
      } else {
        patchEntry(entry.key, { phase: "error", message: msg });
      }
    }
    void refreshLeadViews();
  };

  const submit = async () => {
    if (!canSubmit) return;
    setError("");
    // Pasted profile text (or extra details) belongs to ONE person, so that is a single add.
    const single = hasText || !!form.email || !!form.company_website.trim();
    const urls = single ? [links[0] ?? ""] : links;
    const extra = single ? form : EMPTY;
    const fresh: Entry[] = urls.map((url) => ({ key: `e${++counter.current}`, url, phase: "adding" }));
    setEntries((list) => [...fresh, ...list]);
    // Clear the box straight away so the next link can be pasted while these are added.
    setForm(EMPTY);
    document.getElementById("add-lead-links")?.focus();
    for (const entry of fresh) await addOne(entry, extra);
  };

  const retry = async (entry: Entry) => {
    patchEntry(entry.key, { phase: "adding", message: undefined });
    await addOne(entry, EMPTY);
  };

  const rerun = async (entry: Entry) => {
    if (!entry.id) return;
    try {
      await api.post<LeadDetail>(`/leads/${entry.id}/analyze`);
      await refreshLeadViews();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not start again.");
    }
  };

  const rows = entries.map((e) => ({ e, lead: leadOf(e.id) }));
  const ready = rows.filter((r) => r.lead?.analysis_status === "done").length;
  const settled = rows.filter((r) => r.e.phase === "duplicate" || r.e.phase === "error" || r.lead?.analysis_status === "failed").length;
  const total = rows.length;
  const pct = total ? Math.round(((ready + settled) / total) * 100) : 0;

  return (
    <Modal
      open={open}
      onClose={close}
      wide
      title="Add leads"
      description="Paste one LinkedIn link or many, one per line. Keep adding while they are analyzed."
      footer={
        <>
          <span className="mr-auto hidden items-center gap-1 text-xs text-ink3 sm:flex">
            <Kbd>↵</Kbd> to add, <Kbd>Shift</Kbd>
            <Kbd>↵</Kbd> for a new line
          </span>
          <Button variant="ghost" onClick={close}>
            {total > 0 ? "Done" : "Cancel"}
          </Button>
          <Button variant="primary" onClick={submit} disabled={!canSubmit}>
            {links.length > 1 && !hasText ? `Add ${links.length} leads` : "Add lead"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="LinkedIn profile links" hint={links.length > 1 ? `${links.length} links found. They are added one after another and analyzed two at a time.` : "A link is enough. Paste the next one as soon as this one is added, you do not have to wait."}>
          <Textarea
            id="add-lead-links"
            autoFocus
            minRows={2}
            value={form.linkedin_url}
            onChange={(e) => set("linkedin_url", e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void submit();
              }
            }}
            placeholder={"linkedin.com/in/…\nlinkedin.com/in/…"}
            className="max-h-40 overflow-y-auto"
          />
        </Field>

        {total > 0 && (
          <section aria-label="Added leads" className="animate-fadeIn">
            <div className="mb-2 flex items-baseline justify-between gap-3">
              <h3 className="text-sm font-semibold text-ink">Added just now</h3>
              <span className="text-xs text-ink3" aria-live="polite">
                {ready + settled >= total ? (settled > 0 ? `${ready} ready, ${settled} need a look` : `All ${total} ready`) : `${ready} of ${total} ready`}
              </span>
            </div>
            <div className="mb-2 h-1 overflow-hidden rounded-full bg-sunken" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
              <div className="h-full rounded-full bg-accent transition-[width] duration-500 ease-out" style={{ width: `${pct}%` }} />
            </div>
            <ul className="max-h-72 space-y-1.5 overflow-y-auto pr-0.5">
              {rows.map(({ e, lead }) => (
                <EntryRow key={e.key} entry={e} lead={lead} onOpen={(id) => { close(); onCreated(id); }} onOpenExisting={(id) => { close(); onOpenExisting(id); }} onRetry={() => retry(e)} onRerun={() => rerun(e)} />
              ))}
            </ul>
            {rows.some((r) => r.e.phase === "added" && r.lead?.analysis_status === "running") && (
              <p className="mt-2 text-xs text-ink3">You can close this window. Analysis keeps going and each lead appears in your list as it finishes.</p>
            )}
          </section>
        )}

        <Checkbox
          checked={apolloOn}
          disabled={!settings?.apollo_configured || !!form.email}
          onChange={setEnrich}
          label="Look people up with Apollo"
          hint={settings?.apollo_configured ? "Fills name, role, company and work email. Uses one Apollo credit when a match is found." : "Optional. Add an Apollo key in Settings to fill these in automatically."}
        />
        <details className="group rounded-xl border border-line" open={!!form.profile_text}>
          <summary className="cursor-pointer select-none px-3.5 py-2.5 text-sm font-medium text-ink2 hover:text-ink">One person with more details (optional, makes the result sharper)</summary>
          <div className="space-y-4 border-t border-line px-3.5 py-3.5">
            <Field label="Profile text" hint="Open their profile, press Ctrl/⌘ + A, then Ctrl/⌘ + C, and paste here. Extra page noise is fine. This adds one person.">
              <Textarea minRows={6} value={form.profile_text} onChange={(e) => set("profile_text", e.target.value)} placeholder="Paste the profile here…" className="max-h-64 overflow-y-auto" />
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Company website" hint="We try to find it ourselves.">
                <Input value={form.company_website} onChange={(e) => set("company_website", e.target.value)} placeholder="company.com" />
              </Field>
              <Field label="Email" hint="Only if you already have it.">
                <Input type="email" value={form.email} onChange={(e) => set("email", e.target.value)} placeholder="name@company.com" />
              </Field>
            </div>
          </div>
        </details>
        {error && (
          <div role="alert" className="rounded-xl bg-red-50 px-3.5 py-2.5 text-sm text-red-900 ring-1 ring-inset ring-red-200">
            {error}
          </div>
        )}
      </div>
    </Modal>
  );
}

function EntryRow({ entry, lead, onOpen, onOpenExisting, onRetry, onRerun }: { entry: Entry; lead?: Lead; onOpen: (id: number) => void; onOpenExisting: (id: number) => void; onRetry: () => void; onRerun: () => void }) {
  const status = lead?.analysis_status;
  const name = lead?.full_name ? displayName(lead) : prettySlug(entry.url);
  let kind: "work" | "done" | "problem" = "work";
  let text = "Adding…";
  if (entry.phase === "duplicate") {
    kind = "problem";
    text = entry.message ?? "Already in your list";
  } else if (entry.phase === "error") {
    kind = "problem";
    text = entry.message ?? "Could not add this one";
  } else if (entry.phase === "added") {
    if (status === "done") {
      kind = "done";
      const score = lead?.analysis?.fit_score;
      text = [lead?.job_title, lead?.company_name].filter(Boolean).join(" at ") || "Ready";
      if (typeof score === "number") text = `Fit ${score}. ${text}`;
    } else if (status === "failed") {
      kind = "problem";
      text = lead?.analysis_error || "The analysis did not finish.";
    } else if (!lead?.full_name) {
      text = "Reading the LinkedIn profile…";
    } else {
      text = "Writing the analysis…";
    }
  }
  const working = kind === "work";
  return (
    <li className="animate-rise">
      <div className={cn("relative overflow-hidden rounded-xl border px-3 py-2.5 transition-colors duration-300", kind === "done" ? "border-emerald-200 bg-emerald-50/40" : kind === "problem" ? "border-amber-200 bg-amber-50/50" : "border-line bg-surface")}>
        <div className="flex items-center gap-3">
          <span className={cn("flex h-6 w-6 shrink-0 items-center justify-center rounded-full", kind === "done" ? "bg-emerald-500 text-white" : kind === "problem" ? "bg-amber-100 text-amber-700" : "bg-sunken text-ink2")} aria-hidden>
            {kind === "done" ? <Check className="h-3.5 w-3.5 animate-pop motion-reduce:animate-none" /> : kind === "problem" ? <AlertCircle className="h-3.5 w-3.5" /> : <Loader2 className="h-3.5 w-3.5 animate-spin motion-reduce:animate-none" />}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium capitalize text-ink">{name}</p>
            <p key={text} className="truncate text-xs text-ink2 animate-fadeIn">{text}</p>
          </div>
          {kind === "done" && entry.id && (
            <Button size="sm" variant="ghost" onClick={() => onOpen(entry.id!)}>
              Open
            </Button>
          )}
          {entry.phase === "duplicate" && entry.existingId && (
            <Button size="sm" variant="ghost" onClick={() => onOpenExisting(entry.existingId!)}>
              Open it
            </Button>
          )}
          {entry.phase === "error" && (
            <Button size="sm" variant="ghost" onClick={onRetry}>
              Try again
            </Button>
          )}
          {entry.phase === "added" && status === "failed" && (
            <Button size="sm" variant="ghost" onClick={onRerun}>
              Try again
            </Button>
          )}
        </div>
        {working && (
          <span className="pointer-events-none absolute inset-x-0 bottom-0 block h-0.5 overflow-hidden bg-line/60" aria-hidden>
            <span className="block h-full w-1/4 rounded-full bg-accent/70 animate-sweep motion-reduce:animate-none" />
          </span>
        )}
      </div>
    </li>
  );
}
