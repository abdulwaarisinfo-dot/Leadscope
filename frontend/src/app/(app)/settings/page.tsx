"use client";

import { AccountCard } from "@/components/AccountCard";
import { CheckCircle2, Download, LogOut, Pencil } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { PageHeader } from "@/components/Shell";
import { Button } from "@/components/ui/Button";
import { Banner, Skeleton } from "@/components/ui/Misc";
import { Field, Input, Segmented } from "@/components/ui/Fields";
import { useToast } from "@/components/ui/Toast";
import { api } from "@/lib/api";
import { useProfile, useSettings } from "@/lib/hooks";
import type { Settings } from "@/lib/types";
import { mutate } from "swr";

const DEFAULT_MODEL = { openai: "gpt-4o-mini", anthropic: "claude-sonnet-5-5" } as const;

function Card({ title, desc, children }: { title: string; desc?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl border border-line bg-surface p-5 shadow-card">
      <h2 className="text-[15px] font-semibold text-ink">{title}</h2>
      {desc && <p className="mt-0.5 text-sm text-ink2">{desc}</p>}
      <div className="mt-4 space-y-4">{children}</div>
    </section>
  );
}

export default function SettingsPage() {
  const toast = useToast();
  const { data: s } = useSettings();
  const { data: profile } = useProfile();
  const [provider, setProvider] = useState<"openai" | "anthropic">("openai");
  const [model, setModel] = useState("");
  const [llmKey, setLlmKey] = useState("");
  const [apolloKey, setApolloKey] = useState("");
  const [gaps, setGaps] = useState("3, 5, 7");
  const [invite, setInvite] = useState("7");
  const [closeout, setCloseout] = useState("7");
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testMsg, setTestMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    if (!s) return;
    setProvider(s.llm_provider === "anthropic" ? "anthropic" : "openai");
    setModel(s.llm_model);
    setGaps(s.followup_gaps.join(", "));
    setInvite(String(s.invite_check_days));
    setCloseout(String(s.closeout_days));
  }, [s]);

  const parsedGaps = gaps.split(/[,\s]+/).filter(Boolean).map(Number);
  const gapsValid = parsedGaps.length > 0 && parsedGaps.length <= 6 && parsedGaps.every((n) => Number.isInteger(n) && n >= 1 && n <= 60);
  const inviteN = Number(invite);
  const closeN = Number(closeout);
  const valid = gapsValid && inviteN >= 1 && inviteN <= 60 && closeN >= 1 && closeN <= 60;

  const save = async () => {
    if (!valid) return;
    setSaving(true);
    try {
      const body: Record<string, unknown> = {
        llm_provider: provider,
        llm_model: model.trim() || DEFAULT_MODEL[provider],
        followup_gaps: parsedGaps,
        invite_check_days: inviteN,
        closeout_days: closeN,
      };
      if (llmKey.trim()) body.llm_api_key = llmKey.trim();
      if (apolloKey.trim()) body.apollo_api_key = apolloKey.trim();
      const next = await api.put<Settings>("/settings", body);
      await mutate("/settings", next, false);
      await mutate((k) => typeof k === "string" && k.startsWith("/leads"));
      await mutate((k) => typeof k === "string" && k.startsWith("/queue"));
      setLlmKey("");
      setApolloKey("");
      toast.success("Settings saved");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not save.");
    } finally {
      setSaving(false);
    }
  };

  const test = async () => {
    setTesting(true);
    setTestMsg(null);
    try {
      if (llmKey.trim() || provider !== s?.llm_provider) await save();
      const r = await api.post<{ ok: boolean; model: string }>("/settings/test-llm");
      setTestMsg({ ok: r.ok, text: `Connected. Using ${r.model}.` });
    } catch (e) {
      setTestMsg({ ok: false, text: e instanceof Error ? e.message : "Test failed." });
    } finally {
      setTesting(false);
    }
  };

  const signOut = async () => {
    await api.post("/auth/logout").catch(() => null);
    window.location.href = "/login";
  };

  return (
    <>
      <PageHeader title="Settings" subtitle="Keys, timing, and your business profile." actions={<Button variant="primary" loading={saving} disabled={!valid || !s} onClick={save}>Save changes</Button>} />
      <div className="max-w-2xl space-y-5 px-5 pb-12 md:px-8">
        {!s ? (
          <Skeleton className="h-64 w-full rounded-2xl" />
        ) : (
          <>
            {s.demo_mode && <Banner tone="warn">Demo mode: no AI key yet, so analysis uses simple templates. Add a key below for real research.</Banner>}

            <Card title="AI" desc={s.llm_configured && !s.llm_key_hint ? "Already on, nothing to add. Reads each profile and your business, then writes the plan and messages. You can add your own key to use it instead." : "Reads each profile and your business, then writes the plan and messages. Your key is stored encrypted on your server."}>
              <Field label="Provider">
                <Segmented value={provider} onChange={(v) => { setProvider(v); setModel(""); }} options={[{ value: "openai", label: "OpenAI" }, { value: "anthropic", label: "Anthropic" }]} />
              </Field>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="API key" hint={s.llm_key_hint ? `Saved (${s.llm_key_hint}). Leave blank to keep it.` : "Optional. Paste your own key to use it instead. It never leaves your server except to call the provider."}>
                  <Input type="password" autoComplete="off" value={llmKey} onChange={(e) => setLlmKey(e.target.value)} placeholder={s.llm_key_hint ? "••••••••••••" : provider === "openai" ? "sk-…" : "sk-ant-…"} />
                </Field>
                <Field label="Model" hint="Leave blank for the default.">
                  <Input value={model} onChange={(e) => setModel(e.target.value)} placeholder={DEFAULT_MODEL[provider]} />
                </Field>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <Button onClick={test} loading={testing}>Test connection</Button>
                {testMsg && (
                  <span role="status" className={`inline-flex items-center gap-1.5 text-sm ${testMsg.ok ? "text-emerald-700" : "text-bad"}`}>
                    {testMsg.ok && <CheckCircle2 className="h-4 w-4" aria-hidden />} {testMsg.text}
                  </span>
                )}
              </div>
            </Card>

            <Card title="Today's use" desc="What the server pays for on your account. It starts again from zero each day (UTC).">
              <p className="text-sm text-ink" data-testid="usage-line">
                Today: {s.linkedin_reads_used}{s.linkedin_reads_limit !== null ? ` of ${s.linkedin_reads_limit}` : ""} profile reads, {s.ai_actions_used}{s.ai_actions_limit !== null ? ` of ${s.ai_actions_limit}` : ""} AI actions
              </p>
            </Card>

            <Card title="Apollo" desc="Finds work emails from a LinkedIn URL. Optional. Each match uses an Apollo credit.">
              <Field label="API key" hint={s.apollo_configured ? `Saved (${s.apollo_key_hint}). Leave blank to keep it.` : "Apollo, then Settings, then API keys."}>
                <Input type="password" autoComplete="off" value={apolloKey} onChange={(e) => setApolloKey(e.target.value)} placeholder={s.apollo_configured ? "••••••••••••" : "Paste key"} />
              </Field>
            </Card>

            <Card title="Follow-up timing" desc="How many days to wait before the tool puts a lead back in your Today list.">
              <Field label="Follow-up gaps (days)" hint="After each message. 3, 5, 7 means follow up after 3 days, then 5, then 7." error={gapsValid ? undefined : "Use 1 to 6 whole numbers between 1 and 60, separated by commas."}>
                <Input value={gaps} onChange={(e) => setGaps(e.target.value)} inputMode="numeric" />
              </Field>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Check invite after (days)" hint="Reminder to see if they accepted.">
                  <Input type="number" min={1} max={60} value={invite} onChange={(e) => setInvite(e.target.value)} />
                </Field>
                <Field label="Close out after (days)" hint="No reply after the last follow-up.">
                  <Input type="number" min={1} max={60} value={closeout} onChange={(e) => setCloseout(e.target.value)} />
                </Field>
              </div>
            </Card>

            <Card title="Your business" desc={profile?.business_name ? `${profile.business_name}. Every analysis is written from this profile.` : "Every analysis is written from this profile."}>
              <Link href="/onboarding">
                <Button icon={<Pencil className="h-4 w-4" />}>Edit business and ideal customer</Button>
              </Link>
            </Card>

            <Card title="Your data">
              <div className="flex flex-wrap gap-2">
                <a href="/api/leads/export.csv" download className="inline-flex h-9 items-center gap-2 rounded-lg border border-line2 bg-surface px-3.5 text-sm font-medium text-ink transition hover:bg-sunken">
                  <Download className="h-4 w-4" aria-hidden /> Export all leads (CSV)
                </a>
                {s.auth_required && (
                  <Button variant="ghost" icon={<LogOut className="h-4 w-4" />} onClick={signOut}>
                    Sign out
                  </Button>
                )}
              </div>
            </Card>

            <AccountCard />
          </>
        )}
      </div>
    </>
  );
}
