"use client";

import { ExternalLink, Globe, Mail, X } from "lucide-react";
import { useState } from "react";
import { CoachPanel } from "./CoachPanel";
import type { ReactNode } from "react";
import { Button, IconButton } from "@/components/ui/Button";
import { Input } from "@/components/ui/Fields";
import { Card, ClampText } from "@/components/ui/Card";
import { Avatar, Banner, FitMeter, Skeleton, StagePill } from "@/components/ui/Misc";
import { Menu } from "@/components/ui/Menu";
import { Drawer } from "@/components/ui/Overlay";
import { useToast } from "@/components/ui/Toast";
import { api } from "@/lib/api";
import { cn, displayName, domainOf, dueTone, relativeDay, shortDate } from "@/lib/format";
import { refreshLeadViews, useLead, useSettings } from "@/lib/hooks";
import type { ActionButton, Analysis, LeadDetail } from "@/lib/types";
import { DraftEditor } from "./DraftEditor";
import { LinkedInSection } from "./LinkedInSection";
import { useOpened } from "@/lib/invite";
import { SendOnLinkedIn, canSendOnLinkedIn, markInviteSent, withSendOnLinkedIn } from "./SendOnLinkedIn";
import { ScoreCard } from "./ScoreCard";

const SOURCE_LABEL: Record<string, string> = { profile: "Profile", website: "Website", apollo: "Apollo", your_profile: "Your business", inferred: "Inferred" };

export function LeadDrawer({ id, onClose }: { id: number | null; onClose: () => void }) {
  return (
    <Drawer open={id !== null} onClose={onClose} label="Lead details">
      {id !== null && <DrawerBody key={id} id={id} onClose={onClose} />}
    </Drawer>
  );
}

function DrawerBody({ id, onClose }: { id: number; onClose: () => void }) {
  const { data: lead, error, mutate } = useLead(id);
  const { data: settings } = useSettings();
  const toast = useToast();
  const [busy, setBusy] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [tab, setTab] = useState<"overview" | "coach">("overview");
  const opened = useOpened(id);

  const run = async (key: string, fn: () => Promise<LeadDetail | void>, success?: string) => {
    setBusy(key);
    try {
      const updated = await fn();
      if (updated) await mutate(updated, false);
      await refreshLeadViews();
      if (success) toast.success(success);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setBusy("");
    }
  };

  const act = (b: ActionButton) =>
    run(
      `act:${b.action}`,
      async () => {
        if (b.action === "invite_sent") return markInviteSent({ id }, toast);
        const updated = await api.post<LeadDetail>(`/leads/${id}/actions`, { action: b.action, days: b.days });
        toast.success(updated.activities[0]?.note ?? "Updated");
        return updated;
      },
    );

  const patch = (body: Record<string, unknown>, success?: string) => run("patch", () => api.patch<LeadDetail>(`/leads/${id}`, body), success);

  const saveDraft = async (draftKey: string, field: "subject" | "body", value: string) => {
    if (!lead?.analysis) return;
    const a: Analysis = structuredClone(lead.analysis);
    if (draftKey === "invite") a.linkedin_invite_note = value;
    else if (draftKey === "email" || draftKey === "message") a.first_message[field] = value;
    else if (draftKey.startsWith("follow_up_")) {
      const i = Number(draftKey.split("_")[2]) - 1;
      if (a.follow_ups[i]) a.follow_ups[i].body = value;
    }
    await patch({ analysis: a });
  };

  if (error && !lead) {
    return (
      <div className="p-6">
        <Banner tone="error" action={<Button size="sm" onClick={onClose}>Close</Button>}>
          This lead could not be loaded.
        </Banner>
      </div>
    );
  }
  if (!lead) return <DrawerSkeleton onClose={onClose} />;

  const a = lead.analysis;
  const name = displayName(lead);
  const analyzing = lead.analysis_status === "running";
  const closed = ["lost", "replied", "call_booked"].includes(lead.stage);

  return (
    <>
      <header className="border-b border-line px-5 pb-4 pt-5">
        <div className="flex items-start gap-3">
          <Avatar name={name} size={44} />
          <div className="min-w-0 flex-1">
            <h2 className="truncate text-lg font-semibold tracking-tight text-ink">{name}</h2>
            <p className="truncate text-sm text-ink2">{[lead.job_title, lead.company_name || lead.employment].filter(Boolean).join(" · ") || (analyzing ? "Reading the profile…" : "No title or company yet")}</p>
            <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5">
              <StagePill stage={lead.stage} />
              {a && <FitMeter score={a.fit_score} />}
              {lead.linkedin_url && (
                <a href={lead.linkedin_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
                  LinkedIn <ExternalLink className="h-3 w-3" aria-hidden />
                </a>
              )}
              {lead.company_website && (
                <a href={lead.company_website} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
                  <Globe className="h-3 w-3" aria-hidden /> {domainOf(lead.company_website)}
                </a>
              )}
            </div>
          </div>
          <IconButton label="Close" onClick={onClose}>
            <X className="h-4 w-4" />
          </IconButton>
        </div>
      </header>

      <div className="flex gap-1 border-b border-line px-4" role="tablist" aria-label="Lead sections">
        {([["overview", "Overview"], ["coach", "Reply coach"]] as const).map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={`-mb-px border-b-2 px-2.5 py-2.5 text-sm font-medium transition ${tab === k ? "border-ink text-ink" : "border-transparent text-ink2 hover:text-ink"}`}>
            {label}
          </button>
        ))}
      </div>

      {tab === "coach" ? (
        <CoachPanel id={id} firstName={name.split(" ")[0] || "They"} contacted={["contacted", "replied", "call_booked"].includes(lead.stage)} />
      ) : (
      <>
      <div className="flex-1 space-y-7 overflow-y-auto px-5 py-5">
        {analyzing && <AnalyzingNotice />}
        {lead.analysis_status === "failed" && (
          <Banner tone="error" action={<Button size="sm" loading={busy === "reanalyze"} onClick={() => run("reanalyze", () => api.post<LeadDetail>(`/leads/${id}/analyze`))}>Try again</Button>}>
            {lead.analysis_error || "The analysis did not finish."}
          </Banner>
        )}
        {lead.analysis_status === "none" && (
          <Banner tone="info" action={<Button size="sm" variant="primary" loading={busy === "reanalyze"} onClick={() => run("reanalyze", () => api.post<LeadDetail>(`/leads/${id}/analyze`))}>Analyze now</Button>}>
            This lead has not been analyzed yet.
          </Banner>
        )}
        {a?.demo && <Banner tone="warn">Demo analysis, not a real one. Analyze this lead again once the AI is on for real, researched results.</Banner>}

        {a && (lead.next_action || closed) && (
          <section aria-label="Next step" className="rounded-2xl border border-line2 bg-sunken/60 p-4">
            {closed ? (
              <div className="flex items-center justify-between gap-3">
                <div>
                  <p className="text-sm font-semibold text-ink">{lead.stage === "lost" ? "Closed as lost" : lead.stage === "call_booked" ? "Call booked" : "They replied"}</p>
                  <p className="text-sm text-ink2">No more reminders for this lead.</p>
                </div>
                {lead.buttons.map((b) => (
                  <Button key={b.action} variant="secondary" loading={busy === `act:${b.action}`} onClick={() => act(b)}>
                    {b.label}
                  </Button>
                ))}
              </div>
            ) : (
              <>
                <div className="mb-3 flex items-center justify-between gap-3">
                  <div>
                    <p className="text-2xs font-semibold uppercase tracking-wider text-ink3">Next step</p>
                    <p className="text-[15px] font-semibold text-ink">{lead.next_action_label}</p>
                  </div>
                  {lead.next_action_at && lead.next_action !== "start_outreach" && <span className={cn("text-sm font-medium", dueTone(lead.next_action_at, lead.next_action))}>{relativeDay(lead.next_action_at)}</span>}
                </div>
                <div className="space-y-2.5">
                  {lead.drafts.map((d) => (
                    <DraftEditor key={d.key} title={d.title} note={d.note} subject={d.subject} body={d.body} onSave={(f, v) => saveDraft(d.key, f, v)} />
                  ))}
                  {lead.next_action === "check_acceptance" && <p className="text-sm text-ink2">Open LinkedIn and see if {name.split(" ")[0]} accepted your request.</p>}
                  {lead.next_action === "close_out" && <p className="text-sm text-ink2">You sent every planned follow-up with no reply. Close this lead, or wait a little longer.</p>}
                </div>
                <div className="mt-3.5 flex flex-wrap items-center gap-2">
                  {canSendOnLinkedIn(lead) && !opened && <SendOnLinkedIn lead={lead} />}
                  {(canSendOnLinkedIn(lead) ? withSendOnLinkedIn(lead.buttons, opened) : lead.buttons).map((b) => (
                    <Button key={b.action + (b.days ?? "")} variant={b.tone === "primary" ? "primary" : b.tone === "danger" ? "danger" : "secondary"} loading={busy === `act:${b.action}`} onClick={() => act(b)}>
                      {b.label}
                    </Button>
                  ))}
                  {canSendOnLinkedIn(lead) && opened && <SendOnLinkedIn lead={lead} />}
                  <Menu label="More" items={lead.more_actions.map((m) => ({ label: m.label, tone: m.tone === "danger" ? "danger" : "default", onClick: () => act(m) }))} />
                </div>
              </>
            )}
          </section>
        )}

        {a && (
          <>
            <Section title="Why they fit">
              <p className="text-sm font-medium leading-relaxed text-ink">{a.summary}</p>
              {a.why_fit && (
                <div className="mt-2">
                  <ClampText text={a.why_fit} lines={3} className="text-ink2" />
                </div>
              )}
            </Section>

            <ScoreCard key={`${lead.id}-${lead.updated_at}`} lead={lead} />

            {(a.pros.length > 0 || a.cons.length > 0) && (
              <div className="grid gap-3 sm:grid-cols-2">
                <ListBlock title="In your favor" items={a.pros} tone="good" />
                <ListBlock title="Watch out for" items={a.cons} tone="warn" />
              </div>
            )}

            {a.pains.length > 0 && <ListBlock title="Problems they likely have" items={a.pains} />}

            <Section title="How to reach out">
              <ClampText text={a.approach} lines={3} className="text-ink" />
              <Steps lead={lead} />
            </Section>

            <Section title="What to offer" tone="note">
              <p className="text-sm leading-relaxed text-ink">{a.offer || "No specific offer suggested. This lead may not be worth pursuing. Re-run the analysis after adding more detail."}</p>
            </Section>

            <details className="group rounded-xl border border-line bg-surface">
              <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3 text-sm font-semibold text-ink">
                All messages
                <span className="text-xs font-normal text-ink3 group-open:hidden">LinkedIn note, first message, 3 follow-ups</span>
              </summary>
              <div className="space-y-2.5 border-t border-line p-3">
                <DraftEditor title="LinkedIn request note" hint="max 300 characters" body={a.linkedin_invite_note} onSave={(f, v) => saveDraft("invite", f, v)} />
                <DraftEditor title="First message" subject={a.first_message.subject} body={a.first_message.body} onSave={(f, v) => saveDraft("message", f, v)} />
                {a.follow_ups.map((f, i) => (
                  <DraftEditor key={i} title={`Follow-up ${i + 1}`} hint={f.angle} body={f.body} onSave={(field, v) => saveDraft(`follow_up_${i + 1}`, field, v)} />
                ))}
              </div>
            </details>

            {a.evidence.length > 0 && (
              <Section title="What this is based on">
                <ul className="space-y-1.5">
                  {a.evidence.map((e, i) => (
                    <li key={i} className="flex items-start gap-2 text-sm text-ink2">
                      <span className={cn("mt-0.5 shrink-0 rounded px-1.5 py-px text-2xs font-medium", e.source === "inferred" ? "bg-amber-50 text-amber-800" : "bg-sunken text-ink2")}>{SOURCE_LABEL[e.source]}</span>
                      <span>{e.claim}</span>
                    </li>
                  ))}
                </ul>
              </Section>
            )}

            {a.data_gaps.length > 0 && (
              <Section title="What we could not find" tone="note">
                <ul className="list-disc space-y-1 pl-5 text-sm text-ink2">
                  {a.data_gaps.map((g) => (
                    <li key={g}>{g}</li>
                  ))}
                </ul>
              </Section>
            )}
          </>
        )}

        <LinkedInSection data={lead.profile_data} />

        <Section title="Contact details">
          <div className="space-y-2">
            <ContactRow icon={<Mail className="h-4 w-4" />} label="Email" value={lead.email} placeholder="Add an email" onSave={(v) => patch({ email: v })}
              extra={!lead.email && settings?.apollo_configured ? (
                <Button size="sm" loading={busy === "enrich"} onClick={() => run("enrich", () => api.post<LeadDetail>(`/leads/${id}/enrich`), undefined)}>
                  Find with Apollo
                </Button>
              ) : null}
            />
            {lead.enrich_status === "not_found" && !lead.email && <p className="pl-8 text-xs text-ink3">Apollo had no email for this person.</p>}
            <ContactRow label="Phone" value={lead.phone} placeholder="Add a phone number" onSave={(v) => patch({ phone: v })} />
            <ContactRow label="LinkedIn" value={lead.linkedin_url} placeholder="https://linkedin.com/in/…" onSave={(v) => patch({ linkedin_url: v })} />
            <ContactRow label="Website" value={lead.company_website} placeholder="company.com" onSave={(v) => patch({ company_website: v })} />
          </div>
        </Section>

        <Section title="Activity">
          <ol className="space-y-2.5 border-l border-line pl-4">
            {lead.activities.map((act) => (
              <li key={act.id} className="relative text-sm">
                <span className="absolute -left-[21px] top-1.5 h-2 w-2 rounded-full bg-line2 ring-2 ring-surface" aria-hidden />
                <span className="text-ink">{act.note || act.kind}</span>
                <span className="ml-2 text-xs text-ink3">{shortDate(act.created_at)}</span>
              </li>
            ))}
          </ol>
        </Section>
      </div>

      <footer className="flex items-center justify-between gap-2 border-t border-line bg-surface px-5 py-3">
        <Button variant="ghost" size="sm" loading={busy === "reanalyze"} disabled={analyzing} onClick={() => run("reanalyze", () => api.post<LeadDetail>(`/leads/${id}/analyze`), "Analyzing again")}>
          Re-run analysis
        </Button>
        {confirmDelete ? (
          <div className="flex items-center gap-2">
            <span className="text-sm text-ink2">Delete this lead?</span>
            <Button size="sm" variant="ghost" onClick={() => setConfirmDelete(false)}>
              Keep
            </Button>
            <Button
              size="sm"
              variant="danger"
              loading={busy === "delete"}
              onClick={() =>
                run("delete", async () => {
                  await api.del(`/leads/${id}`);
                  onClose();
                }, "Lead deleted")
              }
            >
              Delete
            </Button>
          </div>
        ) : (
          <Button variant="ghost" size="sm" onClick={() => setConfirmDelete(true)} className="text-ink3 hover:text-bad">
            Delete
          </Button>
        )}
      </footer>
      </>
      )}
    </>
  );
}

function Section({ title, tone, children }: { title: string; tone?: "good" | "warn" | "note"; children: ReactNode }) {
  return (
    <Card title={title} tone={tone}>
      {children}
    </Card>
  );
}

function ListBlock({ title, items, tone }: { title: string; items: string[]; tone?: "good" | "warn" }) {
  if (!items.length) return null;
  return (
    <Card title={title} tone={tone}>
      <ul className="space-y-2">
        {items.map((it) => (
          <li key={it} className="flex items-start gap-2.5 text-sm leading-relaxed text-ink">
            <span className={cn("mt-2 h-1.5 w-1.5 shrink-0 rounded-full", tone === "good" ? "bg-emerald-500" : tone === "warn" ? "bg-amber-500" : "bg-line2")} aria-hidden />
            {it}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Steps({ lead }: { lead: LeadDetail }) {
  const emailPath = lead.contact_path === "email_and_linkedin";
  const steps = [
    ...(emailPath ? [{ label: "Send the email", done: !!lead.email_sent_at }] : []),
    { label: "Send the LinkedIn request", done: !!lead.invite_sent_at },
    { label: "They accept", done: !!lead.accepted_at },
    { label: "Send the LinkedIn message", done: !!lead.linkedin_message_sent_at },
    { label: "Follow up", done: lead.followups_sent > 0 },
  ];
  const next = steps.findIndex((s) => !s.done);
  return (
    <ol className="mt-4 space-y-2">
      {steps.map((s, i) => (
        <li key={s.label} className={cn("flex items-center gap-2.5 text-sm", s.done ? "text-ink3 line-through" : i === next ? "font-medium text-ink" : "text-ink3")}>
          <span className={cn("flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-2xs font-semibold", s.done ? "bg-emerald-500 text-white" : i === next ? "bg-ink text-white" : "bg-sunken text-ink3 ring-1 ring-inset ring-line2")}>{i + 1}</span>
          {s.label}
        </li>
      ))}
    </ol>
  );
}

function ContactRow({ icon, label, value, placeholder, onSave, extra }: { icon?: ReactNode; label: string; value: string; placeholder: string; onSave: (v: string) => void; extra?: ReactNode }) {
  const [v, setV] = useState(value);
  const [prev, setPrev] = useState(value);
  if (value !== prev) {
    setPrev(value);
    setV(value);
  }
  return (
    <div className="flex items-center gap-2">
      <span className="flex h-8 w-6 shrink-0 items-center justify-center text-ink3">{icon}</span>
      <Input aria-label={label} value={v} placeholder={placeholder} onChange={(e) => setV(e.target.value)} onBlur={() => v.trim() !== value && onSave(v)} onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()} className="h-8 flex-1 text-sm" />
      {extra}
    </div>
  );
}

function AnalyzingNotice() {
  return (
    <div className="rounded-2xl border border-line bg-surface p-4" role="status">
      <p className="text-sm font-semibold text-ink">Analyzing this lead…</p>
      <p className="mt-0.5 text-sm text-ink2">Reading the profile and their company website, then writing your messages. This usually takes under a minute.</p>
      <div className="mt-3 space-y-2">
        <Skeleton className="h-3 w-5/6" />
        <Skeleton className="h-3 w-4/6" />
        <Skeleton className="h-3 w-3/6" />
      </div>
    </div>
  );
}

function DrawerSkeleton({ onClose }: { onClose: () => void }) {
  return (
    <div className="p-5">
      <div className="flex items-center gap-3">
        <Skeleton className="h-11 w-11 rounded-full" />
        <div className="flex-1 space-y-2">
          <Skeleton className="h-4 w-40" />
          <Skeleton className="h-3 w-56" />
        </div>
        <IconButton label="Close" onClick={onClose}>
          <X className="h-4 w-4" />
        </IconButton>
      </div>
      <Skeleton className="mt-8 h-28 w-full rounded-2xl" />
      <Skeleton className="mt-6 h-4 w-full" />
      <Skeleton className="mt-2 h-4 w-5/6" />
    </div>
  );
}
