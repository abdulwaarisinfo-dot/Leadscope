import type { Lead, Stage } from "./types";

export function cn(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}

export const STAGES: Record<Stage, { label: string; tone: string }> = {
  new: { label: "New", tone: "bg-sunken text-ink2 ring-line2" },
  ready: { label: "Ready", tone: "bg-blue-50 text-blue-700 ring-blue-200" },
  invite_sent: { label: "Invited", tone: "bg-amber-50 text-amber-800 ring-amber-200" },
  connected: { label: "Connected", tone: "bg-violet-50 text-violet-700 ring-violet-200" },
  contacted: { label: "Contacted", tone: "bg-indigo-50 text-indigo-700 ring-indigo-200" },
  replied: { label: "Replied", tone: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
  call_booked: { label: "Call booked", tone: "bg-emerald-100 text-emerald-800 ring-emerald-300" },
  lost: { label: "Lost", tone: "bg-sunken text-ink3 ring-line" },
};

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "?";
  return ((parts[0][0] ?? "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

export function displayName(lead: Pick<Lead, "full_name" | "linkedin_url" | "email">): string {
  if (lead.full_name) return lead.full_name;
  const slug = lead.linkedin_url.match(/\/in\/([^/?#]+)/)?.[1];
  if (slug) return slug.replace(/-/g, " ");
  return lead.email || "Untitled lead";
}

export function domainOf(url: string): string {
  try {
    return new URL(url.startsWith("http") ? url : `https://${url}`).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

const DAY = 86_400_000;

function startOfLocalDay(d: Date): number {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}

/** "Today", "Tomorrow", "In 3 days", "2 days ago" relative to the user's own calendar day. */
export function relativeDay(iso: string | null): string {
  if (!iso) return "";
  const diff = Math.round((startOfLocalDay(new Date(iso)) - startOfLocalDay(new Date())) / DAY);
  if (diff === 0) return "Today";
  if (diff === 1) return "Tomorrow";
  if (diff === -1) return "Yesterday";
  if (diff > 1) return `In ${diff} days`;
  return `${-diff} days ago`;
}

export function dueTone(iso: string | null, action: string | null): string {
  if (!iso || !action) return "text-ink3";
  const diff = Math.round((startOfLocalDay(new Date(iso)) - startOfLocalDay(new Date())) / DAY);
  if (diff < 0 && action !== "start_outreach") return "text-bad";
  if (diff <= 0) return "text-ink";
  return "text-ink3";
}

export function shortDate(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

export const tzOffsetMinutes = (): number => (typeof window === "undefined" ? 0 : -new Date().getTimezoneOffset());

export function fitTone(score: number): { bar: string; text: string; chip: string; label: string } {
  if (score >= 70) return { bar: "bg-emerald-500", text: "text-emerald-700", chip: "bg-emerald-50 text-emerald-800 ring-emerald-200", label: "Strong" };
  if (score >= 40) return { bar: "bg-amber-400", text: "text-amber-700", chip: "bg-amber-50 text-amber-800 ring-amber-200", label: "Possible" };
  return { bar: "bg-stone-300", text: "text-ink3", chip: "bg-sunken text-ink2 ring-line2", label: "Weak" };
}
