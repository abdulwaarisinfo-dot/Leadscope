"use client";

import { AlertTriangle, ArrowLeft, ArrowRight, Briefcase, Check, Globe, Linkedin, Loader2, Sparkles } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { mutate } from "swr";
import { useAuthGate, useAuthStatus } from "@/components/AuthGate";
import { PillPicker } from "@/components/onboarding/PillPicker";
import { Logo } from "@/components/Shell";
import { Button } from "@/components/ui/Button";
import { Field, Input, Segmented, Textarea } from "@/components/ui/Fields";
import { Banner, Spinner } from "@/components/ui/Misc";
import { useToast } from "@/components/ui/Toast";
import { api } from "@/lib/api";
import { cn } from "@/lib/format";
import { useProfile, useSettings } from "@/lib/hooks";
import { DISQUALIFIERS, INDUSTRIES, OFFERS, PAINS, REGIONS, ROLES, SERVICES, SIZES, TITLES, TONES, mergeSuggestions } from "@/lib/suggestions";
import type { Profile, ProfileAnalysis, Suggestions } from "@/lib/types";

const EMPTY: Profile = {
  business_name: "",
  website_url: "",
  sender_name: "",
  what_we_do: "",
  services: [],
  offer_notes: "",
  tone: "Direct, warm, short. No hype.",
  icp: { industries: [], roles: [], company_size: "", regions: [], pains: [], disqualifiers: [] },
  onboarded: false,
  outreach_template: "",
  sender_title: "",
  whatsapp: "",
  booking_url: "",
  video_url: "",
  postal_address: "",
  pricing_notes: "",
  playbook_notes: "",
};
const NO_SUGGESTIONS: Suggestions = { services: [], industries: [], roles: [], regions: [], pains: [], disqualifiers: [] };

const EXAMPLE_TEMPLATE = `Hi [First name],

I'm [your name], [your title] at [your business]. I help [type of company] with [the one problem you solve].

I'm writing to you because [one specific thing you noticed about their business]. [One sentence on what you could do for them, with a concrete result.]

I'd like to [your offer, for example: show you a 10 minute demo / run a free audit]. If you're open to it, reply "yes" or book a time here: [booking link]

Thanks,
[your name]
[your title]
WhatsApp: [your number with country code]

If this isn't relevant, reply "no thanks" and I won't write again.`;

const KEEP_MINE: (keyof Profile)[] = ["outreach_template", "pricing_notes", "playbook_notes", "booking_url", "whatsapp", "video_url", "postal_address", "sender_title", "sender_name"];

type StepKey = "sources" | "business" | "customers" | "voice" | "playbook" | "ai";
const STEPS: { key: StepKey; label: string }[] = [
  { key: "sources", label: "Your links" },
  { key: "business", label: "Your business" },
  { key: "customers", label: "Your customers" },
  { key: "voice", label: "Your voice" },
  { key: "playbook", label: "Your playbook" },
  { key: "ai", label: "Turn on AI" },
];

export default function OnboardingPage() {
  const ready = useAuthGate();
  const router = useRouter();
  const toast = useToast();
  const { data: loaded } = useProfile();
  const { data: auth } = useAuthStatus();
  const { data: settings } = useSettings();
  const [p, setP] = useState<Profile>(EMPTY);
  const [editing, setEditing] = useState(false);
  const [i, setI] = useState(0);
  const [saving, setSaving] = useState(false);
  const [sug, setSug] = useState<Suggestions>(NO_SUGGESTIONS);
  const [hot, setHot] = useState<Suggestions>(NO_SUGGESTIONS);
  const init = useRef(false);
  const top = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!loaded || init.current) return;
    init.current = true;
    setP({ ...EMPTY, ...loaded, sender_name: loaded.sender_name || auth?.user?.name || "" });
    setEditing(loaded.onboarded);
    setI(loaded.onboarded || loaded.business_name ? 1 : 0);
  }, [loaded, auth]);

  const steps = useMemo(() => (editing ? STEPS.filter((s) => s.key !== "ai") : STEPS), [editing]);
  const step = steps[Math.min(i, steps.length - 1)];
  const set = <K extends keyof Profile>(k: K, v: Profile[K]) => setP((x) => ({ ...x, [k]: v }));
  const setIcp = <K extends keyof Profile["icp"]>(k: K, v: Profile["icp"][K]) => setP((x) => ({ ...x, icp: { ...x.icp, [k]: v } }));

  useEffect(() => {
    top.current?.scrollIntoView({ block: "start" });
  }, [i]);

  if (!ready || !loaded) {
    return (
      <div className="flex h-screen items-center justify-center">
        <Spinner className="h-5 w-5" />
      </div>
    );
  }

  const persist = async (finish: boolean) => {
    setSaving(true);
    try {
      await api.put("/profile", { ...p, onboarded: editing || finish });
      await mutate("/profile");
      return true;
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not save. Try again.");
      return false;
    } finally {
      setSaving(false);
    }
  };

  const valid: Record<StepKey, boolean> = {
    sources: true,
    business: p.business_name.trim().length > 0,
    customers: p.icp.industries.length + p.icp.roles.length > 0,
    voice: p.sender_name.trim().length > 0,
    playbook: true,
    ai: true,
  };
  const why: Partial<Record<StepKey, string>> = {
    business: "Add your business name to continue.",
    customers: "Pick at least one industry or role to continue.",
    voice: "Add the name you sign messages with.",
  };

  const last = i === steps.length - 1;
  const next = async () => {
    if (!valid[step.key]) return;
    if (last) {
      if (await persist(true)) {
        if (editing) toast.success("Saved.");
        router.replace(editing ? "/settings" : "/today");
      }
      return;
    }
    if (step.key !== "sources" && !(await persist(false))) return;
    setI(i + 1);
  };
  const back = () => setI(Math.max(0, i - 1));

  const applyAnalysis = (r: ProfileAnalysis) => {
    setSug(r.suggestions);
    setHot(r.suggestions);
    setP((cur) => {
      const merged: Profile = { ...cur };
      for (const key of Object.keys(r.profile) as (keyof Profile)[]) {
        if (key === "onboarded") continue;
        const incoming = r.profile[key];
        if (KEEP_MINE.includes(key) && cur[key]) continue;
        if (key === "icp") {
          const a = r.profile.icp;
          merged.icp = {
            industries: a.industries.length ? a.industries : cur.icp.industries,
            roles: a.roles.length ? a.roles : cur.icp.roles,
            company_size: a.company_size || cur.icp.company_size,
            regions: a.regions.length ? a.regions : cur.icp.regions,
            pains: a.pains.length ? a.pains : cur.icp.pains,
            disqualifiers: a.disqualifiers.length ? a.disqualifiers : cur.icp.disqualifiers,
          };
        } else if (Array.isArray(incoming) ? incoming.length : incoming) {
          (merged as unknown as Record<string, unknown>)[key] = incoming;
        }
      }
      return merged;
    });
  };

  return (
    <div className="min-h-screen bg-bg">
      <div ref={top} />
      <header className="mx-auto flex max-w-[680px] items-center justify-between px-5 pb-2 pt-6">
        <Logo />
        <span className="text-xs text-ink3">{editing ? "Edit your business" : `Step ${i + 1} of ${steps.length}`}</span>
      </header>

      <nav aria-label="Progress" className="mx-auto max-w-[680px] px-5 pt-3">
        <ol className="flex gap-1.5">
          {steps.map((s, idx) => (
            <li key={s.key} className="flex-1">
              <button
                type="button"
                disabled={!editing && idx > i}
                onClick={() => (editing || idx < i) && setI(idx)}
                aria-current={idx === i ? "step" : undefined}
                aria-label={`${s.label}${idx < i ? " (done)" : ""}`}
                className="group block w-full py-1.5 disabled:cursor-default"
              >
                <span className={cn("block h-1 rounded-full transition-colors", idx <= i ? "bg-ink" : "bg-line2")} />
                <span className={cn("mt-1.5 hidden text-2xs font-medium sm:block", idx === i ? "text-ink" : "text-ink3")}>{s.label}</span>
              </button>
            </li>
          ))}
        </ol>
      </nav>

      <main key={step.key} className="mx-auto max-w-[680px] animate-rise px-5 pb-32 pt-8">
        {step.key === "sources" && <SourcesStep p={p} editing={editing} onAnalysis={applyAnalysis} onSkip={() => setI(1)} onContinue={() => setI(1)} setWebsite={(v) => set("website_url", v)} />}
        {step.key === "business" && <BusinessStep p={p} set={set} sug={sug} hot={hot} />}
        {step.key === "customers" && <CustomersStep p={p} setIcp={setIcp} sug={sug} hot={hot} />}
        {step.key === "voice" && <VoiceStep p={p} set={set} />}
        {step.key === "playbook" && <PlaybookStep p={p} set={set} />}
        {step.key === "ai" && <AiStep configured={!!settings?.llm_configured} usingServerKey={!!settings?.uses_server_key} creditsLeft={settings?.credits_left ?? null} provider={settings?.llm_provider ?? ""} />}
      </main>

      {step.key !== "sources" && (
        <footer className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-bg/90 backdrop-blur">
          <div className="mx-auto flex max-w-[680px] items-center gap-3 px-5 py-3.5">
            <Button variant="ghost" onClick={back} icon={<ArrowLeft className="h-4 w-4" />} className={cn(i === 0 && "invisible")}>
              Back
            </Button>
            <div className="min-w-0 flex-1">
              <p className="hidden truncate text-xs text-ink3 sm:block" aria-live="polite">
                {!valid[step.key] ? why[step.key] : ""}
              </p>
            </div>
            {step.key === "playbook" && !last && (
              <Button variant="ghost" onClick={() => setI(i + 1)}>
                Skip for now
              </Button>
            )}
            {step.key === "ai" && !settings?.llm_configured && (
              <Button variant="ghost" onClick={next} loading={saving}>
                Use demo mode
              </Button>
            )}
            <Button variant="primary" onClick={next} loading={saving} disabled={!valid[step.key]} className="h-10 px-5">
              {last ? (editing ? "Save changes" : "Finish") : "Continue"}
              {!last && <ArrowRight className="h-4 w-4" aria-hidden />}
            </Button>
          </div>
        </footer>
      )}
    </div>
  );
}

function Heading({ title, sub }: { title: string; sub: ReactNode }) {
  return (
    <div className="mb-8">
      <h1 className="text-[28px] font-semibold leading-tight tracking-tight text-ink">{title}</h1>
      <p className="mt-2 max-w-xl text-[15px] leading-relaxed text-ink2">{sub}</p>
    </div>
  );
}

// ---------- 1. Links ----------

const PROGRESS_LINES = ["Reading your pages", "Working out what you sell", "Finding who buys it", "Preparing suggestions"];

function SourcesStep({ p, editing, onAnalysis, onSkip, onContinue, setWebsite }: { p: Profile; editing: boolean; onAnalysis: (r: ProfileAnalysis) => void; onSkip: () => void; onContinue: () => void; setWebsite: (v: string) => void }) {
  const [site, setSite] = useState(p.website_url);
  const [linkedin, setLinkedin] = useState("");
  const [upwork, setUpwork] = useState("");
  const [about, setAbout] = useState("");
  const [phase, setPhase] = useState<"input" | "working" | "result">("input");
  const [line, setLine] = useState(0);
  const [error, setError] = useState("");
  const [result, setResult] = useState<ProfileAnalysis | null>(null);
  const [showAbout, setShowAbout] = useState(false);
  const any = [site, linkedin, upwork, about].some((x) => x.trim());

  useEffect(() => {
    if (phase !== "working") return;
    setLine(0);
    const t = setInterval(() => setLine((l) => Math.min(l + 1, PROGRESS_LINES.length - 1)), 2200);
    return () => clearInterval(t);
  }, [phase]);

  const run = async () => {
    setPhase("working");
    setError("");
    try {
      const r = await api.post<ProfileAnalysis>("/profile/analyze", { website_url: site, linkedin_url: linkedin, upwork_url: upwork, description: about });
      setResult(r);
      onAnalysis(r);
      if (r.profile.website_url) setWebsite(r.profile.website_url);
      if (r.notes.some((n) => /paste/i.test(n))) setShowAbout(true);
      setPhase("result");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not read your links.");
      if (/paste/i.test(String(e instanceof Error ? e.message : ""))) setShowAbout(true);
      setPhase("input");
    }
  };

  if (phase === "working") {
    return (
      <div className="pt-6">
        <Heading title="Reading your profile…" sub="This takes about 10 seconds." />
        <ul className="space-y-3.5 rounded-2xl border border-line bg-surface p-6 shadow-card" role="status">
          {PROGRESS_LINES.map((l, idx) => (
            <li key={l} className={cn("flex items-center gap-3 text-[15px] transition-opacity", idx > line ? "opacity-35" : "opacity-100")}>
              {idx < line ? <Check className="h-[18px] w-[18px] text-good" aria-hidden /> : idx === line ? <Loader2 className="h-[18px] w-[18px] animate-spin text-ink2" aria-hidden /> : <span className="h-[18px] w-[18px] rounded-full border border-line2" aria-hidden />}
              {l}
            </li>
          ))}
        </ul>
      </div>
    );
  }

  if (phase === "result" && result) {
    const pr = result.profile;
    return (
      <div>
        <Heading title={result.read.length ? "Here is what we found" : "We could not read your links"} sub={result.read.length ? "Check the next steps and change anything that is off. You are always in control." : "No problem. Add a short description below, or fill the next steps in yourself."} />
        <div className="space-y-4">
          <ul className="space-y-2 rounded-2xl border border-line bg-surface p-5 shadow-card">
            {result.read.map((r) => (
              <li key={r} className="flex items-center gap-2.5 text-[15px] text-ink">
                <Check className="h-[18px] w-[18px] text-good" aria-hidden /> Read: {r}
              </li>
            ))}
            {result.notes.map((n) => (
              <li key={n} className="flex items-start gap-2.5 text-sm text-ink2">
                <AlertTriangle className="mt-0.5 h-[18px] w-[18px] shrink-0 text-amber-600" aria-hidden /> {n}
              </li>
            ))}
          </ul>
          {!result.demo && (pr.business_name || pr.services.length > 0) && (
            <div className="rounded-2xl border border-line bg-surface p-5 shadow-card">
              <p className="flex items-center gap-1.5 text-2xs font-semibold uppercase tracking-wider text-accent">
                <Sparkles className="h-3.5 w-3.5" aria-hidden /> What we understood
              </p>
              <p className="mt-2 text-lg font-semibold text-ink">{pr.business_name || "Your business"}</p>
              {pr.what_we_do && <p className="mt-1 text-sm leading-relaxed text-ink2">{pr.what_we_do}</p>}
              {pr.services.length > 0 && (
                <p className="mt-3 flex flex-wrap gap-1.5">
                  {pr.services.map((s) => (
                    <span key={s} className="rounded-full bg-sunken px-2.5 py-1 text-xs font-medium text-ink2">
                      {s}
                    </span>
                  ))}
                </p>
              )}
            </div>
          )}
          {result.demo && <Banner tone="warn">AI is not connected yet, so we could not fill your profile automatically. You can still fill each step by hand, and connect AI in the last step.</Banner>}
          {showAbout && (
            <Field label="Paste your About section or bio" hint="Open your LinkedIn or Upwork profile, copy the About text, paste it here, then try again.">
              <Textarea autoGrow minRows={4} value={about} onChange={(e) => setAbout(e.target.value)} />
            </Field>
          )}
        </div>
        <div className="mt-7 flex flex-wrap items-center gap-3">
          <Button variant="primary" className="h-10 px-5" onClick={onContinue} icon={<ArrowRight className="h-4 w-4" />}>
            Looks right, continue
          </Button>
          <Button onClick={() => (showAbout && about.trim() ? run() : setPhase("input"))}>{showAbout && about.trim() ? "Try again with my text" : "Add more details"}</Button>
        </div>
      </div>
    );
  }

  return (
    <div>
      <Heading title={editing ? "Refill from your links" : "Let’s set up your business"} sub="Add any links you have. We read them and fill in everything for you, so you type almost nothing. Nothing is posted anywhere." />
      <div className="space-y-3">
        <SourceRow icon={<Globe className="h-[18px] w-[18px]" />} label="Website" placeholder="yourcompany.com" value={site} onChange={setSite} />
        <SourceRow icon={<Linkedin className="h-[18px] w-[18px]" />} label="LinkedIn profile" placeholder="linkedin.com/in/yourname" value={linkedin} onChange={setLinkedin} />
        <SourceRow icon={<Briefcase className="h-[18px] w-[18px]" />} label="Upwork profile" placeholder="upwork.com/freelancers/~…" value={upwork} onChange={setUpwork} />
      </div>
      <p className="mt-3 text-xs leading-relaxed text-ink3">LinkedIn and Upwork do not allow tools to read their pages. If a link cannot be read, you can paste your About text instead. It works just as well.</p>

      {showAbout ? (
        <Field label="Or paste a bio or About section" className="mt-5">
          <Textarea autoGrow minRows={4} value={about} onChange={(e) => setAbout(e.target.value)} placeholder="For example: I run a small studio that builds AI assistants for clinics in Pakistan…" />
        </Field>
      ) : (
        <button type="button" onClick={() => setShowAbout(true)} className="mt-4 text-sm font-medium text-ink2 underline underline-offset-2 hover:text-ink">
          Nothing to link? Describe your business in a few lines instead
        </button>
      )}

      {error && <div className="mt-4"><Banner tone="error">{error}</Banner></div>}

      <div className="mt-8 flex flex-wrap items-center gap-3">
        <Button variant="primary" className="h-10 px-5" disabled={!any} onClick={run} icon={<Sparkles className="h-4 w-4" />}>
          Build my profile
        </Button>
        <Button variant="ghost" onClick={onSkip}>
          {editing ? "Cancel" : "I’ll fill it in myself"}
        </Button>
      </div>
    </div>
  );
}

function SourceRow({ icon, label, placeholder, value, onChange }: { icon: ReactNode; label: string; placeholder: string; value: string; onChange: (v: string) => void }) {
  return (
    <label className="flex items-center gap-3 rounded-xl border border-line2 bg-surface px-3.5 py-2.5 shadow-card transition focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/20">
      <span className="text-ink3" aria-hidden>
        {icon}
      </span>
      <span className="w-[7.5rem] shrink-0 text-sm font-medium text-ink">{label}</span>
      <input value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} inputMode="url" autoCapitalize="off" autoCorrect="off" spellCheck={false} aria-label={label} className="h-7 min-w-0 flex-1 bg-transparent text-base text-ink placeholder:text-ink3 focus:outline-none" />
    </label>
  );
}

// ---------- 2. Business ----------

type SetFn = <K extends keyof Profile>(k: K, v: Profile[K]) => void;

function BusinessStep({ p, set, sug, hot }: { p: Profile; set: SetFn; sug: Suggestions; hot: Suggestions }) {
  const addOffer = (o: string) => set("offer_notes", p.offer_notes.trim() ? `${p.offer_notes.trim().replace(/\.$/, "")}. ${o}.` : o);
  return (
    <div>
      <Heading title="What do you do?" sub="This is how the AI explains you to prospects. Keep it plain and specific." />
      <div className="space-y-7">
        <Field label="Business name">
          <Input value={p.business_name} onChange={(e) => set("business_name", e.target.value)} placeholder="Acme Studio" autoComplete="organization" />
        </Field>
        <Field label="In one or two sentences, what do you do and for whom?" hint="For example: We build AI receptionists for clinics so they never miss a patient call.">
          <Textarea autoGrow minRows={3} value={p.what_we_do} onChange={(e) => set("what_we_do", e.target.value)} />
        </Field>
        <PillPicker label="What do you offer?" hint="Pick all that apply, or add your own." value={p.services} onChange={(v) => set("services", v)} suggestions={mergeSuggestions(sug.services, SERVICES, p.services)} highlight={hot.services} field="services" />
        <div className="space-y-2.5">
          <Field label="What would you offer a new prospect first?" hint="A small, low-risk first step gets more replies than a full pitch.">
            <Textarea autoGrow minRows={2} value={p.offer_notes} onChange={(e) => set("offer_notes", e.target.value)} placeholder="For example: a free 2-week pilot" />
          </Field>
          <div className="flex flex-wrap gap-1.5">
            {OFFERS.map((o) => (
              <button key={o} type="button" onClick={() => addOffer(o)} className="h-8 rounded-full border border-line2 bg-surface px-3 text-sm text-ink2 transition hover:border-ink/30 hover:text-ink">
                + {o}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

// ---------- 3. Customers ----------

function CustomersStep({ p, setIcp, sug, hot }: { p: Profile; setIcp: <K extends keyof Profile["icp"]>(k: K, v: Profile["icp"][K]) => void; sug: Suggestions; hot: Suggestions }) {
  const [more, setMore] = useState(p.icp.disqualifiers.length > 0);
  const icp = p.icp;
  return (
    <div>
      <Heading title="Who do you want to reach?" sub="The AI scores every lead against this. The clearer it is, the better the scores. Pick a few; you can change them any time." />
      <div className="space-y-8">
        <PillPicker label="Industries" value={icp.industries} onChange={(v) => setIcp("industries", v)} suggestions={mergeSuggestions(sug.industries, INDUSTRIES, icp.industries)} highlight={hot.industries} field="industries" />
        <PillPicker label="Who buys? (job titles)" value={icp.roles} onChange={(v) => setIcp("roles", v)} suggestions={mergeSuggestions(sug.roles, ROLES, icp.roles)} highlight={hot.roles} field="roles" />
        <PillPicker label="Company size" hint="People who work there." single value={icp.company_size ? [icp.company_size] : []} onChange={(v) => setIcp("company_size", v[0] ?? "")} suggestions={SIZES} placeholder="Or type your own, for example 5 to 40" />
        <PillPicker label="Where are they?" value={icp.regions} onChange={(v) => setIcp("regions", v)} suggestions={mergeSuggestions(sug.regions, REGIONS, icp.regions)} highlight={hot.regions} field="regions" />
        <PillPicker label="What problems do they have that you solve?" hint="These become the angle of every message." value={icp.pains} onChange={(v) => setIcp("pains", v)} suggestions={mergeSuggestions(sug.pains, PAINS, icp.pains)} highlight={hot.pains} field="pains" />
        {more ? (
          <PillPicker label="Who is NOT a good fit?" hint="Leads matching these are scored low, so you do not waste time." value={icp.disqualifiers} onChange={(v) => setIcp("disqualifiers", v)} suggestions={mergeSuggestions(sug.disqualifiers, DISQUALIFIERS, icp.disqualifiers)} highlight={hot.disqualifiers} field="disqualifiers" />
        ) : (
          <button type="button" onClick={() => setMore(true)} className="text-sm font-medium text-ink2 underline underline-offset-2 hover:text-ink">
            Add who is not a good fit (recommended)
          </button>
        )}
      </div>
    </div>
  );
}

// ---------- 4. Voice ----------

function VoiceStep({ p, set }: { p: Profile; set: SetFn }) {
  return (
    <div>
      <Heading title="How should messages sound?" sub="Messages are written in your voice and signed with the name below." />
      <div className="space-y-7">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Your name">
            <Input value={p.sender_name} onChange={(e) => set("sender_name", e.target.value)} autoComplete="name" />
          </Field>
          <Field label="Booking link (optional)" hint="Where prospects can book a call.">
            <Input value={p.booking_url} onChange={(e) => set("booking_url", e.target.value)} placeholder="https://cal.com/you" inputMode="url" />
          </Field>
        </div>
        <PillPicker label="Your title" single value={p.sender_title ? [p.sender_title] : []} onChange={(v) => set("sender_title", v[0] ?? "")} suggestions={TITLES} placeholder="Or type your own" />
        <PillPicker label="Tone" single value={p.tone ? [p.tone] : []} onChange={(v) => set("tone", v[0] ?? "")} suggestions={TONES} placeholder="Or describe your own tone" />
        <Field label="WhatsApp number (optional)" hint="With country code. Added to messages when you want it.">
          <Input value={p.whatsapp} onChange={(e) => set("whatsapp", e.target.value)} placeholder="+92 …" inputMode="tel" />
        </Field>
      </div>
    </div>
  );
}

// ---------- 5. Playbook ----------

function PlaybookStep({ p, set }: { p: Profile; set: SetFn }) {
  return (
    <div>
      <Heading title="Your playbook" sub="Optional, and the biggest upgrade to message quality. If you already have a message that works, the AI follows it. You can come back to this later." />
      <div className="space-y-7">
        <div className="space-y-2">
          <Field label="Your first-message template" hint="Use [brackets] for parts that change, like [First name]. The AI keeps your structure and fills in the rest.">
            <Textarea autoGrow minRows={8} value={p.outreach_template} onChange={(e) => set("outreach_template", e.target.value)} />
          </Field>
          {!p.outreach_template.trim() && (
            <Button size="sm" onClick={() => set("outreach_template", EXAMPLE_TEMPLATE)}>
              Start from an example
            </Button>
          )}
        </div>
        <Field label="Pricing and rules" hint="The AI quotes prices only from here. For example: pilot is free for 2 weeks; after that from $300 a month; never give discounts in the first message.">
          <Textarea autoGrow minRows={4} value={p.pricing_notes} onChange={(e) => set("pricing_notes", e.target.value)} />
        </Field>
        <Field label="Your own sales lessons" hint="What you have learned about your buyers. It overrides the built-in sales rules. For example: clinic owners answer on WhatsApp; ask for the owner, not the receptionist.">
          <Textarea autoGrow minRows={4} value={p.playbook_notes} onChange={(e) => set("playbook_notes", e.target.value)} />
        </Field>
      </div>
    </div>
  );
}

// ---------- 6. AI ----------

function AiStep({ configured, usingServerKey, creditsLeft, provider }: { configured: boolean; usingServerKey: boolean; creditsLeft: number | null; provider: string }) {
  const toast = useToast();
  const [prov, setProv] = useState<"openai" | "anthropic">("openai");
  const [key, setKey] = useState("");
  const [apollo, setApollo] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const save = async () => {
    setBusy(true);
    setError("");
    try {
      if (key.trim()) {
        await api.put("/settings", { llm_provider: prov, llm_api_key: key.trim() });
        await api.post("/settings/test-llm");
      }
      if (apollo.trim()) await api.put("/settings", { apollo_api_key: apollo.trim() });
      setKey("");
      setApollo("");
      await mutate("/settings");
      toast.success("Saved.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save.");
      await mutate("/settings");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <Heading title="Turn on the AI" sub="The AI reads each lead, scores it and writes the messages. Without it the tool runs in a demo mode that only shows the layout." />
      {configured ? (
        <div className="mb-6 flex items-start gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 p-5">
          <Check className="mt-0.5 h-5 w-5 text-good" aria-hidden />
          <div>
            <p className="font-medium text-ink">AI is on{provider ? ` (${provider})` : ""}.</p>
            <p className="mt-0.5 text-sm text-ink2">{usingServerKey && creditsLeft !== null ? `You have ${creditsLeft} free AI actions. Add your own key below to keep going after that.` : "You are ready to add your first lead."}</p>
          </div>
        </div>
      ) : (
        <div className="mb-6">
          <Banner tone="warn">AI is not connected. Add a key below, or skip and use demo mode.</Banner>
        </div>
      )}
      <div className="space-y-5 rounded-2xl border border-line bg-surface p-5 shadow-card">
        {configured && <p className="text-sm font-medium text-ink">Use your own key (optional)</p>}
        <Field label="AI provider">
          <Segmented value={prov} onChange={setProv} options={[{ value: "openai", label: "OpenAI" }, { value: "anthropic", label: "Anthropic (Claude)" }]} />
        </Field>
        <Field label={`${prov === "openai" ? "OpenAI" : "Anthropic"} API key`} hint="Stored encrypted. Used only for your own account. A stronger model gives noticeably better scores and replies.">
          <Input type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} placeholder={prov === "openai" ? "sk-…" : "sk-ant-…"} />
        </Field>
        <Field label="Apollo API key (optional)" hint="Lets you add a lead from just a LinkedIn link and finds work emails.">
          <Input type="password" autoComplete="off" value={apollo} onChange={(e) => setApollo(e.target.value)} />
        </Field>
        {error && <Banner tone="error">{error}</Banner>}
        <Button onClick={save} loading={busy} disabled={!key.trim() && !apollo.trim()}>
          Save and test
        </Button>
      </div>
    </div>
  );
}
