"use client";

import { useState, type ReactNode } from "react";
import { AlignLeft, Award, BadgeCheck, Briefcase, ChevronDown, GraduationCap, Link2, Linkedin, MapPin, Sparkles, Users } from "lucide-react";
import { cn } from "@/lib/format";
import type { FullProfile, LinkedInData } from "@/lib/types";

const num = (v: string) => (/^\d+$/.test(v) ? Number(v).toLocaleString("en-US") : v);
const range = (a: string, b: string) => [a, b].filter(Boolean).join(" to ");
const unique = (xs: string[]) => xs.filter((x, i, a) => x && a.indexOf(x) === i);

/** Said plainly when the Actor sent the same skills more than once. */
function skillsNote(names: string[]): string {
  const counts = new Map<string, number>();
  names.forEach((n) => counts.set(n, (counts.get(n) ?? 0) + 1));
  const repeated = [...counts.values()].filter((c) => c > 1);
  if (repeated.length === 0) return "";
  if (repeated.every((c) => c === 2)) return `Actor returned ${repeated.length} skills twice.`;
  return `Actor returned ${repeated.length} skills more than once.`;
}

function Head({ icon, title, count }: { icon: ReactNode; title: string; count?: number }) {
  return (
    <div className="mb-3 flex items-center gap-2">
      <span className="flex h-6 w-6 items-center justify-center rounded-md bg-sunken text-ink2">{icon}</span>
      <h3 className="text-sm font-semibold text-ink">{title}</h3>
      {count !== undefined && <span className="text-xs text-ink3">{count}</span>}
    </div>
  );
}

function More({ open, onClick, children }: { open: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" onClick={onClick} className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
      {children}
      <ChevronDown className={cn("h-3 w-3 transition-transform", open && "rotate-180")} />
    </button>
  );
}

/** Text cut to a few lines, with a toggle. The whole text is always one click away. */
function Clamp({ text, lines, className }: { text: string; lines: 3 | 4; className?: string }) {
  const [open, setOpen] = useState(false);
  const long = text.length > lines * 75 || text.split("\n").length > lines;
  return (
    <div>
      <p className={cn("whitespace-pre-line text-sm leading-relaxed", className, !open && long && (lines === 3 ? "line-clamp-3" : "line-clamp-4"))}>{text}</p>
      {long && (
        <More open={open} onClick={() => setOpen(!open)}>
          {open ? "Show less" : "Read more"}
        </More>
      )}
    </div>
  );
}

function Stat({ icon, label, value }: { icon: ReactNode; label: string; value: string }) {
  return (
    <div className="rounded-lg bg-sunken px-3 py-2">
      <div className="flex items-center gap-1 text-2xs font-medium uppercase tracking-wider text-ink3">
        {icon}
        {label}
      </div>
      <div className="mt-0.5 truncate text-sm font-semibold text-ink">{value}</div>
    </div>
  );
}

function Pill({ children, tone }: { children: ReactNode; tone?: "good" }) {
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-2xs font-medium", tone === "good" ? "bg-good/10 text-good" : "bg-sunken text-ink2")}>
      {children}
    </span>
  );
}

function Role({ p, last }: { p: FullProfile["positions"][number]; last: boolean }) {
  const now = p.end === "Present";
  return (
    <li className="relative pb-5 pl-6 last:pb-0">
      {!last && <span className="absolute bottom-0 left-[5px] top-4 w-px bg-line" />}
      <span className={cn("absolute left-0 top-1.5 h-[11px] w-[11px] rounded-full border-2", now ? "border-accent bg-accent" : "border-line2 bg-surface")} />
      <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
        <span className="text-sm font-semibold text-ink">{p.title}</span>
        {now && <Pill tone="good">Now</Pill>}
      </div>
      {p.company && (
        <div className="text-sm text-ink2">
          {p.company_url ? (
            <a href={p.company_url} target="_blank" rel="noreferrer" className="hover:text-accent hover:underline">{p.company}</a>
          ) : (
            p.company
          )}
        </div>
      )}
      <div className="mt-0.5 text-xs text-ink3">{[range(p.start, p.end), p.duration].filter(Boolean).join(" · ")}</div>
      {p.location && <div className="text-xs text-ink3">{p.location}</div>}
      {p.description && (
        <div className="mt-2">
          <Clamp text={p.description} lines={3} className="text-ink2" />
        </div>
      )}
    </li>
  );
}

function FullView({ f }: { f: FullProfile }) {
  const [allRoles, setAllRoles] = useState(false);
  const [allSkills, setAllSkills] = useState(false);
  const place = f.location || f.country_code;
  const names = f.skills.map((s) => s.name);
  const note = skillsNote(names);
  const roles = allRoles ? f.positions : f.positions.slice(0, 3);
  const skills = allSkills ? f.skills : f.skills.slice(0, 12);
  const badges = [f.premium && "Premium", f.creator && "Creator", f.influencer && "Influencer"].filter(Boolean) as string[];
  const hasStats = Boolean(place || f.followers || f.connections);

  return (
    <div className="space-y-6">
      {(f.headline || hasStats || f.verified || badges.length > 0) && (
        <div className="space-y-3">
          {f.headline && <p className="text-sm font-medium leading-relaxed text-ink">{f.headline}</p>}
          {(f.verified || badges.length > 0) && (
            <div className="flex flex-wrap gap-1.5">
              {f.verified && (
                <Pill tone="good">
                  <BadgeCheck className="h-3 w-3" />
                  Verified
                </Pill>
              )}
              {badges.map((b) => (
                <Pill key={b}>{b}</Pill>
              ))}
            </div>
          )}
          {hasStats && (
            <div className="grid grid-cols-3 gap-2">
              {place && <Stat icon={<MapPin className="h-3 w-3" />} label="Location" value={place} />}
              {f.followers && <Stat icon={<Users className="h-3 w-3" />} label="Followers" value={num(f.followers)} />}
              {f.connections && <Stat icon={<Link2 className="h-3 w-3" />} label="Connections" value={num(f.connections)} />}
            </div>
          )}
          {f.profile_created && <p className="text-xs text-ink3">LinkedIn profile created {f.profile_created}</p>}
        </div>
      )}

      {f.about && (
        <section>
          <Head icon={<AlignLeft className="h-3.5 w-3.5" />} title="About" />
          <Clamp text={f.about} lines={4} className="text-ink2" />
        </section>
      )}

      {f.positions.length > 0 && (
        <section>
          <Head icon={<Briefcase className="h-3.5 w-3.5" />} title="Experience" count={f.positions.length} />
          <ol>
            {roles.map((p, i) => (
              <Role key={i} p={p} last={i === roles.length - 1} />
            ))}
          </ol>
          {f.positions.length > 3 && (
            <More open={allRoles} onClick={() => setAllRoles(!allRoles)}>
              {allRoles ? "Show fewer roles" : `Show all ${f.positions.length} roles`}
            </More>
          )}
        </section>
      )}

      {f.educations.length > 0 && (
        <section>
          <Head icon={<GraduationCap className="h-3.5 w-3.5" />} title="Education" count={f.educations.length} />
          <ul className="space-y-3">
            {f.educations.map((e, i) => {
              const sub = [unique([e.degree, e.field]).join(", "), range(e.start, e.end)].filter(Boolean).join(" · ");
              return (
                <li key={i}>
                  <div className="text-sm font-semibold text-ink">{e.school}</div>
                  {sub && <div className="text-xs text-ink3">{sub}</div>}
                </li>
              );
            })}
          </ul>
        </section>
      )}

      {f.skills.length > 0 && (
        <section>
          <Head icon={<Sparkles className="h-3.5 w-3.5" />} title="Skills" count={f.skills.length} />
          <div className="flex flex-wrap gap-1.5">
            {skills.map((s, i) => (
              <span key={i} className="inline-flex items-center gap-1.5 rounded-full border border-line px-2.5 py-1 text-xs text-ink2">
                {s.name}
                {s.endorsements ? <span className="text-ink3">{s.endorsements}</span> : null}
              </span>
            ))}
          </div>
          {f.skills.length > 12 && (
            <More open={allSkills} onClick={() => setAllSkills(!allSkills)}>
              {allSkills ? "Show fewer skills" : `Show all ${f.skills.length} skills`}
            </More>
          )}
          {note && <p className="mt-2 text-xs text-ink3">{note}</p>}
        </section>
      )}

      {f.certifications.length > 0 && (
        <section>
          <Head icon={<Award className="h-3.5 w-3.5" />} title="Certifications" count={f.certifications.length} />
          <ul className="space-y-3">
            {f.certifications.map((c, i) => (
              <li key={i}>
                <div className="text-sm font-semibold text-ink">{c.name}</div>
                <div className="text-xs text-ink3">{[unique([c.issuer, c.authority]).join(", "), range(c.start, c.end)].filter(Boolean).join(" · ")}</div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {f.other.map((s) => (
        <section key={s.key}>
          <Head icon={<Sparkles className="h-3.5 w-3.5" />} title={s.label} count={s.items.length} />
          <ul className="space-y-2">
            {s.items.map((it, i) => (
              <li key={i} className="whitespace-pre-line text-sm text-ink2">{it}</li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function hasFull(f: FullProfile): boolean {
  return Boolean(f.headline || f.about || f.location || f.followers || f.connections || f.positions.length || f.educations.length || f.skills.length || f.certifications.length || f.other.length);
}

/** Older leads without the complete copy: the earlier short lists, in the same look. */
function ShortView({ data }: { data: LinkedInData }) {
  const place = data.country && !data.location.toLowerCase().includes(data.country.toLowerCase()) ? [data.location, data.country].filter(Boolean).join(", ") : data.location;
  const lists: [string, string[]][] = [
    ["Experience", data.experience], ["Education", data.education], ["Certifications", data.certifications], ["Projects", data.projects],
    ["Honors and awards", data.honors], ["Volunteer experience", data.volunteering], ["Organizations", data.organizations],
  ];
  return (
    <div className="space-y-6">
      {(data.headline || place || data.followers || data.connections) && (
        <div className="space-y-3">
          {data.headline && <p className="text-sm font-medium leading-relaxed text-ink">{data.headline}</p>}
          <div className="grid grid-cols-3 gap-2">
            {place && <Stat icon={<MapPin className="h-3 w-3" />} label="Location" value={place} />}
            {data.followers && <Stat icon={<Users className="h-3 w-3" />} label="Followers" value={num(data.followers)} />}
            {data.connections && <Stat icon={<Link2 className="h-3 w-3" />} label="Connections" value={num(data.connections)} />}
          </div>
        </div>
      )}
      {data.about && (
        <section>
          <h3 className="mb-2 text-sm font-semibold text-ink">About</h3>
          <Clamp text={data.about} lines={4} className="text-ink2" />
        </section>
      )}
      {lists.filter(([, items]) => items.length > 0).map(([title, items]) => (
        <section key={title}>
          <h3 className="mb-2 text-sm font-semibold text-ink">{title} <span className="font-normal text-ink3">{items.length}</span></h3>
          <ul className="space-y-1.5 text-sm text-ink2">
            {items.map((it, i) => (
              <li key={`${i}-${it}`}>{it}</li>
            ))}
          </ul>
        </section>
      ))}
      {[["Skills", data.skills], ["Languages", data.languages]].filter(([, items]) => items.length > 0).map(([title, items]) => (
        <section key={title as string}>
          <h3 className="mb-2 text-sm font-semibold text-ink">{title as string} <span className="font-normal text-ink3">{(items as string[]).length}</span></h3>
          <div className="flex flex-wrap gap-1.5">
            {(items as string[]).map((it, i) => (
              <span key={`${i}-${it}`} className="rounded-full border border-line px-2.5 py-1 text-xs text-ink2">{it}</span>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}

/** What was read from the person's LinkedIn profile, always visible. Uses the complete copy when there is one. */
export function LinkedInSection({ data }: { data?: LinkedInData | null }) {
  if (!data) return null;
  const full = data.full && hasFull(data.full) ? data.full : null;
  const short =
    !full && Boolean(data.headline || data.about || data.location || data.followers || data.connections || [data.experience, data.education, data.skills, data.certifications, data.languages, data.honors, data.volunteering, data.organizations, data.projects].some((x) => x.length > 0));
  if (!full && !short) return null;
  return (
    <section className="rounded-xl border border-line bg-surface p-4 shadow-card">
      <div className="mb-4 flex items-center gap-2 border-b border-line pb-3">
        <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-accent/10 text-accent">
          <Linkedin className="h-4 w-4" />
        </span>
        <div>
          <h2 className="text-sm font-semibold text-ink">From LinkedIn</h2>
          <p className="text-2xs text-ink3">What the profile says, exactly as read</p>
        </div>
      </div>
      {full ? <FullView f={full} /> : <ShortView data={data} />}
    </section>
  );
}
