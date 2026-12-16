"use client";

import { ArrowRight, Check, Globe, Sparkles } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuthGate } from "@/components/AuthGate";
import { Logo } from "@/components/Shell";
import { Button } from "@/components/ui/Button";
import { ChipInput, Field, Input, LinesInput, Segmented, Textarea } from "@/components/ui/Fields";
import { Banner, Spinner } from "@/components/ui/Misc";
import { useToast } from "@/components/ui/Toast";
import { api } from "@/lib/api";
import { useProfile } from "@/lib/hooks";
import type { Profile } from "@/lib/types";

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

const EXAMPLE_TEMPLATE = `Hi Dr. [Last name],

I'm [your name], a [your title]. I'm building an AI assistant for clinics that answers patient questions on WhatsApp and your website, and takes appointment requests, 24 hours a day.

I made a 1-minute video showing how it would work for a clinic:
[video link]

What it does
• Answers common questions using your clinic's own details: timings, treatments, doctors
• Takes appointment requests, even after hours
• Shows every conversation on one simple dashboard for your team

The video is a design preview. I'm looking for one clinic to try a working version free for two weeks, in return for honest feedback. If you'd like to be that clinic, reply "yes" or book a short call: [booking link]

Thanks,
[your name]
[your title]
WhatsApp: [your number with country code]
[your website]
[postal address, for US recipients]

If this isn't relevant, reply "no thanks" and I won't write again.`;

// The playbook fields are never overwritten when the business is re-read from a website.
const keepMine = (p: Profile) => ({
  sender_name: p.sender_name,
  outreach_template: p.outreach_template,
  sender_title: p.sender_title,
  whatsapp: p.whatsapp,
  booking_url: p.booking_url,
  video_url: p.video_url,
  postal_address: p.postal_address,
  pricing_notes: p.pricing_notes,
  playbook_notes: p.playbook_notes,
});

const PROGRESS = ["Reading your website…", "Understanding what you offer…", "Sketching your ideal customer…"];

export default function OnboardingPage() {
  const ready = useAuthGate();
  const router = useRouter();
  const toast = useToast();
  const { data: existing } = useProfile();

  const [step, setStep] = useState<"start" | "review">("start");
  const [mode, setMode] = useState<"website" | "describe">("website");
  const [url, setUrl] = useState("");
  const [description, setDescription] = useState("");
  const [profile, setProfile] = useState<Profile>(EMPTY);
  const [notes, setNotes] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [progress, setProgress] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const [filling, setFilling] = useState(false);
  const [fillError, setFillError] = useState("");

  // Coming back later to edit: jump straight to the review step with what is saved.
  useEffect(() => {
    if (existing && !loaded) {
      setLoaded(true);
      if (existing.onboarded) {
        setProfile(existing);
        setUrl(existing.website_url);
        setStep("review");
      }
    }
  }, [existing, loaded]);

  useEffect(() => {
    if (!busy) return;
    setProgress(0);
    const t = setInterval(() => setProgress((p) => Math.min(p + 1, PROGRESS.length - 1)), 2600);
    return () => clearInterval(t);
  }, [busy]);

  if (!ready || !existing) {
    return (
      <div className="flex h-screen items-center justify-center">
        <Spinner className="h-5 w-5" />
      </div>
    );
  }

  const analyze = async () => {
    setBusy(true);
    setError("");
    try {
      const res = await api.post<{ profile: Profile; demo: boolean; notes: string[] }>("/profile/analyze", {
        website_url: mode === "website" ? url : "",
        description: mode === "describe" ? description : "",
      });
      setProfile({ ...EMPTY, ...res.profile, ...keepMine(profile) });
      setNotes(res.notes);
      setStep("review");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  };

  const fillFromSite = async () => {
    setFilling(true);
    setFillError("");
    try {
      const res = await api.post<{ profile: Profile; demo: boolean; notes: string[] }>("/profile/analyze", { website_url: url, description: "" });
      setProfile({ ...EMPTY, ...res.profile, website_url: res.profile.website_url || url, ...keepMine(profile) });
      setNotes(res.notes);
      toast.success("Filled from your website. Check the details below.");
    } catch (e) {
      setFillError(e instanceof Error ? e.message : "Could not read that website.");
    } finally {
      setFilling(false);
    }
  };

  const save = async () => {
    setSaving(true);
    try {
      await api.put("/profile", { ...profile, onboarded: true });
      toast.success("Your business profile is saved");
      router.push("/leads");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not save.");
      setSaving(false);
    }
  };

  const skip = async () => {
    await api.put("/profile", { ...EMPTY, onboarded: true });
    router.push("/leads");
  };

  const set = <K extends keyof Profile>(key: K, value: Profile[K]) => setProfile((p) => ({ ...p, [key]: value }));
  const setIcp = <K extends keyof Profile["icp"]>(key: K, value: Profile["icp"][K]) => setProfile((p) => ({ ...p, icp: { ...p.icp, [key]: value } }));

  return (
    <div className="mx-auto flex min-h-screen max-w-2xl flex-col px-5 py-8">
      <header className="flex items-center justify-between">
        <Logo />
        <span className="text-sm text-ink3">Step {step === "start" ? 1 : 2} of 2</span>
      </header>

      {step === "start" ? (
        <section className="flex flex-1 flex-col justify-center py-12 animate-rise">
          <h1 className="text-[28px] font-semibold leading-tight tracking-tight text-ink">Let&rsquo;s start with your business.</h1>
          <p className="mt-2 max-w-lg text-[15px] text-ink2">
            Share your website and we&rsquo;ll learn what you sell and who buys it. Every lead you add is judged against this, so the advice fits you, not a template.
          </p>

          <div className="mt-8">
            <Segmented
              value={mode}
              onChange={setMode}
              options={[
                { value: "website", label: "I have a website" },
                { value: "describe", label: "Describe it myself" },
              ]}
            />
          </div>

          <div className="mt-4">
            {mode === "website" ? (
              <Field label="Website address" hint="We read your public pages: home, about and services.">
                <div className="relative">
                  <Globe className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink3" aria-hidden />
                  <Input autoFocus value={url} onChange={(e) => setUrl(e.target.value)} onKeyDown={(e) => e.key === "Enter" && url.trim() && analyze()} placeholder="yourcompany.com" className="h-11 pl-9 text-[15px]" />
                </div>
              </Field>
            ) : (
              <Field label="What do you do, and for whom?" hint="Two or three sentences is plenty.">
                <Textarea autoFocus minRows={5} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="We build AI receptionists that answer calls and book appointments for dental clinics in Pakistan." />
              </Field>
            )}
          </div>

          {error && (
            <div className="mt-4">
              <Banner tone="error">{error}</Banner>
            </div>
          )}

          <div className="mt-6 flex items-center gap-3">
            <Button variant="primary" size="md" onClick={analyze} loading={busy} disabled={mode === "website" ? !url.trim() : description.trim().length < 15} icon={!busy ? <Sparkles className="h-4 w-4" /> : undefined} className="h-10 px-5">
              {busy ? PROGRESS[progress] : "Analyze my business"}
            </Button>
            {!busy && (
              <Button variant="ghost" onClick={skip}>
                Skip for now
              </Button>
            )}
          </div>
        </section>
      ) : (
        <section className="flex-1 py-8 animate-rise">
          <h1 className="text-[24px] font-semibold tracking-tight text-ink">Check what we learned</h1>
          <p className="mt-1.5 max-w-lg text-[15px] text-ink2">Fix anything that is off. This is the brief every lead is measured against, and you can change it later in Settings.</p>

          {notes.map((n) => (
            <div key={n} className="mt-4">
              <Banner tone="warn">{n}</Banner>
            </div>
          ))}

          <div className="mt-6 rounded-2xl border border-line bg-surface p-4 shadow-card">
            <label htmlFor="fill-url" className="text-sm font-medium text-ink">Fill everything from your website</label>
            <p className="mt-0.5 text-sm text-ink2">We read your public pages and fill in the details below. It replaces your business details and ideal customer. Your outreach and pricing stay as they are.</p>
            <div className="mt-3 flex gap-2">
              <Input id="fill-url" value={url} onChange={(e) => setUrl(e.target.value)} onKeyDown={(e) => e.key === "Enter" && url.trim() && !filling && fillFromSite()} placeholder="yourcompany.com" className="h-10" />
              <Button variant="primary" onClick={fillFromSite} loading={filling} disabled={!url.trim()} icon={!filling ? <Sparkles className="h-4 w-4" /> : undefined} className="h-10 shrink-0">
                {filling ? "Reading your site…" : "Fill it in"}
              </Button>
            </div>
            {fillError && <p role="alert" className="mt-2 text-sm text-bad">{fillError}</p>}
          </div>

          <div className="mt-8 space-y-8">
            <Group title="Your business">
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Business name">
                  <Input value={profile.business_name} onChange={(e) => set("business_name", e.target.value)} />
                </Field>
                <Field label="Your name" hint="Used to sign messages.">
                  <Input value={profile.sender_name} onChange={(e) => set("sender_name", e.target.value)} placeholder="Waris Ali" />
                </Field>
              </div>
              <Field label="What you do">
                <Textarea autoGrow minRows={3} value={profile.what_we_do} onChange={(e) => set("what_we_do", e.target.value)} />
              </Field>
              <Field label="Services" hint="Press Enter after each one.">
                <ChipInput value={profile.services} onChange={(v) => set("services", v)} placeholder="AI chatbots, voice agents, dashboards…" />
              </Field>
              <Field label="What you offer first" hint="The easiest yes: a pilot, an audit, a free demo.">
                <Textarea autoGrow minRows={2} value={profile.offer_notes} onChange={(e) => set("offer_notes", e.target.value)} />
              </Field>
              <Field label="How you sound">
                <Input value={profile.tone} onChange={(e) => set("tone", e.target.value)} />
              </Field>
            </Group>

            <Group title="Your outreach">
              <Field label="Your message template" hint="Every first email follows this. We adapt the greeting and the bullets to each lead, and keep your wording, ask and sign-off. Use [brackets] for details we fill in.">
                <Textarea autoGrow minRows={8} value={profile.outreach_template} onChange={(e) => set("outreach_template", e.target.value)} placeholder="Paste the message you usually send…" />
              </Field>
              {!profile.outreach_template && (
                <Button size="sm" onClick={() => set("outreach_template", EXAMPLE_TEMPLATE)}>
                  Start from an example
                </Button>
              )}
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Your title" hint="Shown under your name.">
                  <Input value={profile.sender_title} onChange={(e) => set("sender_title", e.target.value)} placeholder="Product Builder" />
                </Field>
                <Field label="WhatsApp number" hint="With country code.">
                  <Input value={profile.whatsapp} onChange={(e) => set("whatsapp", e.target.value)} placeholder="+92 …" />
                </Field>
                <Field label="Booking link">
                  <Input value={profile.booking_url} onChange={(e) => set("booking_url", e.target.value)} placeholder="https://cal.com/…" />
                </Field>
                <Field label="Video link">
                  <Input value={profile.video_url} onChange={(e) => set("video_url", e.target.value)} placeholder="https://…" />
                </Field>
              </div>
              <Field label="Postal address" hint="Only if you write to people in the US. Leave empty otherwise.">
                <Input value={profile.postal_address} onChange={(e) => set("postal_address", e.target.value)} />
              </Field>
              <Field label="Your own sales lessons" hint="What you have learned works and does not work with your buyers. These override the built-in sales playbook. For example: which channel they answer on, what they object to, who really decides.">
                <Textarea autoGrow minRows={4} value={profile.playbook_notes} onChange={(e) => set("playbook_notes", e.target.value)} placeholder={"Clinic owners reply fastest on WhatsApp.\nReceptionists block emails, so ask for the owner.\nNever lead with price."} />
              </Field>
              <Field label="Pricing and rules" hint="What the reply coach may say about price, discounts, timelines and what you will not do. If this is empty, the coach will not name any price.">
                <Textarea autoGrow minRows={4} value={profile.pricing_notes} onChange={(e) => set("pricing_notes", e.target.value)} placeholder={"Free pilot for 2 weeks.\nAfter that: …\nNever discount more than …"} />
              </Field>
            </Group>

            <Group title="Your ideal customer">
              <Field label="Industries">
                <ChipInput value={profile.icp.industries} onChange={(v) => setIcp("industries", v)} placeholder="Healthcare, real estate…" />
              </Field>
              <Field label="Who buys (job titles)">
                <ChipInput value={profile.icp.roles} onChange={(v) => setIcp("roles", v)} placeholder="Owner, Operations manager…" />
              </Field>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Company size">
                  <Input value={profile.icp.company_size} onChange={(e) => setIcp("company_size", e.target.value)} placeholder="5 to 50 people" />
                </Field>
                <Field label="Regions">
                  <ChipInput value={profile.icp.regions} onChange={(v) => setIcp("regions", v)} placeholder="Pakistan, UAE…" />
                </Field>
              </div>
              <Field label="Problems they have that you solve" hint="One per line.">
                <LinesInput value={profile.icp.pains} onChange={(v) => setIcp("pains", v)} placeholder="Missed calls after hours" />
              </Field>
              <Field label="Signs a company is a poor fit" hint="One per line.">
                <LinesInput value={profile.icp.disqualifiers} onChange={(v) => setIcp("disqualifiers", v)} placeholder="Solo practitioners with no staff" minRows={2} />
              </Field>
            </Group>
          </div>

          <div className="sticky bottom-0 -mx-5 mt-8 flex items-center justify-between border-t border-line bg-bg/90 px-5 py-4 backdrop-blur">
            <Button variant="ghost" onClick={() => (existing.onboarded ? router.push("/settings") : setStep("start"))}>
              {existing.onboarded ? "Cancel" : "Back"}
            </Button>
            <Button variant="primary" onClick={save} loading={saving} icon={existing.onboarded ? <Check className="h-4 w-4" /> : <ArrowRight className="h-4 w-4" />} className="h-10 px-5">
              {existing.onboarded ? "Save changes" : "Looks good, start"}
            </Button>
          </div>
        </section>
      )}
    </div>
  );
}

function Group({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <fieldset className="space-y-4 rounded-2xl border border-line bg-surface p-5 shadow-card">
      <legend className="-ml-1 px-1 text-sm font-semibold text-ink">{title}</legend>
      {children}
    </fieldset>
  );
}
