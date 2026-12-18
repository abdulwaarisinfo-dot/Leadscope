"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Checkbox, Field, Input, Textarea } from "@/components/ui/Fields";
import { Kbd } from "@/components/ui/Misc";
import { Modal } from "@/components/ui/Overlay";
import { useToast } from "@/components/ui/Toast";
import { api, ApiError } from "@/lib/api";
import { refreshLeadViews, useSettings } from "@/lib/hooks";
import type { LeadDetail } from "@/lib/types";

const EMPTY = { profile_text: "", linkedin_url: "", company_website: "", email: "" };

export function AddLeadModal({ open, onClose, onCreated, onOpenExisting }: { open: boolean; onClose: () => void; onCreated: (id: number) => void; onOpenExisting: (id: number) => void }) {
  const toast = useToast();
  const { data: settings } = useSettings();
  const [form, setForm] = useState(EMPTY);
  const [enrich, setEnrich] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [existingId, setExistingId] = useState<number | null>(null);

  const set = (k: keyof typeof EMPTY, v: string) => setForm((f) => ({ ...f, [k]: v }));
  const close = () => {
    setForm(EMPTY);
    setError("");
    setExistingId(null);
    onClose();
  };
  const apolloOn = enrich && !!settings?.apollo_configured && !form.email;
  const hasText = form.profile_text.trim().length >= 40;
  const urlOnly = !hasText && form.linkedin_url.trim().length > 10;
  // A LinkedIn link alone is enough to add and analyze. Apollo (or pasted text) only makes the result sharper.
  const canSubmit = hasText || urlOnly;

  const submit = async () => {
    if (!canSubmit || busy) return;
    setBusy(true);
    setError("");
    setExistingId(null);
    try {
      const lead = await api.post<LeadDetail>("/leads", { ...form, enrich: enrich && !!settings?.apollo_configured });
      await refreshLeadViews();
      toast.success("Added. Analyzing now…");
      setForm(EMPTY);
      onClose();
      onCreated(lead.id);
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Could not add the lead.";
      setError(msg);
      if (e instanceof ApiError && e.status === 409) {
        const m = msg.match(/lead (\d+)\)/);
        if (m) setExistingId(Number(m[1]));
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={close}
      wide
      title="Add a lead"
      description="Paste a LinkedIn link. We handle the rest."
      footer={
        <>
          <span className="mr-auto hidden items-center gap-1 text-xs text-ink3 sm:flex">
            <Kbd>⌘</Kbd>
            <Kbd>↵</Kbd> to add
          </span>
          <Button variant="ghost" onClick={close}>
            Cancel
          </Button>
          <Button variant="primary" onClick={submit} loading={busy} disabled={!canSubmit}>
            Add and analyze
          </Button>
        </>
      }
    >
      <div onKeyDown={(e) => (e.metaKey || e.ctrlKey) && e.key === "Enter" && submit()} className="space-y-4">
        <Field label="LinkedIn profile link" hint={settings?.apollo_configured ? "This is enough. We look up their name, role, company and email, then research the company." : "This is enough to add and analyze. Paste their profile text below for a sharper result."}>
          <Input autoFocus value={form.linkedin_url} onChange={(e) => set("linkedin_url", e.target.value)} placeholder="linkedin.com/in/…" />
        </Field>
        <Checkbox
          checked={apolloOn}
          disabled={!settings?.apollo_configured || !!form.email}
          onChange={setEnrich}
          label="Look people up with Apollo"
          hint={settings?.apollo_configured ? "Fills name, role, company and work email. Uses one Apollo credit when a match is found." : "Optional. Add an Apollo key in Settings to fill these in automatically."}
        />
        <details className="group rounded-xl border border-line" open={!!form.profile_text}>
          <summary className="cursor-pointer select-none px-3.5 py-2.5 text-sm font-medium text-ink2 hover:text-ink">More details (optional, makes the result sharper)</summary>
          <div className="space-y-4 border-t border-line px-3.5 py-3.5">
            <Field label="Profile text" hint="Open their profile, press Ctrl/⌘ + A, then Ctrl/⌘ + C, and paste here. Extra page noise is fine.">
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
        {urlOnly && !apolloOn && (
          <div role="status" className="rounded-xl bg-amber-50 px-3.5 py-2.5 text-sm text-amber-900 ring-1 ring-inset ring-amber-200">
            LinkedIn does not let tools read profiles, so a link alone needs Apollo. Add your Apollo key in Settings, or paste the profile text under More details.
          </div>
        )}
        {error && (
          <div role="alert" className="flex items-center justify-between gap-3 rounded-xl bg-red-50 px-3.5 py-2.5 text-sm text-red-900 ring-1 ring-inset ring-red-200">
            <span>{error}</span>
            {existingId && (
              <Button size="sm" onClick={() => { close(); onOpenExisting(existingId); }}>
                Open it
              </Button>
            )}
          </div>
        )}
      </div>
    </Modal>
  );
}
